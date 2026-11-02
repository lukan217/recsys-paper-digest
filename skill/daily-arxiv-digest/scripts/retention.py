"""Roll completed runtime snapshots forward without resetting durable state."""
from __future__ import annotations

import json
from pathlib import Path
import re

from common import base_arxiv_id, parse_time
from state_store import blob_sha, repository_path


def deletion_path(root: Path, name: str) -> Path:
    if not re.fullmatch(r"runtime/(?:runs/\d{8}(?:-r\d+)?|batches/[^/]+)/.+", name):
        raise ValueError(f"Not a retained-runtime cleanup path: {name}")
    path = root / name
    if repository_path(path, root) != name:
        raise ValueError(f"Unsafe runtime cleanup path: {name}")
    return path


def retention_deletions(root: Path, state: dict, remote: dict,
                       protected_paths=()) -> list[dict]:
    """Plan deletions against an exact tree; keep latest, unfinished and dependencies.

    Metadata of retained runs and batch inputs must be restored from that tree.
    Files being published in this transaction may deliberately replace its bytes.
    Inbox, backfill inputs, migrations, digests and cumulative state are untouched.
    """
    writes = set(protected_paths)
    protected = set(writes)
    available = set(remote) | writes
    completed = state["completed_runs"]
    latest_date = max((run[:8] for run in completed), default=None)
    run_ids = {m.group(1) for name in available
               if (m := re.match(r"runtime/runs/(\d{8}(?:-r\d+)?)/", name))}
    keep = {run for run in run_ids if run not in completed or run[:8] == latest_date}

    def metadata(name: str) -> dict:
        path = root / name
        if repository_path(path, root) != name:
            raise ValueError(f"Unsafe runtime metadata path: {name}")
        if not path.is_file():
            raise ValueError(f"Restore runtime metadata before cleanup: {name}")
        data = path.read_bytes()
        if name in remote and name not in writes:
            item = remote[name]
            if blob_sha(data) != item["sha"] or len(data) != item["size"]:
                raise ValueError(f"Runtime metadata differs from exact remote tree: {name}")
        return json.loads(data)

    def protect(path: Path) -> None:
        protected.add(repository_path(path, root))

    for run_id in keep:
        prefix = f"runtime/runs/{run_id}/"
        protected.update(name for name in available if name.startswith(prefix))
        name = prefix + "prepared.json"
        if name in available:
            for source in metadata(name).get("source_paths", []):
                protect(root / source)
        name = prefix + "publication-manifest.json"
        if name in available:
            for item in metadata(name)["files"]:
                protect(root / item["path"])
        name = prefix + "selected.json"
        if name in available:
            selection = metadata(name)
            sources = [v["source"] for v in selection.get("decisions", {}).values() if v.get("source")]
            sources += [v[field] for v in selection.get("evidence", {}).values()
                        for field in ("company_source", "online_ab_source") if v.get(field)]
            for source in sources:
                protect(root / prefix / source["path"])

    held = {key for key, item in state["pending_versions"].items()
            if item.get("retry", item.get("decision", {}).get("retry", "automatic")) == "manual"}
    processed = set(state["screened_versions"]) | set(state["digested_versions"]) | held
    seen_bases = {base_arxiv_id(key) for field in ("screened_versions", "pending_versions", "digested_versions")
                  for key in state[field]}
    last_batch = parse_time(state.get("last_rss_batch", ""))
    batch_prefixes = {"/".join(name.split("/")[:3]) + "/" for name in available
                      if name.startswith("runtime/batches/")}
    removable_batches = set()
    for prefix in batch_prefixes:
        # Retaining the whole batch keeps its raw RSS and metadata together.
        if any(name.startswith(prefix) for name in protected):
            continue
        name = prefix + "batch.json"
        if name not in available:
            continue
        batch = metadata(name)
        announced = parse_time(batch.get("announcement_at", ""))
        if not last_batch or not announced or announced > last_batch:
            continue
        if any(paper["versioned_id"] not in processed
               and (paper.get("announce_type") in {"new", "cross"}
                    or paper["versioned_id"] in state["pending_versions"]
                    or (paper.get("announce_type") in {"replace", "replace-cross"}
                        and base_arxiv_id(paper["versioned_id"]) not in seen_bases))
               for paper in batch.get("papers", [])):
            continue
        removable_batches.add(prefix)

    deletions = []
    for name, item in sorted(remote.items()):
        if name in protected:
            continue
        match = re.match(r"runtime/runs/(\d{8}(?:-r\d+)?)/", name)
        old_run = match and match.group(1) in completed and match.group(1) not in keep
        old_batch = any(name.startswith(prefix) for prefix in removable_batches)
        if old_run or old_batch:
            deletion_path(root, name)
            deletions.append({"path": name, "sha": item["sha"], "size": item["size"]})
    return deletions


def sync_deleted_files(root: Path, deletions: list[dict]) -> dict:
    """After remote verification, remove only unchanged copies of deleted blobs."""
    removed, modified = [], []
    for item in deletions:
        path = deletion_path(root, item["path"])
        if not path.exists():
            continue
        if not path.is_file() or blob_sha(path.read_bytes()) != item["sha"]:
            modified.append(item["path"])
            continue
        path.unlink()
        removed.append(item["path"])
        parent = path.parent
        boundary = root.resolve() / "runtime"
        while parent.resolve() != boundary:
            if not parent.resolve().is_relative_to(boundary):
                raise ValueError("Runtime cleanup escaped its workspace")
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
    return {"local_removed": len(removed), "local_modified_kept": modified}
