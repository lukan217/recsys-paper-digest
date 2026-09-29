"""Portable state and byte-level publication contracts. No network or credentials."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
import re
from typing import Any

VERSION = "3.0.0"
SCHEMA = 3


def json_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def new_state() -> dict:
    return {"schema_version": SCHEMA, "screened_versions": {}, "digested_versions": {},
            "pending_versions": {}, "coverage_gaps": [], "completed_runs": {}}


def validate_state(state: Any) -> dict:
    if not isinstance(state, dict) or state.get("schema_version") != SCHEMA:
        raise ValueError("state must use schema 3; migrate explicitly, never silently reset")
    for field in ("screened_versions", "digested_versions", "pending_versions", "completed_runs"):
        if not isinstance(state.get(field), dict):
            raise ValueError(f"state.{field} must be an object")
    if not isinstance(state.get("coverage_gaps"), list):
        raise ValueError("state.coverage_gaps must be a list")
    for gap in state["coverage_gaps"]:
        if not isinstance(gap, dict) or not all(gap.get(k) for k in ("id", "start", "end", "reason")):
            raise ValueError("coverage gap requires id, start, end and reason")
        try:
            start, end = (datetime.fromisoformat(gap[k].replace("Z", "+00:00")) for k in ("start", "end"))
            if start.tzinfo is None or end.tzinfo is None or start > end:
                raise ValueError("invalid coverage gap time")
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValueError("coverage gap needs ordered timezone-aware timestamps") from exc
    for field in ("last_discovery_at", "last_covered_at", "last_rss_batch"):
        if field in state:
            try:
                if datetime.fromisoformat(state[field].replace("Z", "+00:00")).tzinfo is None:
                    raise ValueError("timezone missing")
            except (TypeError, ValueError, AttributeError) as exc:
                raise ValueError(f"Invalid state timestamp: {field}") from exc
    if set(state["screened_versions"]) & set(state["pending_versions"]):
        raise ValueError("A pending version cannot also be screened")
    for key, item in state["pending_versions"].items():
        if not isinstance(item, dict) or item.get("paper", {}).get("versioned_id") != key:
            raise ValueError(f"invalid pending paper: {key}")
    return state


def read_state(path: Path) -> dict:
    if not path.is_file():
        raise ValueError(f"Persistent state missing: {path}. Restore runtime/state.json or explicitly init-state.")
    try:
        return validate_state(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Persistent state unreadable: {path}; do not initialize over it") from exc


def runtime_files(root: Path) -> dict[str, str]:
    paths = [root / "SKILL.md"]
    for folder in ("references", "scripts"):
        paths += [p for p in (root / folder).rglob("*") if p.is_file()
                  and "__pycache__" not in p.parts and p.suffix != ".pyc"
                  and "node_modules" not in p.parts]
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths)}


def release_identity(root: Path, *, verify: bool = True) -> dict:
    files = runtime_files(root)
    result = {"version": VERSION, "state_schema_version": SCHEMA,
              "fingerprint": json_hash(files), "files": files}
    if verify:
        path = root / "release.json"
        if not path.is_file() or json.loads(path.read_text()) != result:
            raise ValueError("Skill files do not match release.json; restore the verified release")
    return result


def repository_path(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f"Publication file is outside repository: {path}") from exc


def make_publication_manifest(root: Path, digest: Path, paths: list[Path],
                              run_id: str, skill: dict) -> dict:
    files = []
    for path in sorted(set(p.resolve() for p in paths)):
        data = path.read_bytes()
        files.append({"path": repository_path(path, root), "size": len(data), "sha": blob_sha(data)})
    digest_path = repository_path(digest, root)
    if digest_path not in {f["path"] for f in files}:
        raise ValueError("Publication manifest omits digest")
    return {"schema_version": SCHEMA, "run_id": run_id, "skill": skill,
            "digest_path": digest_path, "files": files}


def verify_publication(root: Path, manifest: dict, remote_tree: dict, commit: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected exact remote commit SHA")
    if remote_tree.get("truncated") or not isinstance(remote_tree.get("tree"), list):
        raise ValueError("Need a complete recursive tree fetched from the exact publication commit")
    if remote_tree.get("commit_sha") != commit:
        raise ValueError("Remote tree evidence must include commit_sha from the exact commit readback")
    remote = {x["path"]: x for x in remote_tree["tree"] if x.get("type") == "blob"}
    for file in manifest["files"]:
        path = root / file["path"]
        if repository_path(path, root) != file["path"]:
            raise ValueError("Unsafe publication path")
        data = path.read_bytes()
        if len(data) != file["size"] or blob_sha(data) != file["sha"]:
            raise ValueError(f"Local publication changed: {file['path']}")
        found = remote.get(file["path"], {})
        if found.get("sha") != file["sha"] or found.get("size") != file["size"]:
            raise ValueError(f"Remote bytes differ or missing: {file['path']}")
    return {"schema_version": SCHEMA, "status": "verified", "commit": commit,
            "manifest_sha256": json_hash(manifest), "run_id": manifest["run_id"],
            "digest_path": manifest["digest_path"], "files": manifest["files"]}


def require_receipt(root: Path, manifest: dict, receipt: dict) -> None:
    if receipt.get("status") != "verified" or receipt.get("manifest_sha256") != json_hash(manifest):
        raise ValueError("Verified publication receipt missing or stale")
    if not re.fullmatch(r"[0-9a-f]{40}", receipt.get("commit", "")):
        raise ValueError("Publication receipt has no commit")
    if receipt.get("files") != manifest["files"] or receipt.get("run_id") != manifest["run_id"]:
        raise ValueError("Publication receipt does not match this run")
    for file in receipt["files"]:
        path = root / file["path"]
        if repository_path(path, root) != file["path"]:
            raise ValueError("Unsafe receipt path")
        data = path.read_bytes()
        if len(data) != file["size"] or blob_sha(data) != file["sha"]:
            raise ValueError(f"Published input changed after verification: {file['path']}")
