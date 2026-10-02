"""Platform-neutral deterministic pipeline for a daily arXiv cs.IR digest."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Iterable
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from state_store import (VERSION, SCHEMA, blob_sha, json_hash, new_state, read_state,
                         release_identity, make_publication_manifest, verify_publication,
                         require_receipt, repository_path, validate_state)

UTC = timezone.utc
SHANGHAI = timezone(timedelta(hours=8), name="Asia/Shanghai")
CATEGORY = "cs.IR"
API_ENDPOINTS = ("https://export.arxiv.org/api/query", "https://arxiv.org/api/query")
RSS_URL = "https://rss.arxiv.org/rss/cs.IR"
USER_AGENT = "daily-arxiv-digest/3.0 (personal research digest)"
ARXIV_ID_PATTERN = r"(?:[a-z-]+/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?"
SUCCESS_STATUSES = {"verified", "visual_review_passed"}

def extract_arxiv_id(value: str) -> str:
    match = re.search(ARXIV_ID_PATTERN, value or "", re.I)
    return match.group(0) if match else ""


def base_arxiv_id(value: str) -> str:
    return re.sub(r"v\d+$", "", extract_arxiv_id(value), flags=re.I)


def normalize_text(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (value or "").lower()))


def title_similarity(left: str, right: str) -> float:
    a, b = normalize_text(left), normalize_text(right)
    if not a or not b:
        return 0.0
    # PDF line wrapping may split a title word: RECOMMEN-\nDATION.
    # Accept an exact normalized title after joining only line-end hyphens;
    # retain the original comparison for genuine hyphenated compounds.
    joined = [normalize_text(re.sub(r"(?<=[A-Za-z])[-\u00ad][ \t]*\r?\n[ \t]*(?=[A-Za-z])", "", x))
              for x in (left, right)]
    if joined[0] and joined[1] and (joined[0] in joined[1] or joined[1] in joined[0]):
        return 1.0
    if a in b or b in a:
        return 1.0
    sequence = SequenceMatcher(None, a, b).ratio()
    aw, bw = set(a.split()), set(b.split())
    return max(sequence, len(aw & bw) / max(1, len(aw | bw)))


def source_coverage(expected: str, actual: str) -> float:
    expected_words = set(normalize_text(expected).split())
    actual_words = set(normalize_text(actual).split())
    return len(expected_words & actual_words) / max(1, len(expected_words))


def parse_time(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=parsed.tzinfo or UTC).astimezone(UTC)
    except (ValueError, AttributeError):
        return None


def atomic_write_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as handle:
        handle.write(content)
        temporary = Path(handle.name)
    os.replace(temporary, path)


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        handle.write(content)
        temporary = Path(handle.name)
    os.replace(temporary, path)


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read JSON {path}: {exc}") from exc


def request_bytes(
    url: str, *, params: dict[str, Any] | None = None, attempts: int = 3
) -> tuple[bytes, str, str]:
    import requests

    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            response = requests.get(
                url,
                params=params,
                headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
                timeout=(15, 90),
                allow_redirects=True,
            )
            if response.status_code in {429, 503} and attempt + 1 < attempts:
                retry_after = response.headers.get("Retry-After", "")
                try:
                    delay = float(retry_after)
                except ValueError:
                    try:
                        delay = (parsedate_to_datetime(retry_after) - datetime.now(UTC)).total_seconds()
                    except (TypeError, ValueError):
                        delay = 3 * 2 ** attempt
                time.sleep(min(max(delay, 3), 30))
                continue
            response.raise_for_status()
            return response.content, response.url, response.headers.get("content-type", "")
        except requests.RequestException as exc:
            last_error = exc
            # Missing/forbidden resources do not become available on retry.
            if isinstance(exc, requests.HTTPError) and exc.response is not None:
                if exc.response.status_code not in {408, 429, 500, 502, 503, 504}:
                    break
            if attempt + 1 < attempts:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"request failed: {url}: {last_error}")


def parse_atom(payload: bytes) -> list[dict[str, Any]]:
    root = ET.fromstring(payload)
    ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
    papers: list[dict[str, Any]] = []
    for entry in root.findall("a:entry", ns):
        abs_url = (entry.findtext("a:id", default="", namespaces=ns) or "").strip()
        versioned_id = extract_arxiv_id(abs_url)
        if not re.fullmatch(r"(?:[a-z-]+/\d{7}|\d{4}\.\d{4,5})v\d+", versioned_id):
            raise ValueError("API entry must provide an exact version ID")
        links = {
            node.get("type", ""): node.get("href", "")
            for node in entry.findall("a:link", ns)
        }
        primary = entry.find("x:primary_category", ns)
        categories = [node.get("term", "") for node in entry.findall("a:category", ns)]
        papers.append(
            {
                "arxiv_id": base_arxiv_id(versioned_id),
                "versioned_id": versioned_id,
                "title": " ".join((entry.findtext("a:title", default="", namespaces=ns) or "").split()),
                "abstract": " ".join((entry.findtext("a:summary", default="", namespaces=ns) or "").split()),
                "authors": [
                    " ".join((node.findtext("a:name", default="", namespaces=ns) or "").split())
                    for node in entry.findall("a:author", ns)
                ],
                "published": entry.findtext("a:published", default="", namespaces=ns),
                "updated": entry.findtext("a:updated", default="", namespaces=ns),
                "primary_category": primary.get("term", "") if primary is not None else "",
                "categories": categories,
                "abs_url": f"https://arxiv.org/abs/{versioned_id}",
                "pdf_url": links.get("application/pdf") or f"https://arxiv.org/pdf/{versioned_id}",
                "html_url": f"https://arxiv.org/html/{versioned_id}",
            }
        )
    return papers


def parse_rss(payload: bytes) -> tuple[list[dict[str, Any]], datetime, set[str]]:
    root = ET.fromstring(payload)
    channel = root.find("channel")
    if channel is None:
        raise ValueError("RSS feed has no channel")
    skipped = {
        (node.text or "").strip().lower()
        for node in channel.findall("./skipDays/day")
        if (node.text or "").strip()
    }
    namespace = {
        "arxiv": "http://arxiv.org/schemas/atom",
        "dc": "http://purl.org/dc/elements/1.1/",
    }
    papers = []
    for item in channel.findall("item"):
        description = item.findtext("description", default="")
        match = re.match(
            rf"\s*arXiv:({ARXIV_ID_PATTERN})\s+Announce Type:\s*([^\s]+)\s+Abstract:\s*(.*)",
            description,
            flags=re.I | re.S,
        )
        if not match:
            raise ValueError("RSS item has an unsupported description")
        versioned_id, announce_type, abstract = match.groups()
        if not re.fullmatch(r"(?:[a-z-]+/\d{7}|\d{4}\.\d{4,5})v\d+", versioned_id):
            raise ValueError("RSS entry must provide an exact version ID")
        published = parsedate_to_datetime(
            item.findtext("pubDate", default="")
        ).astimezone(UTC)
        categories = [
            (node.text or "").strip()
            for node in item.findall("category")
            if (node.text or "").strip()
        ]
        creator = item.findtext("dc:creator", default="", namespaces=namespace)
        papers.append(
            {
                "arxiv_id": base_arxiv_id(versioned_id),
                "versioned_id": versioned_id,
                "title": " ".join(item.findtext("title", default="").split()),
                "abstract": " ".join(abstract.split()),
                "authors": [name.strip() for name in creator.split(",") if name.strip()],
                "published": published.isoformat(),
                "updated": published.isoformat(),
                "primary_category": "",
                "categories": categories,
                "announce_type": announce_type.lower(),
                "abs_url": f"https://arxiv.org/abs/{versioned_id}",
                "pdf_url": f"https://arxiv.org/pdf/{versioned_id}",
                "html_url": f"https://arxiv.org/html/{versioned_id}",
            }
        )
    # lastBuildDate is cache generation time, not announcement identity.
    batch_text = channel.findtext("pubDate", default="").strip()
    try:
        batch = parsedate_to_datetime(batch_text).astimezone(UTC) if batch_text else (
            parse_time(papers[0]["published"]) if papers else None
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("RSS has no valid announcement date") from exc
    if batch is None or any(parse_time(p["published"]).date() != batch.date() for p in papers):
        raise ValueError("RSS must describe one dated announcement batch")
    return papers, batch, skipped


def determine_window(
    state: dict[str, Any], now: datetime, initial_hours: int, overlap_hours: int
) -> tuple[datetime, datetime]:
    end = now.astimezone(UTC)
    previous = parse_time(state.get("last_discovery_at", ""))
    start = previous - timedelta(hours=overlap_hours) if previous else end - timedelta(hours=initial_hours)
    return start, end


def capture(workspace: Path, *, now: datetime | None = None) -> Path:
    """Persist an official announcement before any state or review operation."""
    payload, source, _ = request_bytes(RSS_URL, attempts=2)
    papers, announcement, skipped = parse_rss(payload)
    directory = workspace / "runtime" / "batches" / announcement.date().isoformat()
    path = directory / "batch.json"
    identity = {"announcement_at": announcement.isoformat(),
                "skipped_days": sorted(skipped), "papers": papers}
    if path.exists():
        existing = load_json(path, None)
        if any(existing[key] != value for key, value in identity.items()):
            raise ValueError(f"Conflicting RSS announcement for {announcement.date()}")
        return path
    atomic_write_bytes(directory / "rss.xml", payload)
    atomic_write_json(path, {**identity, "source": source,
                            "rss_sha256": hashlib.sha256(payload).hexdigest(),
                            "captured_at": (now or datetime.now(UTC)).astimezone(UTC).isoformat()})
    return path


def backfill(workspace: Path, start: datetime, end: datetime, *,
             page_size: int = 100, max_pages: int = 20, primary_only: bool = False) -> Path:
    """Save a successful API submission-window query independently of daily RSS."""
    if start > end:
        raise ValueError("Backfill start must be before end")
    window = {"start": start.astimezone(UTC).isoformat(), "end": end.astimezone(UTC).isoformat()}
    directory = workspace / "runtime" / "backfills" / json_hash({**window, "primary_only": primary_only})[:16]
    path = directory / "history.json"
    if path.exists():
        return path
    papers: dict[str, dict[str, Any]] = {}
    sources, snapshots = [], []
    for page in range(max_pages):
        params = {"search_query": f"cat:{CATEGORY}", "start": page * page_size,
                  "max_results": page_size, "sortBy": "submittedDate", "sortOrder": "descending"}
        failures = []
        for endpoint in API_ENDPOINTS:
            try:
                payload, source, _ = request_bytes(endpoint, params=params)
                entries = parse_atom(payload)
                break
            except (RuntimeError, ValueError, ET.ParseError) as exc:
                failures.append(str(exc))
        else:
            raise RuntimeError("arXiv API endpoints failed: " + " | ".join(failures))
        snapshot = directory / f"api-{page:03d}.xml"
        atomic_write_bytes(snapshot, payload)
        snapshots.append(repository_path(snapshot, workspace))
        sources.append(source)
        oldest = None
        for paper in entries:
            published = parse_time(paper["published"])
            if published:
                oldest = published if oldest is None else min(oldest, published)
            if published and start <= published <= end and CATEGORY in paper["categories"]:
                if not primary_only or paper["primary_category"] == CATEGORY:
                    papers[paper["versioned_id"]] = paper
        if not entries or len(entries) < page_size or oldest and oldest < start:
            atomic_write_json(path, {"window": window, "primary_only": primary_only,
                                    "sources": sources, "source_paths": snapshots,
                                    "papers": sorted(papers.values(), key=lambda item: item["published"], reverse=True)})
            return path
        if page + 1 < max_pages:
            time.sleep(3)
    raise RuntimeError("API page limit reached before the start of the backfill window")


def announcement_coverage(batches: list[dict[str, Any]], state: dict[str, Any],
                          start: datetime, end: datetime) -> dict[str, Any]:
    """RSS certifies announcement dates; API submission windows cannot fill them."""
    if not batches:
        return {"basis": "announcement_batch", "status": "limited", "note": "No captured RSS batch."}
    batches = sorted(batches, key=lambda item: item["announcement_at"])
    latest = parse_time(batches[-1]["announcement_at"])
    dates = {parse_time(item["announcement_at"]).date() for item in batches}
    skipped = set.intersection(*(set(item["skipped_days"]) for item in batches))
    previous = parse_time(state.get("last_rss_batch", ""))
    day = previous.date() + timedelta(days=1) if previous else start.date()
    missing = []
    while day <= end.date():
        if day not in dates and day.strftime("%A").lower() not in skipped:
            missing.append(day.isoformat())
        day += timedelta(days=1)
    coverage = {"basis": "announcement_batch", "status": "limited" if missing else "covered",
                "rss_batch": latest.isoformat(), "rss_batch_complete": True,
                "announcement_date": latest.date().isoformat()}
    if missing:
        coverage.update(missing_announcement_dates=missing,
                        note="Missing official announcement snapshots: " + ", ".join(missing))
    return coverage


def enqueue(workspace: Path, paper_path: Path, reason: str, *, now: datetime | None = None) -> Path:
    paper = load_json(paper_path, None)
    required = ("versioned_id", "title", "abstract", "authors", "categories", "abs_url", "pdf_url", "html_url")
    if not isinstance(paper, dict) or any(not paper.get(key) for key in required):
        raise ValueError("Enqueue requires complete paper metadata including original abstract and source URLs")
    if not re.fullmatch(r"(?:[a-z-]+/\d{7}|\d{4}\.\d{4,5})v\d+", paper["versioned_id"]) or not reason.strip():
        raise ValueError("Enqueue requires an exact version ID and a reason")
    path = workspace / "runtime" / "inbox" / f"{paper['versioned_id'].replace('/', '_')}.json"
    atomic_write_json(path, {"paper": paper, "reason": reason,
                            "requested_at": (now or datetime.now(UTC)).astimezone(UTC).isoformat()})
    return path


@dataclass
class Paths:
    workspace: Path
    run_date: str

    @property
    def base(self) -> Path:
        return self.workspace / "runtime"

    @property
    def state(self) -> Path:
        return self.base / "state.json"

    @property
    def run_dir(self) -> Path:
        return self.base / "runs" / self.run_date

    @property
    def prepared(self) -> Path:
        return self.run_dir / "prepared.json"

    @property
    def digest(self) -> Path:
        return self.workspace / "digests" / f"{self.run_date[:4]}-{self.run_date[4:6]}-{self.run_date[6:8]}" / "README.md"


def prepare(workspace: Path, *, initial_hours: int = 72, overlap_hours: int = 6,
            now: datetime | None = None) -> Path:
    """Build one review run from durable sources, without network or rendering tools."""
    now = (now or datetime.now(UTC)).astimezone(UTC)
    paths = Paths(workspace, now.astimezone(SHANGHAI).strftime("%Y%m%d"))
    state = read_state(paths.state)
    if paths.prepared.exists():
        raise ValueError("run already exists; reuse its prepared.json or use an isolated workspace")
    unfinished = unfinished_runs(workspace, state)
    if unfinished:
        raise ValueError("Resume unfinished run before prepare: " + ", ".join(unfinished))
    skill = release_identity(Path(__file__).resolve().parent.parent)
    start, end = determine_window(state, now, initial_hours, overlap_hours)
    screened, pending = state["screened_versions"], state["pending_versions"]
    delivered = state["digested_versions"]
    fetched, batches, sources, source_paths = {}, [], [], []
    previous = parse_time(state.get("last_rss_batch", ""))
    coverage_start = previous.date() + timedelta(days=1) if previous else start.date()
    saved = [(path, load_json(path, None)) for path in sorted((paths.base / "batches").glob("*/batch.json"))]
    saved = [(path, batch) for path, batch in saved if parse_time(batch["announcement_at"]) <= end]
    for index, (path, batch) in enumerate(saved):
        new_papers = [paper for paper in batch["papers"] if paper["announce_type"] in {"new", "cross"}
                      and paper["versioned_id"] not in screened and paper["versioned_id"] not in delivered]
        for_coverage = parse_time(batch["announcement_at"]).date() >= coverage_start or index == len(saved) - 1
        if not new_papers and not for_coverage:
            continue
        raw = path.with_name("rss.xml")
        if hashlib.sha256(raw.read_bytes()).hexdigest() != batch["rss_sha256"]:
            raise ValueError(f"Captured RSS differs from batch metadata: {raw}")
        if for_coverage:
            batches.append(batch)
        sources.append(batch["source"])
        source_paths += [repository_path(path, workspace), repository_path(raw, workspace)]
        fetched.update({paper["versioned_id"]: paper for paper in new_papers})
    for path in sorted((paths.base / "backfills").glob("*/history.json")):
        history = load_json(path, None)
        new_papers = [paper for paper in history["papers"] if parse_time(paper["published"]) <= end
                      and paper["versioned_id"] not in screened and paper["versioned_id"] not in delivered]
        if not new_papers:
            continue
        fetched.update({paper["versioned_id"]: paper for paper in new_papers})
        sources += history["sources"]
        source_paths += [repository_path(path, workspace), *history["source_paths"]]
    merged = {key: item["paper"] for key, item in pending.items()}
    merged.update(fetched)
    intake = {}
    for path in sorted((paths.base / "inbox").glob("*.json")):
        item = load_json(path, None)
        paper = item["paper"]; key = paper["versioned_id"]
        requested = parse_time(item["requested_at"])
        consumed_request = screened.get(key, {}).get("intake_requested_at")
        if key in delivered or requested > now or consumed_request == item["requested_at"]:
            continue
        merged[key] = paper
        intake[key] = {"reason": item["reason"], "requested_at": item["requested_at"]}
    candidates = list(merged.values())
    payload = {
        "schema_version": SCHEMA, "status": "prepared", "category": CATEGORY,
        "primary_only": False, "generated_at": now.isoformat(),
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "sources": list(dict.fromkeys(sources)), "source_paths": sorted(set(source_paths)),
        "coverage": announcement_coverage(batches, state, start, end),
        "open_coverage_gaps": state["coverage_gaps"], "state_sha256": json_hash(state),
        "skill": {"version": skill["version"], "fingerprint": skill["fingerprint"]},
        "counts": {"captured_candidates": len(fetched), "new_candidates": len(candidates)},
        "intake": intake, "candidates": candidates,
    }
    atomic_write_json(paths.run_dir / "state-before.json", state)
    atomic_write_json(paths.prepared, payload)
    return paths.prepared


def html_to_markdown(paper: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    from bs4 import BeautifulSoup
    from markdownify import markdownify

    try:
        payload, final_url, content_type = request_bytes(paper["html_url"], attempts=2)
    except RuntimeError as exc:
        return {"status": "unavailable", "source_url": paper["html_url"], "error": str(exc)}
    if "html" not in content_type.lower() or b"<html" not in payload[:1200].lower():
        return {"status": "unavailable", "source_url": final_url, "error": "Response is not HTML"}
    soup = BeautifulSoup(payload, "html.parser")
    page_text = soup.get_text(" ", strip=True)
    found_id = extract_arxiv_id(
        (re.search(rf"arXiv:({ARXIV_ID_PATTERN})", page_text, re.I) or ["", ""])[1]
    )
    title_node = soup.select_one("h1.ltx_title_document") or soup.find("h1")
    detected_title = title_node.get_text(" ", strip=True) if title_node else ""
    detected_title = re.sub(r"^Title:\s*", "", detected_title, flags=re.I)
    abstract_node = soup.select_one(".ltx_abstract")
    detected_abstract = abstract_node.get_text(" ", strip=True) if abstract_node else ""
    article = soup.select_one("article") or soup.select_one("main")
    if article is None:
        return {"status": "unavailable", "source_url": final_url, "error": "HTML has no article"}
    warnings = len(soup.select(".ltx_ERROR, .ltx_missing, .ltx_note_error"))
    warnings += len(re.findall(r"conversion (?:error|failed)", page_text, re.I))
    markdown = markdownify(str(article), heading_style="ATX", bullets="-")
    markdown = re.sub(r"\n{4,}", "\n\n\n", markdown).strip()
    checks = {
        "expected_versioned_id": paper["versioned_id"],
        "detected_versioned_id": found_id,
        "version_match": found_id.lower() == paper["versioned_id"].lower(),
        "title_similarity": round(title_similarity(paper["title"], detected_title), 4),
        "abstract_coverage": round(source_coverage(paper["abstract"], detected_abstract), 4),
        "characters": len(markdown),
        "conversion_warning_count": warnings,
    }
    ok = (
        checks["version_match"]
        and checks["title_similarity"] >= 0.82
        and checks["abstract_coverage"] >= 0.65
        and len(markdown) >= 4000
        and warnings == 0
    )
    path = output_dir / ("paper.md" if ok else "paper-html-unverified.md")
    atomic_write_text(
        path,
        f"<!-- source: {final_url}; arXiv: {paper['versioned_id']} -->\n\n{markdown}\n",
    )
    return {
        "method": "arxiv_html",
        "status": "verified" if ok else "needs_manual_review",
        "markdown_path": str(path.resolve()),
        "source_url": final_url,
        "checks": checks,
    }


def ensure_pdf(paper: dict[str, Any], output_dir: Path) -> Path:
    import pymupdf
    path = output_dir / f"{paper['versioned_id']}.pdf"
    if not path.is_file():
        errors = []
        for url in dict.fromkeys((paper["pdf_url"], f"https://export.arxiv.org/pdf/{paper['versioned_id']}")):
            try:
                payload, final_url, _ = request_bytes(url, attempts=2)
                if not payload.startswith(b"%PDF") or extract_arxiv_id(final_url) != paper["versioned_id"]:
                    raise ValueError("PDF response or exact version mismatch")
                atomic_write_bytes(path, payload)
                break
            except (RuntimeError, ValueError) as exc:
                errors.append(str(exc))
        else:
            raise RuntimeError("PDF unavailable: " + " | ".join(errors))
    with pymupdf.open(path) as doc:
        if not doc.page_count:
            raise ValueError("PDF has no pages")
        detected = pdf_version_id(doc[0])
        if not detected:
            raise ValueError("PDF own version stamp unavailable; manual identity review required")
        if detected.lower() != paper["versioned_id"].lower():
            raise ValueError(f"PDF version mismatch: expected {paper['versioned_id']}, found {detected}")
    return path


def pdf_version_id(page: Any) -> str:
    """Read arXiv's standalone first-page margin stamp, never bibliography IDs."""
    ids = set()
    width, height = page.rect.width, page.rect.height
    for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
        if not (x1 <= width * .10 or x0 >= width * .90 or
                y1 <= height * .10 or y0 >= height * .90):
            continue
        match = re.fullmatch(
            rf"\s*arXiv:\s*({ARXIV_ID_PATTERN})\s*(?:\[[^\]\n]+\])?"
            r"\s*(?:\d{1,2}\s+[A-Za-z]{3}\s+\d{4})?\s*", text, re.I,
        )
        if match and re.search(r"v\d+$", match[1], re.I):
            ids.add(match[1])
    if len(ids) > 1:
        raise ValueError("PDF contains conflicting own version stamps")
    return next(iter(ids), "")


