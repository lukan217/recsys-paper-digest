"""Publish a digest with Git, or produce the same transaction for a GitHub connector.

The transaction has two commits: immutable publication inputs, then verified state.
Plans contain explicit file bytes; neither transport stages the working tree.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

import arxiv_digest as digest
from state_store import blob_sha, json_hash, repository_path, verify_publication


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def describe(root: Path, path: Path) -> dict:
    data = path.read_bytes()
    return {"path": repository_path(path, root), "size": len(data),
            "sha": blob_sha(data), "content": base64.b64encode(data).decode("ascii")}


def entries(tree: dict, commit: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or tree.get("commit_sha") != commit:
        raise ValueError("Use a tree read from the exact base commit")
    if tree.get("truncated") or not isinstance(tree.get("tree"), list):
        raise ValueError("A complete recursive remote tree is required")
    return {item["path"]: item for item in tree["tree"] if item.get("type") == "blob"}


def run_paths(root: Path, prepared: Path) -> tuple[Path, Path, Path]:
    prepared = prepared.resolve()
    relative = repository_path(prepared, root)
    if not re.fullmatch(r"runtime/runs/\d{8}/prepared\.json", relative):
        raise ValueError("Expected runtime/runs/YYYYMMDD/prepared.json")
    date = prepared.parent.name
    report = root / "digests" / f"{date[:4]}-{date[4:6]}-{date[6:]}" / "README.md"
    return prepared.parent, prepared.parent / "selected.json", report


def checkpoint_paths(root: Path, prepared: Path | None, batch: Path | None,
                     inbox: Path | None, paths: list[Path]) -> list[Path]:
    files = list(paths)
    if batch:
        folder = batch if batch.is_dir() else batch.parent
        files += [folder / "batch.json", folder / "rss.xml"]
    if inbox:
        files.append(inbox)
    if prepared:
        run, _, _ = run_paths(root, prepared)
        if (run / "publication-manifest.json").exists():
            raise ValueError("This run has a publication manifest; resume publish")
        files += [prepared, run / "state-before.json"]
        files += [root / value for value in read_json(prepared).get("source_paths", [])]
        files += [p for p in (run / "sources").glob("*") if p.is_file()]
        files += [p for p in (run / "reviews").glob("*") if p.is_file()]
        files += [p for name in ("first-page.txt", "screening.txt") for p in (run / "papers").glob(f"*/{name}")]
        files += [run / name for name in ("shortlist.json", "selected.json") if (run / name).is_file()]
        if (run / "selected.json").is_file():
            selection = read_json(run / "selected.json")
            sources = [item["source"] for item in selection.get("decisions", {}).values() if item.get("source")]
            sources += [item[field] for item in selection.get("evidence", {}).values()
                        for field in ("company_source", "online_ab_source") if item.get(field)]
            files += [run / source["path"] for source in sources]
    for path in files:
        name = repository_path(path, root)
        if not name.startswith(("runtime/batches/", "runtime/backfills/", "runtime/inbox/", "runtime/runs/")):
            raise ValueError(f"Not a capture or run checkpoint path: {name}")
        if path.name in {"run.json", "receipt.json", "publication-manifest.json"}:
            raise ValueError(f"Completed publication files use publish, not checkpoint: {name}")
    if not files:
        raise ValueError("Checkpoint needs --batch, --prepared, --inbox or --paths")
    return sorted(set(path.resolve() for path in files))


def update_index(root: Path, prepared: Path, selected: Path, text: str) -> Path:
    """Regenerate modern entries from run records; retain legacy weekly entries."""
    path = root / "README.md"
    marker = "## 日报与周报"
    if marker not in text:
        raise ValueError("README needs the 日报与周报 index section")
    prefix, section = text.split(marker, 1)
    following = re.search(r"\n## ", section)
    old, suffix = (section[:following.start()], section[following.start():]) if following else (section, "")
    records = {}
    for line in old.splitlines():
        match = re.search(r"\]\(digests/(\d{4}-\d{2}-\d{2})/README\.md\)", line)
        if match:
            records[match.group(1)] = line
    sources = [(p.parent.name, read_json(p)["counts"]["selected"])
               for p in (root / "runtime/runs").glob("*/run.json")]
    sources.append((prepared.parent.name, len(read_json(selected)["paper_ids"])))
    for run_id, count in sources:
        date = f"{run_id[:4]}-{run_id[4:6]}-{run_id[6:]}"
        directory = root / "digests" / date
        if not (directory / "README.md").is_file():
            continue
        line = f"- [{date}｜日报（{count} 篇）](digests/{date}/README.md)"
        if (directory / "SCREENING.md").is_file():
            line += f" · [来源覆盖与筛选记录](digests/{date}/SCREENING.md)"
        records[date] = line
    body = "\n".join(records[key] for key in sorted(records, reverse=True))
    digest.atomic_write_text(path, prefix + marker + "\n\n" + body + "\n" + suffix)
    return path


def check_state(root: Path, prepared: Path, phase: str, remote_tree: dict,
                remote_state: bytes, manifest: dict | None) -> None:
    remote_entry = {x["path"]: x for x in remote_tree["tree"]}.get("runtime/state.json", {})
    if remote_entry.get("sha") != blob_sha(remote_state) or remote_entry.get("size") != len(remote_state):
        raise ValueError("Remote state must be read from the same exact commit as its tree")
    state = digest.validate_state(json.loads(remote_state))
    saved = read_json(prepared)
    local = digest.read_state(root / "runtime/state.json")
    if phase == "state":
        record = local["completed_runs"].get(prepared.parent.name, {})
        if record.get("publication_manifest_sha256") != json_hash(manifest):
            raise ValueError("State commit requires this run's verified finish")
        if json_hash(state) not in {saved["state_sha256"], json_hash(local)}:
            raise ValueError("Persistent remote state changed; reconcile before publishing state")
    elif json_hash(state) != saved["state_sha256"] or json_hash(local) != saved["state_sha256"]:
        raise ValueError("Persistent state changed since prepare; reconcile before publication")


def make_plan(root: Path, phase: str, commit: str, tree: dict, *,
              remote_state: bytes | None = None, remote_readme: bytes | None = None,
              prepared: Path | None = None,
              batch: Path | None = None, inbox: Path | None = None,
              paths: list[Path] | None = None) -> dict:
    root = root.resolve()
    remote = entries(tree, commit)
    manifest = None
    if phase == "checkpoint":
        files = checkpoint_paths(root, prepared, batch, inbox, paths or [])
        if prepared:
            if remote_state is None:
                raise ValueError("A prepared checkpoint requires exact remote state")
            check_state(root, prepared, phase, tree, remote_state, None)
    else:
        if prepared is None or remote_state is None:
            raise ValueError("Publishing requires --prepared and exact remote state")
        run, selected, report = run_paths(root, prepared)
        manifest_path = run / "publication-manifest.json"
        manifest = read_json(manifest_path) if manifest_path.exists() else None
        check_state(root, prepared, phase, tree, remote_state, manifest)
        if phase == "artifacts":
            published = manifest is not None and remote.get(repository_path(manifest_path, root), {}).get("sha") == blob_sha(manifest_path.read_bytes())
            if published:
                verify_publication(root, manifest, tree, commit)
                digest.restore_review_evidence(root, prepared, selected)
            else:
                if remote_readme is None:
                    raise ValueError("Artifact publication requires README bytes from the exact base commit")
                expected = remote.get("README.md", {})
                if expected.get("sha") != blob_sha(remote_readme) or expected.get("size") != len(remote_readme):
                    raise ValueError("Remote README must be read from the same exact commit as its tree")
                update_index(root, prepared, selected, remote_readme.decode("utf-8"))
            digest.finish(root, prepared, report, selected, preview=True)
            if not published:
                manifest_path = digest.publication_manifest(root, prepared, selected, report)
                manifest = read_json(manifest_path)
            files = [root / item["path"] for item in manifest["files"]] + [manifest_path]
        else:
            receipt = run / "receipt.json"
            digest.require_receipt(root, manifest, read_json(receipt))
            # State may advance only after the artifacts are present at this base.
            verify_publication(root, manifest, tree, commit)
            files = [root / "runtime/state.json", run / "run.json", receipt]
    return {"schema_version": 1, "phase": phase, "base_commit": commit,
            "base_tree": tree["sha"], "prepared": repository_path(prepared, root) if prepared else None,
            "message": f"digest: {phase} {prepared.parent.name if prepared else 'capture'}",
            "files": [describe(root, path) for path in sorted(set(files))]}


def verify_plan(root: Path, plan: dict, tree: dict, commit: str) -> dict:
    """Verify exact bytes; only an artifact receipt may advance local state."""
    files = [{k: item[k] for k in ("path", "size", "sha")} for item in plan["files"]]
    contract = {"files": files, "run_id": plan.get("prepared"), "digest_path": files[0]["path"]}
    verify_publication(root, contract, tree, commit)
    result = {"phase": plan["phase"], "commit": commit, "verified_files": len(files),
              "state_saved": plan["phase"] == "state"}
    if plan["phase"] == "artifacts":
        prepared = root / plan["prepared"]
        run, selected, report = run_paths(root, prepared)
        manifest = read_json(run / "publication-manifest.json")
        receipt = run / "receipt.json"
        digest.atomic_write_json(receipt, verify_publication(root, manifest, tree, commit))
        digest.restore_review_evidence(root, prepared, selected)
        digest.finish(root, prepared, report, selected, receipt_path=receipt)
        result["next_phase"] = "state"
    return result


class GitRepository:
    """Concrete native transport; uses a private index and ordinary FF pushes."""
    def __init__(self, root: Path, remote: str, branch: str):
        self.root, self.remote, self.branch = root, remote, branch

    def git(self, *args: str, data: bytes | None = None, env: dict | None = None) -> bytes:
        return subprocess.run(["git", "-C", str(self.root), *args], input=data,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              check=True, env=env).stdout

    def fetch(self) -> str:
        self.git("fetch", "--no-tags", self.remote, f"refs/heads/{self.branch}")
        return self.git("rev-parse", "FETCH_HEAD").decode().strip()

    def tree(self, commit: str) -> dict:
        rows = []
        for line in self.git("ls-tree", "-rlz", commit).split(b"\0"):
            if not line:
                continue
            info, path = line.split(b"\t", 1)
            mode, kind, sha, size = info.split()
            rows.append({"path": path.decode(), "mode": mode.decode(), "type": kind.decode(),
                         "sha": sha.decode(), "size": int(size)})
        return {"commit_sha": commit, "sha": self.git("rev-parse", f"{commit}^{{tree}}").decode().strip(),
                "truncated": False, "tree": rows}

    def state(self, commit: str) -> bytes:
        return self.git("show", f"{commit}:runtime/state.json")

    def send(self, plan: dict) -> str:
        with tempfile.TemporaryDirectory(prefix="digest-index-") as directory:
            environment = {**os.environ, "GIT_INDEX_FILE": str(Path(directory) / "index")}
            self.git("read-tree", plan["base_commit"], env=environment)
            records = []
            for item in plan["files"]:
                data = base64.b64decode(item["content"])
                sha = self.git("hash-object", "-w", "--stdin", data=data).decode().strip()
                if sha != item["sha"]:
                    raise ValueError(f"Plan bytes changed: {item['path']}")
                records.append(f"100644 blob {sha}\t{item['path']}\0".encode())
            self.git("update-index", "-z", "--index-info", data=b"".join(records), env=environment)
            tree = self.git("write-tree", env=environment).decode().strip()
        if tree == plan["base_tree"]:
            return plan["base_commit"]
        commit = self.git("commit-tree", tree, "-p", plan["base_commit"], "-m", plan["message"]).decode().strip()
        self.git("push", self.remote, f"{commit}:refs/heads/{self.branch}")
        return commit

    def confirm(self, commit: str) -> dict:
        current = self.fetch()
        self.git("merge-base", "--is-ancestor", commit, current)
        return self.tree(commit)


def transact(repo: GitRepository, phase: str, *, prepared: Path | None = None,
             batch: Path | None = None, inbox: Path | None = None,
             paths: list[Path] | None = None) -> dict:
    base = repo.fetch()
    plan = make_plan(repo.root, phase, base, repo.tree(base),
                     remote_state=repo.state(base) if prepared else None,
                     remote_readme=repo.git("show", f"{base}:README.md") if phase == "artifacts" else None,
                     prepared=prepared, batch=batch, inbox=inbox, paths=paths)
    commit = repo.send(plan)
    return verify_plan(repo.root, plan, repo.confirm(commit), commit)


def publish(repo: GitRepository, prepared: Path) -> dict:
    run_paths(repo.root, prepared)
    state = digest.read_state(repo.root / "runtime/state.json")
    if prepared.parent.name not in state["completed_runs"]:
        transact(repo, "artifacts", prepared=prepared)
    # Covers a crash after finish and before the second push, without rewriting outputs.
    return transact(repo, "state", prepared=prepared)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("checkpoint", "publish", "plan"):
        command = commands.add_parser(name)
        command.add_argument("--prepared", type=Path, required=name == "publish")
        if name != "publish":
            command.add_argument("--batch", type=Path)
            command.add_argument("--inbox", type=Path)
            command.add_argument("--paths", type=Path, nargs="*", default=[])
        if name == "plan":
            command.add_argument("--phase", choices=("checkpoint", "artifacts", "state"), required=True)
            command.add_argument("--base-commit", required=True)
            command.add_argument("--remote-tree", type=Path, required=True)
            command.add_argument("--remote-state", type=Path)
            command.add_argument("--remote-readme", type=Path)
            command.add_argument("--output", type=Path, required=True)
        else:
            command.add_argument("--remote", default="origin")
            command.add_argument("--branch", default="main")
    verify = commands.add_parser("verify")
    verify.add_argument("--plan", type=Path, required=True)
    verify.add_argument("--remote-tree", type=Path, required=True)
    verify.add_argument("--commit", required=True)
    args = parser.parse_args()
    root = args.workspace.resolve()
    if args.command == "verify":
        result = verify_plan(root, read_json(args.plan), read_json(args.remote_tree), args.commit)
    else:
        prepared = args.prepared.resolve() if args.prepared else None
        if args.command == "plan":
            plan = make_plan(root, args.phase, args.base_commit, read_json(args.remote_tree),
                             remote_state=args.remote_state.read_bytes() if args.remote_state else None,
                             remote_readme=args.remote_readme.read_bytes() if args.remote_readme else None,
                             prepared=prepared, batch=args.batch, inbox=args.inbox, paths=args.paths)
            digest.atomic_write_json(args.output, plan)
            result = {"plan": str(args.output), "phase": plan["phase"], "files": len(plan["files"])}
        else:
            repo = GitRepository(root, args.remote, args.branch)
            result = publish(repo, prepared) if args.command == "publish" else transact(
                repo, "checkpoint", prepared=prepared, batch=args.batch, inbox=args.inbox, paths=args.paths)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
