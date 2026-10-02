"""Offline transport tests against a real bare Git remote; papers are synthetic."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_durable_runs import fixture_run
from test_reliability import d

SPEC = importlib.util.spec_from_file_location("publication", Path(d.__file__).with_name("publication.py"))
p = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(p)


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.remote = self.base / "remote.git"
        self.root = self.base / "work"
        self.root.mkdir()
        git(self.base, "init", "--bare", str(self.remote))
        git(self.root, "init", "-b", "main")
        git(self.root, "config", "user.email", "fixture@example.invalid")
        git(self.root, "config", "user.name", "Offline Fixture")
        git(self.root, "remote", "add", "origin", str(self.remote))
        d.atomic_write_json(self.root / "runtime/state.json", d.new_state())
        d.atomic_write_text(self.root / "README.md", "# Fixture\n\n## 日报与周报\n\n## Skill\n\nKeep this section.\n")
        git(self.root, "add", "runtime/state.json", "README.md")
        git(self.root, "commit", "-m", "initial state")
        git(self.root, "push", "origin", "main")
        self.repo = p.GitRepository(self.root, "origin", "main")

    def fixture(self):
        run, report, _, _ = fixture_run(self.root)
        # Exercise normal generation, including the derived root index.
        (run / "publication-manifest.json").unlink()
        (run / "receipt.json").unlink()
        return run, report

    def clone(self, name="recovered"):
        root = self.base / name
        git(self.base, "clone", "--branch", "main", str(self.remote), str(root))
        git(root, "config", "user.email", "fixture@example.invalid")
        git(root, "config", "user.name", "Offline Fixture")
        return root, p.GitRepository(root, "origin", "main")

    def test_capture_checkpoint_requires_no_state_and_commits_only_explicit_files(self):
        batch = self.root / "runtime/batches/2026-10-02/batch.json"
        d.atomic_write_json(batch, {"announcement_at": "2026-10-02", "papers": []})
        d.atomic_write_text(batch.with_name("rss.xml"), "<rss/>")
        (self.root / "unrelated.txt").write_text("not part of this task")
        git(self.root, "add", "unrelated.txt")
        before = self.repo.state(self.repo.fetch())
        (self.root / "runtime/state.json").unlink()
        result = p.transact(self.repo, "checkpoint", batch=batch)
        tree = p.entries(self.repo.tree(result["commit"]), result["commit"])
        self.assertIn("runtime/batches/2026-10-02/rss.xml", tree)
        self.assertNotIn("unrelated.txt", tree)
        self.assertEqual(before, self.repo.state(result["commit"]))
        self.assertEqual("unrelated.txt", git(self.root, "diff", "--cached", "--name-only"))

    def test_publish_two_commits_and_repeat_without_duplicate_commit(self):
        run, _ = self.fixture()
        initial = self.repo.fetch()
        result = p.publish(self.repo, run / "prepared.json")
        self.assertTrue(result["state_saved"])
        final = self.repo.fetch()
        self.assertEqual("2", git(self.root, "rev-list", "--count", f"{initial}..{final}"))
        remote_state = json.loads(self.repo.state(final))
        self.assertIn(run.name, remote_state["completed_runs"])
        self.assertIn("Keep this section", (self.root / "README.md").read_text())
        self.assertIn("日报（1 篇）", (self.root / "README.md").read_text())
        self.assertEqual(final, p.publish(self.repo, run / "prepared.json")["commit"])

    def test_fresh_clone_resumes_after_artifact_commit(self):
        run, _ = self.fixture()
        base = self.repo.fetch()
        plan = p.make_plan(self.root, "artifacts", base, self.repo.tree(base),
                           remote_state=self.repo.state(base),
                           remote_readme=self.repo.git("show", f"{base}:README.md"),
                           prepared=run / "prepared.json")
        artifact_commit = self.repo.send(plan)
        # No receipt, finish or state write happened before this simulated crash.
        recovered, repo = self.clone()
        prepared = recovered / "runtime/runs" / run.name / "prepared.json"
        self.assertFalse(prepared.with_name("receipt.json").exists())
        result = p.publish(repo, prepared)
        self.assertTrue(result["state_saved"])
        self.assertEqual(artifact_commit, json.loads(repo.state(result["commit"]))["completed_runs"][run.name]["publication_commit"])

    def test_resume_after_local_finish_and_before_state_push(self):
        run, _ = self.fixture()
        artifact = p.transact(self.repo, "artifacts", prepared=run / "prepared.json")
        self.assertFalse(artifact["state_saved"])
        self.assertIn(run.name, d.read_state(self.root / "runtime/state.json")["completed_runs"])
        self.assertNotIn(run.name, json.loads(self.repo.state(artifact["commit"]))["completed_runs"])
        result = p.publish(self.repo, run / "prepared.json")
        self.assertEqual("1", git(self.root, "rev-list", "--count", f"{artifact['commit']}..{result['commit']}"))

    def test_remote_state_conflict_does_not_overwrite_new_state(self):
        run, _ = self.fixture()
        p.transact(self.repo, "artifacts", prepared=run / "prepared.json")
        other, other_repo = self.clone("other")
        state = d.read_state(other / "runtime/state.json")
        state["updated_at"] = "concurrent change"
        d.atomic_write_json(other / "runtime/state.json", state)
        git(other, "add", "runtime/state.json")
        git(other, "commit", "-m", "another state writer")
        git(other, "push", "origin", "main")
        remote = other_repo.fetch()
        with self.assertRaisesRegex(ValueError, "remote state changed"):
            p.publish(self.repo, run / "prepared.json")
        self.assertEqual(remote, self.repo.fetch())

    def test_stale_connector_plan_is_rejected_by_fast_forward_push(self):
        batch = self.root / "runtime/batches/2026-10-02/batch.json"
        d.atomic_write_json(batch, {"papers": []})
        d.atomic_write_text(batch.with_name("rss.xml"), "<rss/>")
        base = self.repo.fetch()
        plan = p.make_plan(self.root, "checkpoint", base, self.repo.tree(base), batch=batch)
        other, _ = self.clone("other")
        (other / "unrelated.txt").write_text("another writer")
        git(other, "add", "unrelated.txt")
        git(other, "commit", "-m", "concurrent unrelated commit")
        git(other, "push", "origin", "main")
        with self.assertRaises(subprocess.CalledProcessError):
            self.repo.send(plan)
        self.assertEqual("another writer", self.repo.git("show", f"{self.repo.fetch()}:unrelated.txt").decode())

    def test_connector_plan_verification_advances_only_after_exact_readback(self):
        run, _ = self.fixture()
        base = self.repo.fetch()
        plan = p.make_plan(self.root, "artifacts", base, self.repo.tree(base),
                           remote_state=self.repo.state(base),
                           remote_readme=self.repo.git("show", f"{base}:README.md"),
                           prepared=run / "prepared.json")
        published = self.repo.send(plan)
        tree = self.repo.confirm(published)
        wrong = {**tree, "commit_sha": "a" * 40}
        with self.assertRaisesRegex(ValueError, "exact commit"):
            p.verify_plan(self.root, plan, wrong, published)
        self.assertNotIn(run.name, d.read_state(self.root / "runtime/state.json")["completed_runs"])
        result = p.verify_plan(self.root, plan, tree, published)
        self.assertEqual("state", result["next_phase"])
        state_plan = p.make_plan(self.root, "state", published, tree,
                                 remote_state=self.repo.state(published), prepared=run / "prepared.json")
        self.assertEqual({"runtime/state.json", f"runtime/runs/{run.name}/run.json", f"runtime/runs/{run.name}/receipt.json"},
                         {x["path"] for x in state_plan["files"]})
        saved = self.repo.send(state_plan)
        self.assertTrue(p.verify_plan(self.root, state_plan, self.repo.confirm(saved), saved)["state_saved"])

    def test_prepared_checkpoint_contains_source_paths_without_publishing_state(self):
        run, _ = self.fixture()
        batch = self.root / "runtime/batches/2026-10-02/batch.json"
        d.atomic_write_json(batch, {"papers": []})
        prepared = d.load_json(run / "prepared.json", {})
        prepared["source_paths"] = [batch.relative_to(self.root).as_posix()]
        d.atomic_write_json(run / "prepared.json", prepared)
        result = p.transact(self.repo, "checkpoint", prepared=run / "prepared.json")
        tree = p.entries(self.repo.tree(result["commit"]), result["commit"])
        self.assertIn(batch.relative_to(self.root).as_posix(), tree)
        self.assertIn(f"runtime/runs/{run.name}/selected.json", tree)
        self.assertIn(f"runtime/runs/{run.name}/reviews/2609.00001v1.md", tree)
        self.assertIn(f"runtime/runs/{run.name}/papers/2609.00001v1/first-page.txt", tree)
        self.assertNotIn(f"runtime/runs/{run.name}/papers/2609.00001v1/source.pdf", tree)
        self.assertEqual({}, json.loads(self.repo.state(result["commit"]))["completed_runs"])

    def test_index_uses_exact_remote_readme_when_local_readme_is_missing(self):
        history = ("# Existing digest archive\n\nScope must remain.\n\n## 日报与周报\n\n"
                   "- [2026-09-25｜日报（4 篇）](digests/2026-09-25/README.md)\n"
                   "- [2026-08-31—2026-09-06｜周报](digests/2026-09-06/README.md)\n\n"
                   "## Skill\n\nKeep this section.\n\n## 入选标准\n\nKeep this too.\n")
        (self.root / "README.md").write_text(history)
        git(self.root, "add", "README.md")
        git(self.root, "commit", "-m", "existing archive")
        git(self.root, "push", "origin", "main")
        run, _ = self.fixture()
        (self.root / "README.md").unlink()
        result = p.publish(self.repo, run / "prepared.json")
        published = self.repo.git("show", f"{result['commit']}:README.md").decode()
        self.assertIn("2026-09-25｜日报（4 篇）", published)
        self.assertIn("2026-08-31—2026-09-06｜周报", published)
        self.assertIn("2026-09-29｜日报（1 篇）", published)
        self.assertTrue(published.startswith("# Existing digest archive\n\nScope must remain."))
        self.assertTrue(published.endswith("## 入选标准\n\nKeep this too.\n"))

    def test_artifact_plan_retry_uses_base_readme_and_rejects_wrong_readback(self):
        run, _ = self.fixture()
        base = self.repo.fetch()
        args = (self.root, "artifacts", base, self.repo.tree(base))
        kwargs = {"remote_state": self.repo.state(base), "prepared": run / "prepared.json"}
        before = (self.root / "README.md").read_bytes()
        with self.assertRaisesRegex(ValueError, "requires README bytes"):
            p.make_plan(*args, **kwargs)
        with self.assertRaisesRegex(ValueError, "Remote README"):
            p.make_plan(*args, remote_readme=b"another revision", **kwargs)
        self.assertEqual(before, (self.root / "README.md").read_bytes())
        first = p.make_plan(*args, remote_readme=before, **kwargs)
        # An unsuccessful upload leaves generated files locally. The retry is
        # derived from the same remote base rather than those working files.
        (self.root / "README.md").write_text("unrelated local replacement")
        second = p.make_plan(*args, remote_readme=before, **kwargs)
        self.assertEqual(first, second)
        self.assertIn("Keep this section.", (self.root / "README.md").read_text())


if __name__ == "__main__":
    unittest.main()