def source_hashes(result: dict[str, Any]) -> dict[str, str]:
    """Bind cached extraction and review to the bytes actually read."""
    paths = {key: result.get(key) for key in ("pdf_path", "markdown_path")}
    paths["first_page_path"] = result.get("industry_signals", {}).get("first_page_path")
    return {key: hashlib.sha256(Path(path).read_bytes()).hexdigest()
            for key, path in paths.items() if path}


def sources_unchanged(result: dict[str, Any]) -> bool:
    try:
        recorded = result.get("source_hashes", {})
        return set(recorded) == {"pdf_path", "markdown_path", "first_page_path"} and recorded == source_hashes(result)
    except OSError:
        return False


def extract_pdf_text(pdf_path: Path) -> tuple[list[str], str]:
    import pymupdf
    # Poppler reads local bytes; fallback stays inside PyMuPDF, without layout/OCR services.
    if shutil.which("pdftotext"):
        result = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(pdf_path), "-"],
                                capture_output=True, text=True, timeout=90)
        if result.returncode == 0:
            pages = result.stdout.split("\f")
            if pages and not pages[-1].strip():
                pages.pop()
            return pages, "pdf_poppler"
    with pymupdf.open(pdf_path) as doc:
        return [page.get_text("text", sort=True) for page in doc], "pdf_pymupdf_text"


