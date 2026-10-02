"""Offline regression cases; every paper and remote tree here is synthetic."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from test_reliability import d, PAPER
from test_sources import RSS_ITEM

UTC = timezone.utc


def fixture_run(root, coverage="covered"):
    state = d.new_state()
    d.atomic_write_json(d.Paths(root, "").state, state)
    run = d.Paths(root, "20260929").run_dir
    run.mkdir(parents=True)
    skill = d.release_identity(Path(d.__file__).parent.parent)
    papers = [{"arxiv_id": f"2609.0000{i}", "versioned_id": f"2609.0000{i}v1",
               "title": f"Synthetic fixture {i}", "abstract": "Synthetic offline fixture.",
               "authors": ["Fixture"], "categories": ["cs.IR"],
               "abs_url": f"https://arxiv.org/abs/2609.0000{i}v1",
               "pdf_url": f"https://arxiv.org/pdf/2609.0000{i}v1",
               "html_url": f"https://arxiv.org/html/2609.0000{i}v1"} for i in (1, 2, 3)]
    prepared = {"schema_version": 3, "candidates": papers,
                "skill": {"version": skill["version"], "fingerprint": skill["fingerprint"]},
                "state_sha256": d.json_hash(state),
                "window": {"start": "2026-09-28T05:00:00+00:00", "end": "2026-09-29T05:00:00+00:00"},
                "coverage": {"status": coverage, "rss_batch": "2026-09-29T04:00:00+00:00", "rss_batch_complete": True}}
    selected = {"paper_ids": [papers[0]["versioned_id"]], "decisions": {
        papers[0]["versioned_id"]: {"status": "selected", "stage": "fulltext", "reason": "Synthetic qualifying evidence"},
        papers[1]["versioned_id"]: {"status": "excluded", "stage": "abstract", "gate": "off_topic", "reason": "Synthetic unrelated task"},
        papers[2]["versioned_id"]: {"status": "pending", "stage": "fulltext", "reason": "Synthetic source unavailable"}},
        "evidence": {papers[0]["versioned_id"]: {"large_tech_company": "yes", "company": "Fixture platform",
            "company_evidence": "Synthetic PDF page 1", "online_ab": "yes", "online_ab_evidence": "Synthetic section 5 experiment"}}}
    d.atomic_write_json(run / "prepared.json", prepared)
    d.atomic_write_json(run / "selected.json", selected)
    d.atomic_write_json(run / "state-before.json", state)
    key = papers[0]["versioned_id"]
    directory = run / "papers" / key
    directory.mkdir(parents=True)
    for name in ("source.pdf", "source.txt", "first-page.txt"):
        (directory / name).write_text("Synthetic source bytes")
    for field, name, locator in (("company_source", "first-page.txt", "Page 1 affiliations"),
                                 ("online_ab_source", "source.txt", "Section 5 production experiment")):
        selected["evidence"][key][field] = {"path": f"papers/{key}/{name}", "locator": locator,
            "sha256": hashlib.sha256((directory / name).read_bytes()).hexdigest()}
    d.atomic_write_json(run / "selected.json", selected)
    source = {"pdf_path": str(directory / "source.pdf"), "markdown_path": str(directory / "source.txt"),
              "industry_signals": {"first_page_path": str(directory / "first-page.txt")}}
    hashes = d.source_hashes(source)
    d.atomic_write_json(directory / "manifest.json",
                        {**source, "status": "visual_review_passed", "source_hashes": hashes,
                         "visual_review": {"source_hashes": hashes},
                         "selected_figures": [], "figure_omission_reason": "Fixture has no image"})
    d.atomic_write_json(run / "reviews" / f"{key}.json", {"affiliations": ["Fixture"], "direction": "推荐精排",
        "keywords": ["测试", "机制", "证据"], "abstract_translation": "这是一份离线合成测试，不是实际论文。",
        "reading_guide": {"priority": 1, "problem": "合成测试问题", "increment": "合成测试方法",
                          "production_change": "没有真实生产实验"}})
    d.atomic_write_text(run / "reviews" / f"{key}.md", "## 导读\n\n合成测试内容。\n\n## 实验与部署证据\n\n无真实实验。\n")
    digest = d.assemble(run / "prepared.json", None, run / "selected.json")
    manifest_path = d.publication_manifest(root, run / "prepared.json", run / "selected.json", digest)
    manifest = d.load_json(manifest_path, {})
    commit = "b" * 40
    tree = {"commit_sha": commit, "tree": [{**x, "type": "blob"} for x in manifest["files"]]}
    receipt = run / "receipt.json"
    d.atomic_write_json(receipt, d.verify_publication(root, manifest, tree, commit))
    return run, digest, manifest, receipt


class DurableRunTests(unittest.TestCase):
    def test_published_inputs_resume_in_empty_workspace_then_next_batch_uses_rss(self):
        with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as fresh:
            old, fresh = Path(old), Path(fresh)
            run, digest, manifest, receipt = fixture_run(old)
            # Simulate a crash after publishing artifacts but before saving state.
            for file in manifest["files"]:
                target = fresh / file["path"]; target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(old / file["path"], target)
            new_run = d.Paths(fresh, "20260929").run_dir
            shutil.copyfile(run / "publication-manifest.json", new_run / "publication-manifest.json")
            d.atomic_write_json(d.Paths(fresh, "").state, d.load_json(new_run / "state-before.json", {}))
            d.restore_review_evidence(fresh, new_run / "prepared.json", new_run / "selected.json")
            commit = "b" * 40
            tree = {"commit_sha": commit, "tree": [{**x, "type": "blob"} for x in manifest["files"]]}
            new_receipt = new_run / "receipt.json"
            d.atomic_write_json(new_receipt, d.verify_publication(fresh, manifest, tree, commit))
            args = (fresh, new_run / "prepared.json", fresh / manifest["digest_path"], new_run / "selected.json")
            d.finish(*args, receipt_path=new_receipt)
            state_path = d.Paths(fresh, "").state; first_state = state_path.read_bytes()
            d.finish(*args, receipt_path=new_receipt)
            self.assertEqual(first_state, state_path.read_bytes(), "resumed finish must be idempotent")
            state = d.read_state(state_path)
            self.assertIn("2609.00001v1", state["digested_versions"])
            self.assertNotIn("2609.00003v1", state["screened_versions"])
            self.assertIn("2609.00003v1", state["pending_versions"])
            self.assertEqual("2026-09-29T04:00:00+00:00", state["last_rss_batch"])
            build = datetime(2026, 9, 30, 4, tzinfo=UTC)
            batch = [{**PAPER, "announce_type": "new", "published": build.isoformat()}]
            with patch.object(d, "request_bytes", return_value=(b"snapshot", d.RSS_URL, "")), \
                 patch.object(d, "parse_rss", return_value=(batch, build, set())), \
                 patch.object(d, "parse_atom", side_effect=AssertionError("API should not be needed")):
                d.capture(fresh)
                next_path = d.prepare(fresh, now=datetime(2026, 9, 30, 5, tzinfo=UTC))
            self.assertEqual(["2609.00003v1"], [x["versioned_id"] for x in d.load_json(next_path, {})["candidates"]])

    def test_limited_coverage_persists_gap_and_never_advances_covered_watermark(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, digest, _, receipt = fixture_run(root, "limited")
            result = d.finish(root, run / "prepared.json", digest, run / "selected.json", receipt_path=receipt)
            state = d.read_state(d.Paths(root, "").state)
            report = d.load_json(result, {})
            self.assertEqual("verified", report["publication_status"])
            self.assertEqual("limited", report["coverage_status"])
            self.assertEqual("partial", report["status"])
            self.assertEqual(1, len(state["coverage_gaps"]))
            self.assertNotIn("last_covered_at", state)
            self.assertIn("last_discovery_at", state)

    def test_current_success_preserves_legacy_gap_and_covered_watermark(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, _, _, receipt = fixture_run(root)
            state_path = d.Paths(root, "").state
            state = d.read_state(state_path)
            gap = {"id": "legacy-gap", "start": "2026-09-25T00:00:00+00:00",
                   "end": "2026-09-25T23:00:00+00:00", "reason": "Legacy announcement snapshot missing"}
            watermark = "2026-09-24T05:00:00+00:00"
            state.update(coverage_gaps=[gap], last_covered_at=watermark)
            d.atomic_write_json(state_path, state)
            d.atomic_write_json(run / "state-before.json", state)
            prepared = d.load_json(run / "prepared.json", {})
            prepared.update(state_sha256=d.json_hash(state), open_coverage_gaps=[gap])
            d.atomic_write_json(run / "prepared.json", prepared)
            selected = d.load_json(run / "selected.json", {})
            selected["decisions"]["2609.00003v1"] = {
                "status": "excluded", "stage": "abstract", "gate": "off_topic", "reason": "Synthetic unrelated task"}
            d.atomic_write_json(run / "selected.json", selected)
            digest = d.assemble(run / "prepared.json", None, run / "selected.json")
            manifest = d.load_json(d.publication_manifest(root, run / "prepared.json", run / "selected.json", digest), {})
            commit = "c" * 40
            tree = {"commit_sha": commit, "tree": [{**item, "type": "blob"} for item in manifest["files"]]}
            d.atomic_write_json(receipt, d.verify_publication(root, manifest, tree, commit))
            report = d.load_json(d.finish(root, run / "prepared.json", digest, run / "selected.json", receipt_path=receipt), {})
            final_state = d.read_state(state_path)
            self.assertEqual("success", report["status"])
            self.assertEqual("covered", report["coverage_status"])
            self.assertEqual("limited", report["historical_coverage_status"])
            self.assertEqual("complete", report["screening_status"])
            self.assertEqual([gap], final_state["coverage_gaps"])
            self.assertEqual([gap], report["open_coverage_gaps"])
            self.assertEqual(watermark, final_state["last_covered_at"])
            self.assertEqual(prepared["window"]["end"], final_state["last_discovery_at"])

    def test_missing_receipt_does_not_change_state(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, digest, _, _ = fixture_run(root)
            state_path = d.Paths(root, "").state; before = state_path.read_bytes()
            with self.assertRaisesRegex(ValueError, "receipt"):
                d.finish(root, run / "prepared.json", digest, run / "selected.json")
            self.assertEqual(before, state_path.read_bytes())

    def test_concurrent_state_change_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, digest, _, receipt = fixture_run(root)
            path = d.Paths(root, "").state; state = d.read_state(path); state["other_run"] = "new"
            d.atomic_write_json(path, state); before = path.read_bytes()
            with self.assertRaisesRegex(ValueError, "state changed"):
                d.finish(root, run / "prepared.json", digest, run / "selected.json", receipt_path=receipt)
            self.assertEqual(before, path.read_bytes())

    def test_corrupt_or_missing_state_never_becomes_bootstrap(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); path = d.Paths(root, "").state
            with self.assertRaisesRegex(ValueError, "missing"):
                d.read_state(path)
            d.atomic_write_text(path, "{truncated")
            with self.assertRaisesRegex(ValueError, "unreadable"):
                d.read_state(path)
            with self.assertRaisesRegex(ValueError, "already exists"):
                d.init_state(root, None, True)

    def test_wrong_or_truncated_remote_bytes_block_publication(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); _, _, manifest, _ = fixture_run(root)
            commit = "b" * 40
            tree = {"commit_sha": commit, "tree": [{**x, "type": "blob"} for x in manifest["files"]]}
            tree["tree"][0]["size"] -= 1
            with self.assertRaisesRegex(ValueError, "Remote bytes"):
                d.verify_publication(root, manifest, tree, commit)
            tree["truncated"] = True
            with self.assertRaisesRegex(ValueError, "complete recursive tree"):
                d.verify_publication(root, manifest, tree, commit)

    def test_failed_read_cannot_be_fulltext_exclusion(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, _, _, _ = fixture_run(root)
            path = run / "selected.json"; value = d.load_json(path, {})
            value["decisions"]["2609.00003v1"] = {"status": "excluded", "stage": "fulltext",
                "gate": "online_ab", "read_status": "unavailable", "reason": "download failed"}
            d.atomic_write_json(path, value)
            with self.assertRaisesRegex(ValueError, "otherwise pending"):
                d.read_screening(d.load_json(run / "prepared.json", {}), path)

    def test_exclusion_source_must_belong_to_paper_and_match_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, _, _, _ = fixture_run(root)
            path = run / "selected.json"; value = d.load_json(path, {})
            source = run / "papers/2609.00003v1/first-page.txt"; d.atomic_write_text(source, "University fixture")
            value["decisions"]["2609.00003v1"] = {"status": "excluded", "stage": "fulltext", "gate": "company",
                "read_status": "partial", "reason": "Only university authors", "source": {
                    "path": source.relative_to(run).as_posix(), "locator": "page 1",
                    "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}}
            d.atomic_write_json(path, value)
            self.assertEqual("excluded", d.read_screening(d.load_json(run / "prepared.json", {}), path)["2609.00003v1"]["status"])
            source.write_text("changed")
            with self.assertRaisesRegex(ValueError, "hash"):
                d.read_screening(d.load_json(run / "prepared.json", {}), path)

    def test_unknown_math_macro_is_rejected_by_parser(self):
        self.assertTrue(d.lint_markdown_math(r"$\thisMacroDoesNotExist{x}$"))
        self.assertEqual([], d.lint_markdown_math(r"$\frac{x}{1+\exp(-x)}$"))

    def test_late_same_day_capture_is_offline_at_prepare(self):
        build = datetime(2026, 9, 29, 4, tzinfo=UTC)
        coverage = d.announcement_coverage([{"announcement_at": build.isoformat(), "skipped_days": []}],
            {"last_rss_batch": "2026-09-28T04:00:18+00:00"},
            datetime(2026,9,28,23,tzinfo=UTC), datetime(2026,9,29,16,tzinfo=UTC))
        self.assertEqual("covered", coverage["status"])

    def test_complete_snapshot_repair_enqueues_candidates_before_closing_gap(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); state = d.new_state()
            state["coverage_gaps"] = [{"id": "gap", "start": "2026-09-14T00:00:00+00:00",
                "end": "2026-09-14T06:00:00+00:00", "reason": "missing batch"}]
            d.atomic_write_json(d.Paths(root, "").state, state)
            rss = root / "official-snapshot.xml"; rss.write_bytes(RSS_ITEM)
            d.repair_coverage(root, "gap", [rss])
            fixed = d.read_state(d.Paths(root, "").state)
            self.assertEqual([], fixed["coverage_gaps"])
            self.assertIn("2609.12345v1", fixed["pending_versions"])
            self.assertTrue((root / "runtime/coverage-repairs/gap/rss-000.xml").is_file())

    def test_replay_can_never_finalize_or_publish(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as replay:
            root = Path(td); run, _, _, _ = fixture_run(root)
            dest = Path(replay); d.init_state(dest, None, True)
            copied = d.replay_snapshot(dest, run / "prepared.json", "20260929")
            value = d.load_json(copied, {})
            self.assertTrue(value["replay"])
            self.assertEqual(d.load_json(run / "prepared.json", {})["candidates"], value["candidates"])
            shutil.copyfile(run / "selected.json", copied.parent / "selected.json")
            shutil.copytree(run / "reviews", copied.parent / "reviews")
            shutil.copytree(run / "papers", copied.parent / "papers")
            digest = d.assemble(copied, None, copied.parent / "selected.json")
            with self.assertRaisesRegex(ValueError, "preview-only"):
                d.publication_manifest(dest, copied, copied.parent / "selected.json", digest)
            with self.assertRaisesRegex(ValueError, "Replay can only"):
                d.finish(dest, copied, digest, copied.parent / "selected.json")

    def test_pdf_screen_and_fallback_use_local_text_extraction(self):
        import pymupdf
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); run, _, _, _ = fixture_run(root)
            prepared = d.load_json(run / "prepared.json", {})
            paper = prepared["candidates"][0]
            doc = pymupdf.open()
            for number in (1, 2):
                page = doc.new_page()
                page.insert_text((40, 20), "arXiv:" + paper["versioned_id"])
                page.insert_text((40, 60), paper["title"])
                page.insert_textbox(pymupdf.Rect(40, 60, 550, 800),
                                    ("Synthetic offline fixture. University fixture. " * 70) + f" Page {number}", fontsize=10)
            raw = doc.tobytes(); doc.close()
            shortlist = run / "shortlist.json"
            d.atomic_write_json(shortlist, {"paper_ids": [paper["versioned_id"]]})
            with patch.object(d, "request_bytes", return_value=(raw, paper["pdf_url"], "application/pdf")):
                d.screen_candidates(run / "prepared.json", shortlist)
                directory = run / "papers" / paper["versioned_id"]
                result = d.pdf_to_markdown(paper, directory)
            self.assertIn(result["method"], {"pdf_poppler", "pdf_pymupdf_text"})
            self.assertEqual("awaiting_visual_review", result["status"])
            self.assertEqual(2, result["checks"]["page_count"])
            self.assertIn("University fixture", (directory / "first-page.txt").read_text())


if __name__ == "__main__":
    unittest.main()