def screen_candidates(prepared_path: Path, shortlist_path: Path) -> Path:
    prepared = load_json(prepared_path, {})
    rows = []
    for paper in read_selected(prepared, shortlist_path):
        directory = prepared_path.parent / "papers" / paper["versioned_id"]
        directory.mkdir(parents=True, exist_ok=True)
        result = {"paper": paper}
        try:
            result = pdf_source(paper, directory)
        except Exception as exc:
            result.update(status="unavailable", error=str(exc))
        atomic_write_json(directory / "screening.json", result)
        rows.append({"versioned_id": paper["versioned_id"], "status": result["status"],
                     "screening_path": str(directory / "screening.json")})
    path = prepared_path.parent / "screening-index.json"
    atomic_write_json(path, {"papers": rows})
    return path


def pdf_source(paper: dict[str, Any], directory: Path) -> dict[str, Any]:
    """One PDF extraction shared by screening, materialization and signals."""
    import pymupdf
    cached = load_json(directory / "screening.json", {})
    if cached.get("paper", {}).get("versioned_id") == paper["versioned_id"] and sources_unchanged(cached):
        return cached
    pdf = ensure_pdf(paper, directory)
    pages, method = extract_pdf_text(pdf)
    text = "\n\n".join(f"# PDF 第 {i} 页\n\n{x}" for i, x in enumerate(pages, 1))
    atomic_write_text(directory / "screening.txt", text)
    with pymupdf.open(pdf) as doc:
        atomic_write_text(directory / "first-page.txt", doc[0].get_text("text", sort=True))
        checks = {"expected_versioned_id": paper["versioned_id"], "detected_versioned_id": pdf_version_id(doc[0]),
                  "version_match": True, "page_count": doc.page_count, "characters": len(text),
                  "abstract_coverage": source_coverage(paper.get("abstract", ""), " ".join(pages[:2])),
                  "replacement_character_ratio": text.count("�") / max(1, len(text)),
                  "extracted_pages": len(pages), "pdf_sha256": hashlib.sha256(pdf.read_bytes()).hexdigest()}
    result = {"paper": paper, "status": "available", "method": method, "checks": checks,
              "pdf_path": str(pdf.resolve()), "markdown_path": str((directory / "screening.txt").resolve()),
              "pdf_sha256": checks["pdf_sha256"]}
    result["industry_signals"] = collect_industry_signals(paper, directory, result)
    result["source_hashes"] = source_hashes(result)
    result["sources"] = {name: {"path": f"papers/{paper['versioned_id']}/{name}",
                               "sha256": hashlib.sha256((directory / name).read_bytes()).hexdigest()}
                         for name in ("first-page.txt", "screening.txt")}
    atomic_write_json(directory / "screening.json", result)
    return result


def pdf_to_markdown(paper: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    import pymupdf
    source = pdf_source(paper, output_dir)
    pdf_path = Path(source["pdf_path"])
    with pymupdf.open(pdf_path) as doc:
        preview = output_dir / "page-1.png"
        doc[0].get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False).save(preview)
    checks = source["checks"]
    ok = checks["extracted_pages"] == checks["page_count"] and checks["abstract_coverage"] >= 0.45 and checks["replacement_character_ratio"] < 0.002 and checks["characters"] >= 1000
    return {**source, "status": "awaiting_visual_review" if ok else "needs_manual_review",
            "preview_paths": [str(preview.resolve())], "rendered_pdf_sha256": checks["pdf_sha256"],
            "source_url": paper["pdf_url"], "checks": checks}


def collect_industry_signals(paper: dict[str, Any], output_dir: Path, result: dict[str, Any]) -> dict[str, Any]:
    """Collect evidence for later agent review; do not make the industry decision here."""
    final_url = paper["pdf_url"]
    first_page_path = output_dir / "first-page.txt"
    first_page = first_page_path.read_text(encoding="utf-8")
    emails = sorted(set(re.findall(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", first_page, re.I)))
    domains = sorted({email.rsplit("@", 1)[1].lower() for email in emails})
    ignored_local_parts = {"permissions", "copyright", "rights", "support"}
    author_emails = [
        email for email in emails
        if email.split("@", 1)[0].lower() not in ignored_local_parts
    ]

    markdown_path = Path(result.get("markdown_path", ""))
    body = markdown_path.read_text(encoding="utf-8") if markdown_path.is_file() else ""
    body = re.split(r"(?im)^#{1,3}\s+(?:references|bibliography)\b", body, maxsplit=1)[0]
    pattern = re.compile(
        r"(?i)online\s+(?:a\s*/?\s*b\s+tests?|experiments?)|"
        r"a\s*/?\s*b\s+tests?|production\s+(?:traffic|system|deployment)|"
        r"live\s+traffic|deployed\s+(?:in|to)\s+production"
    )
    snippets = []
    for match in pattern.finditer(body):
        snippet = re.sub(r"\s+", " ", body[max(0, match.start() - 220):match.end() + 420]).strip()
        if snippet not in snippets:
            snippets.append(snippet)
        if len(snippets) >= 8:
            break
    return {
        "status": "ready",
        "pdf_url": final_url or paper["pdf_url"],
        "first_page_path": str(first_page_path.resolve()),
        "emails": emails,
        "email_domains": domains,
        "likely_author_emails": author_emails,
        "likely_author_email_domains": sorted(
            {email.rsplit("@", 1)[1].lower() for email in author_emails}
        ),
        "online_ab_candidate_snippets": snippets,
    }


def resolve_selected(prepared: dict[str, Any], requested: Iterable[str]) -> list[dict[str, Any]]:
    by_version = {paper["versioned_id"].lower(): paper for paper in prepared.get("candidates", [])}
    by_base: dict[str, list[dict[str, Any]]] = {}
    for paper in prepared.get("candidates", []):
        by_base.setdefault(base_arxiv_id(paper["versioned_id"]).lower(), []).append(paper)
    selected = []
    for value in requested:
        paper_id = extract_arxiv_id(value).lower()
        if paper_id in by_version:
            selected.append(by_version[paper_id])
        elif paper_id in by_base and len(by_base[paper_id]) == 1:
            selected.append(by_base[paper_id][0])
        else:
            raise ValueError(f"paper is not an unambiguous candidate: {value}")
    unique = {paper["versioned_id"]: paper for paper in selected}
    return list(unique.values())


def read_selected(
    prepared: dict[str, Any], selected_path: Path, *, require_evidence: bool = False,
) -> list[dict[str, Any]]:
    payload = load_json(selected_path, {})
    values = payload.get("paper_ids")
    if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
        raise ValueError("selected.json must contain a paper_ids list")
    selected = resolve_selected(prepared, values)
    if require_evidence:
        evidence = payload.get("evidence", {})
        if not isinstance(evidence, dict):
            raise ValueError("selected.json evidence must be an object")
        for paper in selected:
            versioned_id = paper["versioned_id"]
            item = evidence.get(versioned_id)
            if not isinstance(item, dict):
                raise ValueError(f"{versioned_id}: selected evidence is missing")
            if item.get("large_tech_company") != "yes":
                raise ValueError(f"{versioned_id}: large tech company evidence is not verified")
            if item.get("online_ab") != "yes":
                raise ValueError(f"{versioned_id}: production online A/B evidence is not verified")
            if not str(item.get("company", "")).strip():
                raise ValueError(f"{versioned_id}: selection evidence field is missing: company")
            for field in ("company_evidence", "online_ab_evidence"):
                if len(str(item.get(field, "")).strip()) < 6:
                    raise ValueError(f"{versioned_id}: selection evidence field is missing: {field}")
            for field in ("company_source", "online_ab_source"):
                validate_evidence_source(selected_path.parent, versioned_id, item.get(field, {}))
    return selected


def materialize(
    prepared_path: Path,
    skill_root: Path,
    selected_path: Path,
) -> Path:
    prepared = load_json(prepared_path, {})
    selected = read_selected(prepared, selected_path)
    index_path = prepared_path.parent / "materialized.json"
    # This index describes the current shortlist, not every paper ever
    # materialized in the run directory. Keeping stale entries here can leak a
    # previous shortlist into downstream selection and review.
    indexed: dict[str, dict[str, Any]] = {}
    for paper in selected:
        output_dir = prepared_path.parent / "papers" / paper["versioned_id"]
        output_dir.mkdir(parents=True, exist_ok=True)
        manifest = output_dir / "manifest.json"
        result = reusable_materialization(manifest, paper)
        if result is None:
            try:
                result = html_to_markdown(paper, output_dir)
            except Exception as exc:
                result = {"status": "unavailable", "source_url": paper["html_url"], "error": str(exc)}
            html_attempt = result
            try:
                if result["status"] != "verified":
                    result = pdf_to_markdown(paper, output_dir)
                    result["html_attempt"] = html_attempt
                else:
                    source = pdf_source(paper, output_dir)
                    result["pdf_path"] = source["pdf_path"]
                    result["industry_signals"] = source["industry_signals"]
                result["source_hashes"] = source_hashes(result)
            except Exception as exc:
                result = {"method": "unavailable", "status": "needs_manual_review", "error": str(exc),
                          "html_attempt": html_attempt}
            result["paper"] = paper
        atomic_write_json(manifest, result)
        indexed[paper["versioned_id"]] = {
            "versioned_id": paper["versioned_id"],
            "manifest_path": str(manifest.resolve()),
            "status": result["status"],
            "method": result["method"],
        }
    atomic_write_json(
        index_path,
        {"generated_at": datetime.now(UTC).isoformat(), "papers": list(indexed.values())},
    )
    orders = []
    for item in indexed.values():
        manifest = load_json(Path(item["manifest_path"]), {})
        if manifest.get("status") in {"verified", "awaiting_visual_review", "visual_review_passed"}:
            versioned_id = item["versioned_id"]
            orders.append(
                {
                    "versioned_id": versioned_id,
                    "title": manifest.get("paper", {}).get("title", ""),
                    "manifest_path": item["manifest_path"],
                    "markdown_path": manifest.get("markdown_path", ""),
                    "preview_paths": manifest.get("preview_paths", []),
                    "status": manifest.get("status"),
                    "ready": manifest.get("status") == "visual_review_passed",
                    "review_guide": str((skill_root / "references" / "paper-review-guide.md").resolve()),
                    "metadata_path": str((prepared_path.parent / "reviews" / f"{versioned_id}.json").resolve()),
                    "output_path": str((prepared_path.parent / "reviews" / f"{versioned_id}.md").resolve()),
                }
            )
    orders_path = prepared_path.parent / "work-orders.json"
    atomic_write_json(orders_path, {"papers": orders})
    return index_path


def reusable_materialization(manifest_path: Path, paper: dict[str, Any]) -> dict[str, Any] | None:
    """Reuse complete artifacts for the exact paper version during a rerun."""
    manifest = load_json(manifest_path, {})
    if manifest.get("paper", {}).get("versioned_id") != paper.get("versioned_id"):
        return None
    if manifest.get("status") not in {
        "verified", "awaiting_visual_review", "visual_review_passed",
    }:
        return None
    if not sources_unchanged(manifest):
        return None
    manifest["paper"] = paper
    manifest["reused_at"] = datetime.now(UTC).isoformat()
    return manifest


def render_pages(manifest_path: Path, page_spec: str) -> list[Path]:
    import pymupdf

    manifest = load_json(manifest_path, {})
    pdf_path = Path(manifest.get("pdf_path", ""))
    if not pdf_path.is_file():
        raise ValueError("manifest has no readable PDF")
    document = pymupdf.open(pdf_path)
    pages = sorted({int(value) for value in re.findall(r"\d+", page_spec)})
    if not pages or any(page < 1 or page > document.page_count for page in pages):
        document.close()
        raise ValueError("invalid page selection")
    outputs = []
    for page in pages:
        path = manifest_path.parent / f"page-{page}.png"
        document[page - 1].get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False).save(path)
        outputs.append(path.resolve())
    document.close()
    pdf_hash = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    if manifest.get("rendered_pdf_sha256") != pdf_hash:
        manifest["preview_paths"] = []
    manifest["rendered_pdf_sha256"] = pdf_hash
    manifest["preview_paths"] = sorted(
        {str(Path(value).resolve()) for value in manifest.get("preview_paths", [])} | {str(path) for path in outputs}
    )
    atomic_write_json(manifest_path, manifest)
    return outputs


def extract_figure(
    manifest_path: Path,
    page_number: int,
    clip_spec: str,
    output_path: Path,
    caption: str,
) -> Path:
    """Render a visually selected PDF region and record its source in the manifest."""
    import pymupdf

    manifest = load_json(manifest_path, {})
    pdf_path = Path(manifest.get("pdf_path", ""))
    if not pdf_path.is_file():
        raise ValueError("manifest has no readable PDF")
    if len(caption.strip()) < 4:
        raise ValueError("figure caption is too short")
    try:
        coordinates = [float(value.strip()) for value in clip_spec.split(",")]
    except ValueError as exc:
        raise ValueError("clip must contain four comma-separated PDF coordinates") from exc
    if len(coordinates) != 4:
        raise ValueError("clip must contain four comma-separated PDF coordinates")

    document = pymupdf.open(pdf_path)
    try:
        if page_number < 1 or page_number > document.page_count:
            raise ValueError("invalid figure page")
        page = document[page_number - 1]
        clip = pymupdf.Rect(*coordinates)
        if clip.is_empty or clip.is_infinite or not page.rect.contains(clip):
            raise ValueError("figure clip is outside the PDF page")
        output_path = output_path.resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        page.get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=clip, alpha=False).save(output_path)
    finally:
        document.close()

    figure = {
        "path": str(output_path),
        "page": page_number,
        "clip": coordinates,
        "caption": caption.strip(),
        "source": f"PDF Figure on page {page_number}",
    }
    existing = [
        item for item in manifest.get("selected_figures", [])
        if Path(item.get("path", "")).resolve() != output_path
    ]
    manifest["selected_figures"] = existing + [figure]
    atomic_write_json(manifest_path, manifest)
    return output_path


def approve_visual_review(manifest_path: Path, page_spec: str, note: str) -> Path:
    manifest = load_json(manifest_path, {})
    if manifest.get("status") not in SUCCESS_STATUSES | {"awaiting_visual_review"}:
        raise ValueError(f"manifest cannot be approved from status {manifest.get('status')}")
    if not sources_unchanged(manifest):
        raise ValueError("Source bytes changed; materialize and render again before visual review")
    pages = sorted({int(value) for value in re.findall(r"\d+", page_spec)})
    # Verified HTML still needs PDF/figure visual checks. Its HTML checks have
    # no page_count, so validate pages against the actual local PDF for both paths.
    import pymupdf
    pdf_path = Path(manifest.get("pdf_path", ""))
    if not pdf_path.is_file():
        raise ValueError("visual review requires the current local PDF")
    with pymupdf.open(pdf_path) as document:
        page_count = document.page_count
    required = {1} | {int(x["page"]) for x in manifest.get("selected_figures", [])}
    if not required.issubset(pages) or any(p < 1 or p > page_count for p in pages):
        raise ValueError("Review page 1 and all selected figure pages; use actual evidence pages")
    rendered = set(manifest.get("preview_paths", []))
    missing = [page for page in pages if not (manifest_path.parent / f"page-{page}.png").is_file()
               or str((manifest_path.parent / f"page-{page}.png").resolve()) not in rendered]
    if missing:
        raise ValueError(f"rendered pages are missing: {missing}")
    if manifest.get("rendered_pdf_sha256") != manifest["source_hashes"]["pdf_path"]:
        raise ValueError("Rendered pages are stale; render the current PDF before visual review")
    if len(note.strip()) < 12:
        raise ValueError("visual review note is too short")
    manifest["status"] = "visual_review_passed"
    manifest["visual_review"] = {
        "checked_at": datetime.now(UTC).isoformat(),
        "checked_pages": pages,
        "pdf_page_count": page_count,
        "pdf_sha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
        "note": note.strip(),
        "source_hashes": manifest["source_hashes"],
    }
    atomic_write_json(manifest_path, manifest)
    orders_path = manifest_path.parents[2] / "work-orders.json"
    if orders_path.is_file():
        orders = load_json(orders_path, {"papers": []})
        versioned_id = manifest.get("paper", {}).get("versioned_id")
        for order in orders.get("papers", []):
            if order.get("versioned_id") == versioned_id:
                order["status"] = "visual_review_passed"
                order["ready"] = True
        atomic_write_json(orders_path, orders)
    return manifest_path


def validate_paper_metadata(metadata: Any) -> list[str]:
    if not isinstance(metadata, dict):
        return ["paper metadata must be a JSON object"]
    errors = []
    expected = {"affiliations", "direction", "keywords", "abstract_translation", "reading_guide"}
    missing = expected - set(metadata)
    extra = set(metadata) - expected
    if missing:
        errors.append(f"paper metadata is missing fields: {', '.join(sorted(missing))}")
    if extra:
        errors.append(f"paper metadata has unsupported fields: {', '.join(sorted(extra))}")

    affiliations = metadata.get("affiliations")
    if not isinstance(affiliations, list) or not affiliations or not all(
        isinstance(value, str) and value.strip() for value in affiliations
    ):
        errors.append("affiliations must be a non-empty list of names")
    direction = metadata.get("direction")
    if not isinstance(direction, str) or not direction.strip():
        errors.append("direction must be a non-empty string")
    elif direction.strip() in {"搜索", "广告", "推荐"}:
        errors.append("direction is too broad")
    keywords = metadata.get("keywords")
    if not isinstance(keywords, list) or not 3 <= len(keywords) <= 6 or not all(
        isinstance(value, str) and value.strip() for value in keywords
    ):
        errors.append("keywords must contain 3 to 6 non-empty phrases")
    elif len({value.strip() for value in keywords}) != len(keywords):
        errors.append("keywords must be unique")
    translation = metadata.get("abstract_translation")
    if not isinstance(translation, str) or not translation.strip():
        errors.append("abstract_translation must be a non-empty string")
    elif not re.search(r"[\u4e00-\u9fff]", translation):
        errors.append("abstract_translation must contain Chinese text")
    guide = metadata.get("reading_guide", {})
    if not isinstance(guide, dict):
        errors.append("reading_guide must be an object")
    else:
        for field in ("problem", "increment", "production_change"):
            if not isinstance(guide.get(field), str) or not guide[field].strip():
                errors.append(f"reading_guide.{field} is required")
        if guide.get("priority") not in (1, 2, 3):
            errors.append("reading_guide.priority must be 1, 2 or 3")
    return errors


def validate_review_structure(review: str) -> list[str]:
    errors = []
    if not review.strip():
        errors.append("review is empty")
    if re.search(r"(?m)^#[ \t]+", review):
        errors.append("title comes from metadata; do not repeat a level-1 heading")
    if "## 📄 论文信息" in review:
        errors.append("information card comes from metadata; do not handwrite it")
    return errors


def _without_code(markdown: str) -> str:
    markdown = re.sub(r"```.*?```", "", markdown, flags=re.S)
    return re.sub(r"`[^`\n]*`", "", markdown)


def lint_markdown_math(markdown: str) -> list[str]:
    text = _without_code(markdown)
    errors = []
    for match in re.finditer(r"\\operatorname\b", text):
        line_number = text.count("\n", 0, match.start()) + 1
        errors.append(
            f"line {line_number}: \\operatorname is outside the digest compatibility profile; use \\mathrm for fixed names"
        )
    if re.search(r"\\[()[\]]", text):
        errors.append("use $ or $$ instead of escaped LaTeX delimiters")
    in_block = False
    lines = text.splitlines()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if "$$" in stripped and stripped != "$$":
            errors.append(f"line {index + 1}: block math delimiter must be on its own line")
            continue
        if stripped == "$$":
            before = lines[index - 1].strip() if index else ""
            after = lines[index + 1].strip() if index + 1 < len(lines) else ""
            if not in_block and before:
                errors.append(f"line {index + 1}: block math needs a blank line before it")
            if in_block and after:
                errors.append(f"line {index + 1}: block math needs a blank line after it")
            in_block = not in_block
            continue
        if in_block:
            continue
        if stripped.startswith("|") and "$" in stripped:
            errors.append(f"line {index + 1}: math is not allowed in Markdown tables")
        if len(re.findall(r"(?<!\\)\$", line)) % 2:
            errors.append(f"line {index + 1}: inline math delimiters are unbalanced")
    if in_block:
        errors.append("block math delimiters are unbalanced")
    if not errors:
        expressions = []
        without_blocks = text
        for match in re.finditer(r"(?ms)^\s*\$\$\s*$\n(.*?)^\s*\$\$\s*$", text):
            expressions.append({"tex": match.group(1), "display": True})
            without_blocks = without_blocks.replace(match.group(0), "")
        for match in re.finditer(r"(?<!\\)\$([^$\n]+?)(?<!\\)\$", without_blocks):
            expressions.append({"tex": match.group(1), "display": False})
        if expressions:
            errors.extend(validate_math_syntax(expressions))
    return errors


def validate_math_syntax(expressions: list[dict[str, Any]]) -> list[str]:
    node = os.environ.get("CODEX_PRIMARY_RUNTIME_NODE") or shutil.which("node")
    if not node:
        return ["Node/KaTeX unavailable: cannot certify formula syntax"]
    try:
        result = subprocess.run([node, str(Path(__file__).with_name("validate_math.cjs"))],
                                input=json.dumps(expressions), text=True, capture_output=True, timeout=20)
        if result.returncode not in (0, 1):
            return [result.stderr.strip() or "math parser unavailable"]
        return json.loads(result.stdout)["errors"]
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return [f"math parser failed: {exc}"]


def validate_figures(review: str, manifest: dict[str, Any], digest_dir: Path) -> list[str]:
    errors = []
    figures = re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", review)
    selected = manifest.get("selected_figures", [])
    if not isinstance(selected, list) or any(not isinstance(x, dict) or not x.get("path") for x in selected):
        return ["manifest selected_figures must contain asset paths"]
    if len(figures) > 2:
        errors.append("review supports at most 2 useful figures")
    if not figures and not str(manifest.get("figure_omission_reason", "")).strip():
        errors.append("no figure: record figure_omission_reason in manifest")
    registered = {Path(x["path"]).resolve() for x in selected}
    referenced = []
    for alt, target in figures:
        if not alt.strip():
            errors.append("review figure is missing descriptive alt text")
        path = Path(target)
        if re.match(r"(?:https?|data):", target, re.I) or path.is_absolute() or ".." in path.parts:
            errors.append(f"figure must be a repository-relative asset: {target}")
            continue
        resolved = (digest_dir / path).resolve()
        referenced.append(resolved)
        if resolved not in registered:
            errors.append(f"figure not registered in manifest: {target}")
    if len(figures) != len(selected) or set(referenced) != registered or len(set(referenced)) != len(referenced):
        errors.append("manifest and review figures differ")
    from PIL import Image
    for path in registered:
        try:
            with Image.open(path) as img:
                img.verify()
            with Image.open(path) as img:
                img.load()
        except Exception as exc:
            errors.append(f"selected figure cannot be decoded: {path.name}: {exc}")
    return errors


def validate_evidence_source(run_dir: Path, versioned_id: str, source: dict) -> Path:
    path = (run_dir / source.get("path", "")).resolve()
    paper_dir = (run_dir / "papers" / versioned_id).resolve()
    if not path.is_relative_to(paper_dir) or not path.is_file() or not source.get("locator"):
        raise ValueError(f"{versioned_id}: evidence requires a paper-specific source and locator")
    if source.get("sha256") != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError(f"{versioned_id}: evidence source hash missing or mismatched")
    return path


def screening_audit(prepared_path: Path, selected_path: Path) -> list[dict]:
    prepared = load_json(prepared_path, {})
    decisions = read_screening(prepared, selected_path)
    candidates = {p["versioned_id"]: p for p in prepared["candidates"]}
    excluded = [key for key, decision in decisions.items()
                if decision["status"] == "excluded" and decision["stage"] == "abstract"]
    sample = sorted(excluded, key=lambda key: hashlib.sha256(key.encode()).hexdigest())[:3]
    return [{"paper": candidates[key], "decision": decisions[key]} for key in sample]


def read_screening(prepared: dict[str, Any], selected_path: Path) -> dict[str, Any]:
    payload = load_json(selected_path, {})
    decisions = payload.get("decisions", {})
    ids = {p["versioned_id"] for p in prepared.get("candidates", [])}
    if not isinstance(decisions, dict) or set(decisions) != ids:
        raise ValueError("decisions must cover every candidate exactly once; missing decisions cannot count as screened")
    accepted = set(payload.get("paper_ids", []))
    for key, item in decisions.items():
        if not isinstance(item, dict) or item.get("status") not in {"selected", "excluded", "pending"}:
            raise ValueError(f"{key}: invalid screening status")
        if item.get("stage") not in {"abstract", "fulltext"} or not str(item.get("reason", "")).strip():
            raise ValueError(f"{key}: screening stage and reason are required")
        if item["status"] == "selected" and item["stage"] != "fulltext":
            raise ValueError(f"{key}: selected paper must be reviewed in full text")
        if (item["status"] == "selected") != (key in accepted):
            raise ValueError(f"{key}: decisions and paper_ids disagree")
        if item["status"] == "excluded":
            if item["stage"] == "abstract":
                if item.get("gate") != "off_topic":
                    raise ValueError(f"{key}: abstract exclusion is only allowed for off_topic")
            else:
                gate = item.get("gate")
                source = item.get("source", {})
                readable = item.get("read_status")
                if gate not in {"company", "online_ab"} or readable not in {"available", "partial"}:
                    raise ValueError(f"{key}: fulltext exclusion requires a readable gate source; otherwise pending")
                if readable == "partial" and gate != "company":
                    raise ValueError(f"{key}: incomplete experiment text cannot establish no online A/B")
                validate_evidence_source(selected_path.parent, key, source)
    return decisions


def render_paper_card(paper: dict[str, Any], metadata: dict[str, Any]) -> str:
    authors = "、".join(paper.get("authors", []))
    affiliations = "、".join(metadata["affiliations"])
    keywords = "、".join(metadata["keywords"])
    return "\n".join([
        f"# {paper['title']}",
        "",
        "## 📄 论文信息",
        "",
        f"> - 🔗 **论文链接**：[{paper['title']}]({paper['abs_url']})",
        f"> - 👥 **作者**：{authors}",
        f"> - 🏢 **组织**：{affiliations}",
        f"> - 🧭 **方向**：{metadata['direction']}",
        f"> - 🔑 **关键词**：{keywords}",
        f"> - 📝 **摘要**：{metadata['abstract_translation'].strip()}",
    ])


def render_review(paper: dict[str, Any], metadata: dict[str, Any], review: str) -> str:
    return f"{render_paper_card(paper, metadata)}\n\n{review.strip()}"


def escape_markdown_table_cell(value: Any) -> str:
    return "<br>".join(str(value).splitlines()).replace("|", r"\|")


def render_overview_row(paper: dict[str, Any], metadata: dict[str, Any]) -> str:
    title = escape_markdown_table_cell(paper["title"])
    guide = metadata["reading_guide"]
    cells = [str(guide["priority"])] + [escape_markdown_table_cell(guide[field])
             for field in ("problem", "increment", "production_change")]
    return f"| [{title}]({paper['abs_url']}) | " + " | ".join(cells) + " |"


def validated_inputs(prepared_path: Path, selected_path: Path, digest_dir: Path):
    prepared = load_json(prepared_path, {})
    selected = read_selected(prepared, selected_path, require_evidence=True)
    decisions = read_screening(prepared, selected_path)
    rows, reviews = [], []
    for paper in selected:
        key = paper["versioned_id"]
        manifest = load_json(prepared_path.parent / "papers" / key / "manifest.json", {})
        if manifest.get("status") != "visual_review_passed":
            raise ValueError(f"{key} requires visual review")
        if not manifest.get("restored_from_verified_run") and (
            not sources_unchanged(manifest) or
            manifest.get("visual_review", {}).get("source_hashes") != manifest.get("source_hashes")
        ):
            raise ValueError(f"{key}: source bytes changed since visual review; materialize and review again")
        review_path = prepared_path.parent / "reviews" / f"{key}.md"
        metadata = load_json(prepared_path.parent / "reviews" / f"{key}.json", None)
        review = review_path.read_text(encoding="utf-8") if review_path.is_file() else ""
        errors = (validate_paper_metadata(metadata) + validate_review_structure(review)
                  + lint_markdown_math(review) + validate_figures(review, manifest, digest_dir))
        if errors:
            raise ValueError(f"{key}: {'; '.join(errors)}")
        card = render_paper_card(paper, metadata)
        if errors := lint_markdown_math(card):
            raise ValueError(f"{key} information card: {'; '.join(errors)}")
        rows.append(render_overview_row(paper, metadata))
        reviews.append(render_review(paper, metadata, review))
    return prepared, selected, decisions, rows, reviews


def assemble(prepared_path: Path, output: Path | None, selected_path: Path) -> Path:
    if output is None:
        output = Paths(prepared_path.parents[3], prepared_path.parent.name).digest
    prepared, _, decisions, rows, reviews = validated_inputs(prepared_path, selected_path, output.parent)
    atomic_write_text(output, format_digest(prepared, prepared_path.parent.name, rows, reviews, decisions))
    lines = [f"# {prepared_path.parent.name} 来源覆盖与筛选记录", "",
             f"- 来源覆盖：{prepared.get('coverage', {}).get('status', 'unknown')}",
             f"- 历史未补齐缺口：{len(prepared.get('open_coverage_gaps', []))}",
             f"- Skill：{prepared.get('skill', {}).get('version', 'unknown')}", ""]
    evidence = load_json(selected_path, {}).get("evidence", {})
    for paper in prepared.get("candidates", []):
        key = paper["versioned_id"]; item = decisions[key]
        lines += [f"- `{key}`｜{item['status']}｜{item['reason']}"]
        if item.get("source"):
            lines += [f"  - 证据位置：{item['source']['locator']}"]
        if key in evidence:
            lines += [f"  - 机构：{evidence[key].get('company_evidence', '')}",
                      f"  - 线上实验：{evidence[key].get('online_ab_evidence', '')}"]
    atomic_write_text(output.parent / "SCREENING.md", "\n".join(lines) + "\n")
    return output


def format_digest(prepared: dict[str, Any], date: str, overview_rows: list[str],
                  rendered_reviews: list[str], decisions: dict[str, Any] | None = None) -> str:
    lines = [f"# 搜广推论文速递｜{date[:4]}-{date[4:6]}-{date[6:8]}", "", "## 今日概览", "",
             f"- 抓取窗口：{prepared.get('window', {}).get('start', '')} 至 {prepared.get('window', {}).get('end', '')}",
             f"- cs.IR 候选：{len(prepared.get('candidates', []))}",
             f"- 大厂线上 A/B 论文：{len(rendered_reviews)}"]
    if decisions is not None:
        lines.append(f"- 待核实：{sum(x['status'] == 'pending' for x in decisions.values())}（保留重试）")
    if prepared.get("coverage", {}).get("announcement_date"):
        lines.append(f"- RSS 公告日期（UTC）：{prepared['coverage']['announcement_date']}")
    if prepared.get("coverage", {}).get("status") != "covered":
        lines += ["", "> 覆盖说明：本次未认证公告完整性；入选结论仅针对已取得的候选，缺口保留补查。"]
    if prepared.get("open_coverage_gaps"):
        lines += ["", f"> 历史尚有 {len(prepared['open_coverage_gaps'])} 个公告覆盖缺口。"]
    if prepared.get("replay"):
        lines += ["", "> 历史快照回放预览，不发布、不推进正式状态；不证明快照外的召回完整性。"]
    if overview_rows:
        lines += ["", "### 入选论文概览", "", "优先级：1 优先读，2 按需读，3 留作参考。", "",
                  "| 论文 | 优先级 | 解决的问题 | 方法增量 | 生产变更与证据 |",
                  "| --- | --- | --- | --- | --- |", *overview_rows]
    lines += ["", "## 详细解读", "",
              "\n\n---\n\n".join(rendered_reviews) if rendered_reviews else "本次没有选择详细解读论文。", ""]
    return "\n".join(lines)


def publication_manifest(workspace: Path, prepared_path: Path, selected_path: Path, digest_path: Path) -> Path:
    prepared, selected, decisions, rows, reviews = validated_inputs(prepared_path, selected_path, digest_path.parent)
    if prepared.get("replay"):
        raise ValueError("A replay is preview-only")
    if digest_path.read_text(encoding="utf-8") != format_digest(prepared, prepared_path.parent.name, rows, reviews, decisions):
        raise ValueError("Digest changed or is stale; assemble again before publication")
    paths = [digest_path, prepared_path, selected_path, prepared_path.parent / "state-before.json"]
    for optional in (workspace / "README.md", digest_path.parent / "SCREENING.md"):
        if optional.is_file():
            paths.append(optional)
    for folder in ("sources", "reviews"):
        paths += [p for p in (prepared_path.parent / folder).glob("*") if p.is_file()]
    paths += [workspace / path for path in prepared.get("source_paths", [])]
    for evidence in load_json(selected_path, {}).get("evidence", {}).values():
        paths += [prepared_path.parent / evidence[field]["path"]
                  for field in ("company_source", "online_ab_source")]
    for paper in selected:
        paper_dir = prepared_path.parent / "papers" / paper["versioned_id"]
        manifest = load_json(paper_dir / "manifest.json", {})
        paths += [Path(x["path"]) for x in manifest.get("selected_figures", [])]
        evidence = {key: manifest[key] for key in ("status", "checks", "visual_review", "source_url", "figure_omission_reason")
                    if key in manifest}
        evidence["versioned_id"] = paper["versioned_id"]
        evidence["selected_figures"] = [{**x, "path": repository_path(Path(x["path"]), workspace)}
                                        for x in manifest.get("selected_figures", [])]
        atomic_write_json(paper_dir / "review-evidence.json", evidence)
        paths.append(paper_dir / "review-evidence.json")
    # Preserve source text for auditable exclusions without uploading every PDF.
    for decision in load_json(selected_path, {}).get("decisions", {}).values():
        if decision.get("source"):
            paths.append(prepared_path.parent / decision["source"]["path"])
    value = make_publication_manifest(workspace, digest_path, paths, prepared_path.parent.name, prepared.get("skill", {}))
    path = prepared_path.parent / "publication-manifest.json"
    atomic_write_json(path, value)
    return path


def restore_review_evidence(workspace: Path, prepared_path: Path, selected_path: Path) -> Path:
    prepared = load_json(prepared_path, {})
    publication = load_json(prepared_path.parent / "publication-manifest.json", {})
    files = {x["path"]: x for x in publication.get("files", [])}
    for paper in read_selected(prepared, selected_path, require_evidence=True):
        directory = prepared_path.parent / "papers" / paper["versioned_id"]
        path = directory / "review-evidence.json"
        expected = files.get(repository_path(path, workspace), {})
        data = path.read_bytes()
        if expected.get("sha") != blob_sha(data) or expected.get("size") != len(data):
            raise ValueError("Review evidence differs from the published manifest")
        evidence = json.loads(data)
        if evidence.get("versioned_id") != paper["versioned_id"] or evidence.get("status") != "visual_review_passed":
            raise ValueError("Invalid prior review evidence")
        for figure in evidence.get("selected_figures", []):
            target = workspace / figure["path"]
            if repository_path(target, workspace) != figure["path"]:
                raise ValueError("Unsafe evidence asset path")
            figure["path"] = str(target.resolve())
        atomic_write_json(directory / "manifest.json", {**evidence, "paper": paper, "restored_from_verified_run": True})
    return prepared_path.parent


def finish(workspace: Path, prepared_path: Path, digest_path: Path, selected_path: Path,
           *, preview: bool = False, receipt_path: Path | None = None) -> Path:
    prepared, selected, decisions, rows, reviews = validated_inputs(prepared_path, selected_path, digest_path.parent)
    expected = format_digest(prepared, prepared_path.parent.name, rows, reviews, decisions)
    if not digest_path.is_file() or digest_path.read_text(encoding="utf-8") != expected:
        raise ValueError("digest differs from current inputs; run assemble again")
    skill = release_identity(Path(__file__).resolve().parent.parent)
    identity = {"version": skill["version"], "fingerprint": skill["fingerprint"]}
    if prepared.get("skill") != identity:
        raise ValueError("Run uses another skill release; replay in isolation instead of mixing versions")
    paths = Paths(workspace, prepared_path.parent.name)
    state = read_state(paths.state)
    completed_at = datetime.now(UTC).isoformat()
    pending = [key for key, item in decisions.items() if item["status"] == "pending"]
    counts = {status: sum(d["status"] == status for d in decisions.values())
              for status in ("selected", "excluded", "pending")}
    if preview:
        report = prepared_path.parent / "preview-run.json"
        atomic_write_json(report, {"status": "validated_preview", "published": False, "state_updated": False,
                                  "selected_versions": [p["versioned_id"] for p in selected], "counts": counts,
                                  "coverage": prepared.get("coverage", {}), "skill": identity,
                                  "digest_sha256": hashlib.sha256(digest_path.read_bytes()).hexdigest(),
                                  "checked_at": completed_at})
        return report
    if prepared.get("replay"):
        raise ValueError("Replay can only finish with --preview")
    if receipt_path is None:
        raise ValueError("finish requires --receipt after remote publication verification")
    manifest_path = prepared_path.parent / "publication-manifest.json"
    manifest = load_json(manifest_path, {})
    receipt = load_json(receipt_path, {})
    require_receipt(workspace, manifest, receipt)
    if manifest.get("digest_path") != repository_path(digest_path, workspace):
        raise ValueError("Receipt is for another digest")
    run_id = prepared_path.parent.name
    existing_run = state["completed_runs"].get(run_id)
    if existing_run:
        if existing_run.get("publication_manifest_sha256") != json_hash(manifest):
            raise ValueError("This run was already committed with different inputs")
        run_path = prepared_path.parent / "run.json"
        atomic_write_json(run_path, existing_run)
        return run_path
    if prepared.get("state_sha256") != json_hash(state):
        raise ValueError("Persistent state changed since prepare; reconcile before committing this run")
    for paper in prepared.get("candidates", []):
        key = paper["versioned_id"]; decision = decisions[key]
        if decision["status"] == "pending":
            state["screened_versions"].pop(key, None)
            previous = state["pending_versions"].get(key, {})
            state["pending_versions"][key] = {"paper": paper, "decision": decision,
                "last_attempt_at": completed_at, "attempts": previous.get("attempts", 0) + 1}
        else:
            state["pending_versions"].pop(key, None)
            state["screened_versions"][key] = {"title": paper["title"], "screened_at": completed_at,
                                               "decision": decision, "run_id": run_id}
            intake = prepared.get("intake", {}).get(key)
            if intake:
                state["screened_versions"][key]["intake_requested_at"] = intake["requested_at"]
    for paper in selected:
        state["digested_versions"][paper["versioned_id"]] = {"title": paper["title"], "completed_at": completed_at,
            "digest": repository_path(digest_path, workspace), "commit": receipt["commit"]}
    window = prepared.get("window", {})
    if not parse_time(window.get("start", "")) or not parse_time(window.get("end", "")):
        raise ValueError("Run has no valid discovery window")
    coverage = prepared.get("coverage", {})
    if coverage.get("status") != "covered":
        gap = {"start": window["start"], "end": window["end"],
               "reason": coverage.get("note", "announcement coverage not certified"), "run_id": run_id}
        gap["id"] = json_hash({k: gap[k] for k in ("start", "end")})[:16]
        if not any(x["id"] == gap["id"] for x in state["coverage_gaps"]):
            state["coverage_gaps"].append(gap)
    end = parse_time(window["end"])
    old = parse_time(state.get("last_discovery_at", ""))
    state["last_discovery_at"] = max(end, old or end).isoformat()
    if coverage.get("status") == "covered" and not state["coverage_gaps"]:
        state["last_covered_at"] = state["last_discovery_at"]
    rss_batch = parse_time(coverage.get("rss_batch", ""))
    if rss_batch and coverage.get("rss_batch_complete"):
        previous = parse_time(state.get("last_rss_batch", ""))
        state["last_rss_batch"] = max(rss_batch, previous or rss_batch).isoformat()
    coverage_status = coverage.get("status", "limited")
    run = {"status": "success" if not pending and coverage_status == "covered" else "partial",
           "publication_status": "verified", "screening_status": "pending" if pending else "complete",
           "coverage_status": coverage_status, "coverage": coverage,
           "historical_coverage_status": "limited" if state["coverage_gaps"] else "covered",
           "open_coverage_gaps": state["coverage_gaps"],
           "finished_at": completed_at, "category": CATEGORY, "skill": identity, "counts": counts,
           "selected_versions": [p["versioned_id"] for p in selected], "digest_path": manifest["digest_path"],
           "publication_commit": receipt["commit"], "publication_manifest_sha256": json_hash(manifest)}
    state["completed_runs"][run_id] = run
    state["updated_at"] = completed_at
    run_path = prepared_path.parent / "run.json"
    atomic_write_json(run_path, run)
    atomic_write_json(paths.state, state)
    return run_path


def replay_snapshot(workspace: Path, snapshot: Path, run_date: str) -> Path:
    datetime.strptime(run_date, "%Y%m%d")
    prepared = load_json(snapshot, None)
    if not isinstance(prepared, dict) or not isinstance(prepared.get("candidates"), list):
        raise ValueError("Replay needs an actual saved prepared.json, not a hand-built historical date")
    for paper in prepared["candidates"]:
        if not re.fullmatch(r"(?:[a-z-]+/\d{7}|\d{4}\.\d{4,5})v\d+", paper.get("versioned_id", "")) or not paper.get("abstract"):
            raise ValueError("Snapshot must preserve exact version IDs and original abstracts")
    paths = Paths(workspace, run_date)
    if paths.prepared.exists():
        raise ValueError("Replay run already exists; choose an isolated workspace")
    state = read_state(paths.state)
    skill = release_identity(Path(__file__).resolve().parent.parent)
    prepared.update(replay=True, schema_version=SCHEMA, state_sha256=json_hash(state),
                    snapshot_sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest(),
                    skill={"version": skill["version"], "fingerprint": skill["fingerprint"]})
    atomic_write_json(paths.run_dir / "state-before.json", state)
    atomic_write_json(paths.prepared, prepared)
    return paths.prepared


def check_environment(stage: str = "all") -> dict[str, Any]:
    import importlib.util

    requirements = {"capture": ["requests"],
                    "review": ["requests", "bs4", "markdownify", "pymupdf", "PIL"],
                    "publish": ["PIL"]}
    modules = sorted({name for key, names in requirements.items()
                      if stage in {key, "all"} for name in names})
    missing = [name for name in modules if importlib.util.find_spec(name) is None]
    math_errors = validate_math_syntax([]) if stage in {"publish", "all"} else []
    return {"ok": not missing and not math_errors, "stage": stage, "missing_modules": missing,
            "math_errors": math_errors, "pdf_text_backend": "poppler" if shutil.which("pdftotext") else "pymupdf_text",
            "python": sys.executable, "node": shutil.which("node"),
            "node_modules": os.environ.get("DIGEST_NODE_MODULES") or os.environ.get("CODEX_PRIMARY_RUNTIME_NODE_MODULES"),
            "category": CATEGORY, "version": VERSION}


def unfinished_runs(workspace: Path, state: dict[str, Any]) -> list[str]:
    runs = workspace / "runtime" / "runs"
    return sorted({path.parent.name for pattern in ("*/prepared.json", "*/publication-manifest.json")
                   for path in runs.glob(pattern) if path.parent.name not in state["completed_runs"]
                   and not load_json(path.parent / "prepared.json", {}).get("replay")})


def init_state(workspace: Path, published_index: Path | None, new_history: bool) -> Path:
    path = Paths(workspace, "").state
    if path.exists():
        raise ValueError("State already exists; never initialize over it")
    if not published_index and not new_history:
        raise ValueError("Explicitly choose --published-index or --new-history")
    state = new_state()
    if published_index:
        index = load_json(published_index, None)
        if not isinstance(index, dict) or not isinstance(index.get("papers"), dict):
            raise ValueError("Published index needs a papers object with exact version IDs")
        for key, item in index["papers"].items():
            if not re.fullmatch(r"(?:[a-z-]+/\d{7}|\d{4}\.\d{4,5})v\d+", key) or not item.get("digest"):
                raise ValueError("Invalid published index entry")
            state["digested_versions"][key] = item
        state["migration"] = {"mode": "published_only", "source_sha256": json_hash(index),
                              "screening_history": "unknown", "coverage_history": "unknown"}
        if index.get("last_discovery_at"):
            if not parse_time(index["last_discovery_at"]):
                raise ValueError("Invalid discovery checkpoint")
            state["last_discovery_at"] = index["last_discovery_at"]
        state["coverage_gaps"] = index.get("coverage_gaps", [])
    else:
        state["migration"] = {"mode": "new_history", "coverage_history": "unknown"}
    atomic_write_json(path, validate_state(state))
    return path


def repair_coverage(workspace: Path, gap_id: str, snapshots: list[Path]) -> Path:
    state_path = Paths(workspace, "").state
    state = read_state(state_path)
    gap = next((g for g in state["coverage_gaps"] if g["id"] == gap_id), None)
    if not gap:
        raise ValueError("Unknown coverage gap")
    batches, papers, evidence = {}, {}, []
    skipped = None
    for source in snapshots:
        raw = source.read_bytes()
        items, build, skip = parse_rss(raw)
        if not items:
            raise ValueError("An empty RSS snapshot does not certify a batch")
        skipped = skip if skipped is None else skipped & skip
        date = build.date()
        ids = {x["versioned_id"] for x in items}
        if date in batches and batches[date] != ids:
            raise ValueError("Conflicting snapshots for one batch date")
        batches[date] = ids
        papers.update({x["versioned_id"]: x for x in items if x["announce_type"] in {"new", "cross"}})
        evidence.append({"batch": build.isoformat(), "sha256": hashlib.sha256(raw).hexdigest()})
    day = parse_time(gap["start"]).date(); end = parse_time(gap["end"]).date()
    while day <= end:
        if day.strftime("%A").lower() not in (skipped or set()) and day not in batches:
            raise ValueError(f"No complete official announcement snapshot for {day}")
        day += timedelta(days=1)
    for key, paper in papers.items():
        if key not in state["screened_versions"] and key not in state["digested_versions"]:
            state["pending_versions"].setdefault(key, {"paper": paper,
                "decision": {"status": "pending", "stage": "abstract", "reason": "Recovered from announcement gap"}})
    directory = workspace / "runtime" / "coverage-repairs" / gap_id
    for i, source in enumerate(snapshots):
        atomic_write_bytes(directory / f"rss-{i:03d}.xml", source.read_bytes())
    atomic_write_json(directory / "evidence.json", {"gap": gap, "snapshots": evidence, "recovered": sorted(papers)})
    state["coverage_gaps"] = [g for g in state["coverage_gaps"] if g["id"] != gap_id]
    state.setdefault("coverage_repairs", {})[gap_id] = {"evidence": repository_path(directory / "evidence.json", workspace),
                                                        "snapshot_hashes": evidence}
    atomic_write_json(state_path, state)
    return state_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare, review and publish a resumable arXiv cs.IR digest")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    check.add_argument("--stage", choices=("capture", "review", "publish", "all"), default="all")
    release = sub.add_parser("release")
    release.add_argument("--write", action="store_true", help="Maintainers only: record hashes after all edits")
    release.add_argument("--expect-version")
    release.add_argument("--expect-fingerprint")
    initial = sub.add_parser("init-state")
    group = initial.add_mutually_exclusive_group(required=True)
    group.add_argument("--published-index", type=Path)
    group.add_argument("--new-history", action="store_true")
    sub.add_parser("status")
    sub.add_parser("capture")
    backfill_parser = sub.add_parser("backfill")
    backfill_parser.add_argument("--start", type=parse_time, required=True)
    backfill_parser.add_argument("--end", type=parse_time, required=True)
    backfill_parser.add_argument("--page-size", type=int, default=100)
    backfill_parser.add_argument("--max-pages", type=int, default=20)
    backfill_parser.add_argument("--primary-only", action="store_true")
    intake = sub.add_parser("enqueue")
    intake.add_argument("--paper", type=Path, required=True)
    intake.add_argument("--reason", required=True)
    prepare_parser = sub.add_parser("prepare")
    prepare_parser.add_argument("--initial-hours", type=int, default=72)
    prepare_parser.add_argument("--overlap-hours", type=int, default=6)
    audit = sub.add_parser("screening-audit")
    audit.add_argument("--prepared", type=Path, required=True)
    audit.add_argument("--selected", type=Path, required=True)
    replay = sub.add_parser("replay")
    replay.add_argument("--snapshot", type=Path, required=True)
    replay.add_argument("--run-date", required=True)
    repair = sub.add_parser("repair-coverage")
    repair.add_argument("--gap-id", required=True)
    repair.add_argument("--snapshots", type=Path, nargs="+", required=True)
    for name in ("screen", "materialize"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--prepared", type=Path, required=True)
        cmd.add_argument("--shortlist", type=Path, required=True)
    restore = sub.add_parser("restore-review-evidence")
    restore.add_argument("--prepared", type=Path, required=True)
    restore.add_argument("--selected", type=Path, required=True)
    render_parser = sub.add_parser("render-pages")
    render_parser.add_argument("--manifest", type=Path, required=True)
    render_parser.add_argument("--pages", required=True)
    figure_parser = sub.add_parser("extract-figure")
    figure_parser.add_argument("--manifest", type=Path, required=True)
    figure_parser.add_argument("--page", type=int, required=True)
    figure_parser.add_argument("--clip", required=True)
    figure_parser.add_argument("--output", type=Path, required=True)
    figure_parser.add_argument("--caption", required=True)
    approve_parser = sub.add_parser("approve-visual-review")
    approve_parser.add_argument("--manifest", type=Path, required=True)
    approve_parser.add_argument("--checked-pages", required=True)
    approve_parser.add_argument("--note", required=True)
    assemble_parser = sub.add_parser("assemble")
    assemble_parser.add_argument("--prepared", type=Path, required=True)
    assemble_parser.add_argument("--selected", type=Path, required=True)
    assemble_parser.add_argument("--output", type=Path)
    for name in ("publication-manifest", "finish"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--prepared", type=Path, required=True)
        cmd.add_argument("--digest", type=Path, required=True)
        cmd.add_argument("--selected", type=Path, required=True)
        if name == "finish":
            cmd.add_argument("--preview", action="store_true")
            cmd.add_argument("--receipt", type=Path)
    verify = sub.add_parser("verify-publication")
    verify.add_argument("--manifest", type=Path, required=True)
    verify.add_argument("--remote-tree", type=Path, required=True)
    verify.add_argument("--commit", required=True)
    verify.add_argument("--output", type=Path, required=True)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    workspace = args.workspace.resolve()
    skill_root = Path(__file__).resolve().parent.parent
    if args.command == "check":
        result = check_environment(args.stage)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 2
    if args.command == "release":
        value = release_identity(skill_root, verify=not args.write)
        if args.write:
            atomic_write_json(skill_root / "release.json", value)
        if args.expect_version and value["version"] != args.expect_version or args.expect_fingerprint and value["fingerprint"] != args.expect_fingerprint:
            raise ValueError("Loaded skill does not match required release")
        print(json.dumps({k: v for k, v in value.items() if k != "files"}))
        return 0
    if args.command == "init-state":
        result = init_state(workspace, args.published_index, args.new_history)
    elif args.command == "status":
        state = read_state(Paths(workspace, "").state)
        print(json.dumps({"schema_version": state["schema_version"],
            "last_discovery_at": state.get("last_discovery_at"), "last_rss_batch": state.get("last_rss_batch"),
            "last_covered_at": state.get("last_covered_at"), "open_gaps": len(state["coverage_gaps"]),
            "pending": len(state["pending_versions"]), "digested": len(state["digested_versions"]),
            "unfinished_runs": unfinished_runs(workspace, state),
            "migration": state.get("migration")}, ensure_ascii=False))
        return 0
    elif args.command == "capture":
        result = capture(workspace)
    elif args.command == "backfill":
        if args.start is None or args.end is None:
            raise ValueError("Backfill requires ISO timestamps for start and end")
        result = backfill(workspace, args.start, args.end, page_size=args.page_size,
                          max_pages=args.max_pages, primary_only=args.primary_only)
    elif args.command == "enqueue":
        result = enqueue(workspace, args.paper.resolve(), args.reason)
    elif args.command == "prepare":
        result = prepare(workspace, initial_hours=args.initial_hours, overlap_hours=args.overlap_hours)
    elif args.command == "screening-audit":
        print(json.dumps(screening_audit(args.prepared.resolve(), args.selected.resolve()), ensure_ascii=False, indent=2))
        return 0
    elif args.command == "replay":
        result = replay_snapshot(workspace, args.snapshot.resolve(), args.run_date)
    elif args.command == "repair-coverage":
        result = repair_coverage(workspace, args.gap_id, args.snapshots)
    elif args.command == "screen":
        result = screen_candidates(args.prepared.resolve(), args.shortlist.resolve())
    elif args.command == "materialize":
        result = materialize(args.prepared.resolve(), skill_root, args.shortlist.resolve())
    elif args.command == "restore-review-evidence":
        result = restore_review_evidence(workspace, args.prepared.resolve(), args.selected.resolve())
    elif args.command == "render-pages":
        print("\n".join(str(path) for path in render_pages(args.manifest.resolve(), args.pages)))
        return 0
    elif args.command == "extract-figure":
        result = extract_figure(args.manifest.resolve(), args.page, args.clip, args.output, args.caption)
    elif args.command == "approve-visual-review":
        result = approve_visual_review(args.manifest.resolve(), args.checked_pages, args.note)
    elif args.command == "assemble":
        result = assemble(args.prepared.resolve(), args.output.resolve() if args.output else None, args.selected.resolve())
    elif args.command == "publication-manifest":
        result = publication_manifest(workspace, args.prepared.resolve(), args.selected.resolve(), args.digest.resolve())
    elif args.command == "verify-publication":
        value = verify_publication(workspace, load_json(args.manifest, {}), load_json(args.remote_tree, {}), args.commit)
        atomic_write_json(args.output, value)
        result = args.output
    else:
        result = finish(workspace, args.prepared.resolve(), args.digest.resolve(), args.selected.resolve(),
                        preview=args.preview, receipt_path=args.receipt.resolve() if args.receipt else None)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
