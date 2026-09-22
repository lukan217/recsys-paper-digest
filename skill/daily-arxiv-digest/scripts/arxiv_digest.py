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
import tempfile
import time
from typing import Any, Iterable
import xml.etree.ElementTree as ET

UTC = timezone.utc
SHANGHAI = timezone(timedelta(hours=8), name="Asia/Shanghai")
CATEGORY = "cs.IR"
API_ENDPOINTS = ("https://export.arxiv.org/api/query", "https://arxiv.org/api/query")
RECENT_LIST_URL = "https://arxiv.org/list/cs.IR/recent?skip=0&show=25"
RSS_URL = "https://rss.arxiv.org/rss/cs.IR"
USER_AGENT = "daily-arxiv-digest/2.0 (personal research digest)"
ARXIV_ID_PATTERN = r"(?:[a-z-]+/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?"
SUCCESS_STATUSES = {"verified", "visual_review_passed"}
REVIEW_SECTIONS = (
    "论文推荐理由", "一句话总结", "背景痛点", "核心洞察", "关键方法",
    "实验结论", "落地收益",
)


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
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return default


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
                delay = int(response.headers.get("Retry-After", 2 ** attempt))
                time.sleep(min(delay, 30))
                continue
            response.raise_for_status()
            return response.content, response.url, response.headers.get("content-type", "")
        except requests.RequestException as exc:
            last_error = exc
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
        if not versioned_id:
            continue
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
    build_text = channel.findtext("lastBuildDate", default="").strip()
    try:
        build_time = parsedate_to_datetime(build_text).astimezone(UTC)
    except (TypeError, ValueError) as exc:
        raise ValueError("RSS feed has no valid build time") from exc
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
    return papers, build_time, skipped


def determine_window(
    state: dict[str, Any], now: datetime, initial_hours: int, overlap_hours: int
) -> tuple[datetime, datetime]:
    end = now.astimezone(UTC)
    previous = parse_time(state.get("last_success_at", ""))
    start = previous - timedelta(hours=overlap_hours) if previous else end - timedelta(hours=initial_hours)
    return start, end


def fetch_window(
    start: datetime,
    end: datetime,
    *,
    page_size: int,
    max_pages: int,
    primary_only: bool,
    previous_rss_batch: str = "",
    coverage: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    rss_failure = ""
    rss_included = []
    if not primary_only:
        try:
            payload, rss_url, _ = request_bytes(RSS_URL, attempts=2)
            rss_papers, build_time, skipped = parse_rss(payload)
            # A recent timestamp alone does not establish batch continuity.
            previous = parse_time(previous_rss_batch)
            fresh = end - timedelta(hours=6) <= build_time <= end
            contiguous = bool(previous and previous < build_time and (
                build_time - previous <= timedelta(hours=26)
                or (build_time.date() - previous.date()).days >= 2 and window_uses_only_skipped_days(
                    previous + timedelta(days=1), build_time - timedelta(days=1), skipped
                )
            ))
            short_window = build_time - timedelta(hours=24) <= start <= build_time
            if fresh:
                rss_included = [
                    paper for paper in rss_papers
                    if paper["announce_type"] in {"new", "cross"}
                    and start <= parse_time(paper["published"]) <= end
                ]
                if coverage is not None:
                    coverage["rss_batch"] = build_time.isoformat()
                if (contiguous or short_window) and rss_papers:
                    if coverage is not None:
                        coverage.update(basis="announcement_batch", status="covered")
                    return rss_included, [rss_url]
                rss_failure = "RSS batch continuity is unproved or feed is empty"
            elif previous == build_time and window_uses_only_skipped_days(start, end, skipped):
                if coverage is not None:
                    coverage.update(basis="announcement_batch", status="covered", rss_batch=build_time.isoformat())
                return [], [rss_url]
            else:
                rss_failure = "RSS feed does not cover the requested window"
        except Exception as exc:
            rss_failure = str(exc)
    collected: dict[str, dict[str, Any]] = {p["versioned_id"]: p for p in rss_included}
    sources: list[str] = [RSS_URL] if rss_included else []
    crossed_start = False
    for page in range(max_pages):
        params = {
            "search_query": f"cat:{CATEGORY}",
            "start": page * page_size,
            "max_results": page_size,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        failures = []
        entries: list[dict[str, Any]] = []
        for endpoint in API_ENDPOINTS:
            try:
                payload, final_url, _ = request_bytes(endpoint, params=params)
                entries = parse_atom(payload)
                sources.append(final_url)
                break
            except Exception as exc:
                failures.append(str(exc))
        if not entries:
            if failures:
                empty_source = certify_empty_window_from_recent_listing(start)
                if empty_source:
                    sources.append(empty_source)
                    if coverage is not None:
                        coverage.update(basis="recent_listing", status="covered")
                    return list(collected.values()), sources
                raise RuntimeError("arXiv API endpoints failed: " + " | ".join(failures))
            crossed_start = True
            break
        oldest: datetime | None = None
        for paper in entries:
            published = parse_time(paper["published"])
            if published:
                oldest = published if oldest is None else min(oldest, published)
            if published and start <= published <= end:
                if not primary_only or paper["primary_category"] == CATEGORY:
                    if CATEGORY in paper["categories"]:
                        collected[paper["versioned_id"]] = paper
        if oldest and oldest < start:
            crossed_start = True
            break
        if len(entries) < page_size:
            crossed_start = True
            break
        time.sleep(3)
    if not crossed_start:
        raise RuntimeError("pagination safety limit reached before the start of the window")
    papers = sorted(collected.values(), key=lambda item: item["published"], reverse=True)
    if rss_failure:
        sources.insert(0, f"RSS unavailable: {rss_failure}")
    if coverage is not None:
        coverage.update(basis="submission_window", status="limited",
                        note="API uses first submission time; historical cross-list announcements are not certified.")
    return papers, sources


def certify_empty_window_from_recent_listing(start: datetime) -> str:
    """Return the official listing URL only when it safely proves an empty window.

    The listing lacks abstracts and exact submission timestamps, so it must never
    be used to synthesize candidates. It is only a conservative empty-batch
    fallback when the newest displayed announcement date is before the UTC date
    on which the requested window starts.
    """
    from bs4 import BeautifulSoup

    try:
        payload, final_url, content_type = request_bytes(RECENT_LIST_URL, attempts=2)
    except RuntimeError:
        return ""
    if "html" not in content_type.lower():
        return ""
    soup = BeautifulSoup(payload, "html.parser")
    heading = next(
        (node.get_text(" ", strip=True) for node in soup.select("h3") if "showing" in node.get_text()),
        "",
    )
    match = re.search(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),\s+\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4}", heading)
    if not match:
        return ""
    latest = datetime.strptime(match.group(0), "%a, %d %b %Y").date()
    return final_url if latest < start.astimezone(UTC).date() else ""


def window_uses_only_skipped_days(
    start: datetime, end: datetime, skipped: set[str]
) -> bool:
    day = start.astimezone(UTC).date()
    last_day = end.astimezone(UTC).date()
    while day <= last_day:
        if day.strftime("%A").lower() not in skipped:
            return False
        day += timedelta(days=1)
    return True


@dataclass
class Paths:
    workspace: Path
    run_date: str

    @property
    def base(self) -> Path:
        return self.workspace / "data" / "arxiv-digest"

    @property
    def state(self) -> Path:
        return self.base / "state" / "state.json"

    @property
    def run_dir(self) -> Path:
        return self.base / "runs" / self.run_date

    @property
    def prepared(self) -> Path:
        return self.run_dir / "prepared.json"

    @property
    def digest(self) -> Path:
        return self.base / "digests" / f"搜广推论文速递-{self.run_date}.md"


def prepare(
    workspace: Path,
    *,
    initial_hours: int,
    overlap_hours: int,
    page_size: int,
    max_pages: int,
    primary_only: bool,
    now: datetime | None = None,
) -> Path:
    now = (now or datetime.now(UTC)).astimezone(UTC)
    paths = Paths(workspace, now.astimezone(SHANGHAI).strftime("%Y%m%d"))
    state = load_json(paths.state, {"screened_versions": {}, "digested_versions": {}})
    start, end = determine_window(state, now, initial_hours, overlap_hours)
    if paths.prepared.exists():
        raise ValueError("run already exists; reuse its prepared.json or use an isolated workspace")
    coverage: dict[str, Any] = {}
    fetched, sources = fetch_window(
        start, end, page_size=page_size, max_pages=max_pages, primary_only=primary_only,
        previous_rss_batch=state.get("last_rss_batch", ""), coverage=coverage,
    )
    screened = state.get("screened_versions", {})
    pending = state.get("pending_versions", {})
    merged = {key: item["paper"] for key, item in pending.items()}
    merged.update({paper["versioned_id"]: paper for paper in fetched if paper["versioned_id"] not in screened})
    candidates = list(merged.values())
    payload = {
        "schema_version": 2,
        "status": "prepared",
        "category": CATEGORY,
        "primary_only": primary_only,
        "generated_at": now.isoformat(),
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "sources": sources,
        "coverage": coverage,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "counts": {"fetched_in_window": len(fetched), "new_candidates": len(candidates)},
        "candidates": candidates,
    }
    atomic_write_json(paths.prepared, payload)
    return paths.prepared


def html_to_markdown(paper: dict[str, Any], output_dir: Path) -> dict[str, Any] | None:
    from bs4 import BeautifulSoup
    from markdownify import markdownify

    try:
        payload, final_url, content_type = request_bytes(paper["html_url"], attempts=2)
    except RuntimeError:
        return None
    if "html" not in content_type.lower() or b"<html" not in payload[:1200].lower():
        return None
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
        return None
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


def detect_multicolumn(document: Any) -> list[int]:
    result = []
    for index, page in enumerate(document):
        width = page.rect.width
        blocks = [
            block
            for block in page.get_text("blocks")
            if len(block) > 4 and len(str(block[4]).strip()) > 40
        ]
        left = sum(1 for block in blocks if block[2] < width * 0.58)
        right = sum(1 for block in blocks if block[0] > width * 0.42)
        if left >= 2 and right >= 2:
            result.append(index + 1)
    return result


def pdf_to_markdown(paper: dict[str, Any], output_dir: Path) -> dict[str, Any]:
    import pymupdf
    import pymupdf4llm

    urls = [paper["pdf_url"], f"https://export.arxiv.org/pdf/{paper['versioned_id']}"]
    payload = b""
    final_url = ""
    errors = []
    for url in dict.fromkeys(urls):
        try:
            payload, final_url, _ = request_bytes(url, attempts=2)
            if payload.startswith(b"%PDF"):
                break
            errors.append(f"{url}: not a PDF")
            payload = b""
        except RuntimeError as exc:
            errors.append(str(exc))
    if not payload:
        raise RuntimeError("PDF endpoints failed: " + " | ".join(errors))

    pdf_path = output_dir / f"{paper['versioned_id']}.pdf"
    atomic_write_bytes(pdf_path, payload)
    document = pymupdf.open(pdf_path)
    if document.page_count < 2:
        document.close()
        raise RuntimeError("unexpected PDF page count")
    first_pages_text = "\n".join(
        document[index].get_text("text") for index in range(min(2, document.page_count))
    )
    url_id = extract_arxiv_id(final_url)
    preview = output_dir / "page-1.png"
    document[0].get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False).save(preview)
    chunks = pymupdf4llm.to_markdown(document, page_chunks=True, show_progress=False)
    pages = []
    page_lengths = []
    for index, chunk in enumerate(chunks, start=1):
        text = (chunk.get("text", "") if isinstance(chunk, dict) else str(chunk)).strip()
        page_lengths.append(len(text))
        pages.append(f"# PDF 第 {index} 页\n\n{text}")
    markdown = "\n\n---\n\n".join(pages) + "\n"
    nonempty_lines = [line for line in markdown.splitlines() if line.strip()]
    replacement_ratio = markdown.count("�") / max(1, len(markdown))
    short_line_ratio = sum(len(line.strip()) < 8 for line in nonempty_lines) / max(
        1, len(nonempty_lines)
    )
    checks = {
        "expected_versioned_id": paper["versioned_id"],
        "final_url_versioned_id": url_id,
        "version_match": url_id.lower() == paper["versioned_id"].lower(),
        "pdf_sha256": hashlib.sha256(payload).hexdigest(),
        "page_count": document.page_count,
        "title_similarity": round(title_similarity(paper["title"], first_pages_text[:7000]), 4),
        "abstract_coverage": round(source_coverage(paper["abstract"], first_pages_text), 4),
        "characters": len(markdown),
        "minimum_page_characters": min(page_lengths, default=0),
        "replacement_character_ratio": round(replacement_ratio, 6),
        "short_line_ratio": round(short_line_ratio, 4),
        "detected_multicolumn_pages": detect_multicolumn(document),
    }
    ok = (
        checks["version_match"]
        and checks["title_similarity"] >= 0.50
        and checks["abstract_coverage"] >= 0.45
        and len(markdown) >= 4000
        and min(page_lengths, default=0) >= 80
        and replacement_ratio < 0.002
        and short_line_ratio < 0.55
    )
    markdown_path = output_dir / "paper.md"
    atomic_write_text(markdown_path, markdown)
    document.close()
    return {
        "method": "pdf_pymupdf4llm",
        "status": "awaiting_visual_review" if ok else "needs_manual_review",
        "markdown_path": str(markdown_path.resolve()),
        "pdf_path": str(pdf_path.resolve()),
        "preview_paths": [str(preview.resolve())],
        "source_url": final_url,
        "checks": checks,
    }


def collect_industry_signals(paper: dict[str, Any], output_dir: Path, result: dict[str, Any]) -> dict[str, Any]:
    """Collect evidence for later agent review; do not make the industry decision here."""
    import pymupdf

    pdf_path = Path(result.get("pdf_path", ""))
    if not pdf_path.is_file():
        payload = b""
        final_url = ""
        for url in (paper["pdf_url"], f"https://export.arxiv.org/pdf/{paper['versioned_id']}"):
            try:
                candidate, candidate_url, _ = request_bytes(url, attempts=2)
                if candidate.startswith(b"%PDF"):
                    payload, final_url = candidate, candidate_url
                    break
            except RuntimeError:
                continue
        if not payload:
            return {"status": "unavailable", "error": "PDF first page unavailable"}
        pdf_path = output_dir / f"{paper['versioned_id']}.pdf"
        atomic_write_bytes(pdf_path, payload)
    else:
        final_url = result.get("source_url", "")

    document = pymupdf.open(pdf_path)
    first_page = document[0].get_text("text", sort=True) if document.page_count else ""
    document.close()
    # HTML-first materialization also downloads a PDF for evidence review.
    # Persist it on the manifest so render-pages can use the same local file.
    result["pdf_path"] = str(pdf_path.resolve())
    first_page_path = output_dir / "first-page.txt"
    atomic_write_text(first_page_path, first_page.strip() + "\n")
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
        by_base.setdefault(paper["arxiv_id"].lower(), []).append(paper)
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
                if result is None or result["status"] != "verified":
                    html_attempt = result
                    result = pdf_to_markdown(paper, output_dir)
                    if html_attempt:
                        result["html_attempt"] = html_attempt
            except Exception as exc:
                result = {"method": "unavailable", "status": "needs_manual_review", "error": str(exc)}
            result["paper"] = paper
            try:
                result["industry_signals"] = collect_industry_signals(paper, output_dir, result)
            except Exception as exc:
                result["industry_signals"] = {"status": "unavailable", "error": str(exc)}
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
    selected_ids = {paper["versioned_id"] for paper in selected}
    for item in indexed.values():
        if item["versioned_id"] not in selected_ids:
            continue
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
                    "ready": manifest.get("status") in SUCCESS_STATUSES,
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
    markdown_path = Path(manifest.get("markdown_path", ""))
    signals = manifest.get("industry_signals", {})
    first_page_path = Path(signals.get("first_page_path", ""))
    if not markdown_path.is_file() or signals.get("status") != "ready" or not first_page_path.is_file():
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
    if manifest.get("status") != "awaiting_visual_review":
        raise ValueError(f"manifest cannot be approved from status {manifest.get('status')}")
    pages = sorted({int(value) for value in re.findall(r"\d+", page_spec)})
    page_count = int(manifest.get("checks", {}).get("page_count", 0))
    required_count = min(3, page_count)
    if 1 not in pages or len(pages) < required_count:
        raise ValueError(f"review page 1 and at least {required_count - 1} additional pages")
    missing = [page for page in pages if not (manifest_path.parent / f"page-{page}.png").is_file()]
    if missing:
        raise ValueError(f"rendered pages are missing: {missing}")
    if len(note.strip()) < 12:
        raise ValueError("visual review note is too short")
    manifest["status"] = "visual_review_passed"
    manifest["visual_review"] = {
        "checked_at": datetime.now(UTC).isoformat(),
        "checked_pages": pages,
        "note": note.strip(),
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
    expected = {"affiliations", "direction", "keywords", "abstract_translation"}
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
    return errors


def _review_sections(review: str) -> tuple[dict[str, str], list[str]]:
    errors = []
    headings = list(re.finditer(r"(?m)^##[ \t]+([^\n]+)$", review))
    names = [heading.group(1).strip() for heading in headings]
    if names != list(REVIEW_SECTIONS):
        errors.append(
            f"review must contain the {len(REVIEW_SECTIONS)} exact level-2 sections in order"
        )
    if re.search(r"(?m)^#[ \t]+|^#{5,}[ \t]+", review) or (
        headings and review[:headings[0].start()].strip()
    ):
        errors.append(
            "review supports only level-2 sections and nested level-3/4 headings"
        )
    sections = {}
    for index, heading in enumerate(headings):
        name = heading.group(1).strip()
        end = headings[index + 1].start() if index + 1 < len(headings) else len(review)
        if name in REVIEW_SECTIONS and name not in sections:
            sections[name] = review[heading.end():end].strip()
    return sections, errors


def validate_review_structure(review: str) -> list[str]:
    errors = []
    sections, heading_errors = _review_sections(review)
    errors.extend(heading_errors)
    for name in REVIEW_SECTIONS:
        if not sections.get(name):
            errors.append(f"review has no substantive content in section: {name}")
    outcome_lines = [
        line.strip() for line in sections.get("落地收益", "").splitlines() if line.strip()
    ]
    if len(outcome_lines) < 3:
        errors.append("落地收益 must contain separate lines for scenario, baseline, and online result")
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
            f"line {line_number}: \\operatorname is not allowed by GitHub; use \\mathrm for fixed names"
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
    return errors


def validate_figures(review: str, manifest: dict[str, Any]) -> list[str]:
    errors = []
    figures = re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", review)
    if not 1 <= len(figures) <= 2:
        errors.append("review must contain 1 or 2 figures")
    method = _review_sections(review)[0].get("关键方法", "")
    if figures and not re.search(r"!\[[^\]]*\]\([^)]+\)", method):
        errors.append("review figures must appear in 关键方法")
    for alt, target in figures:
        if not alt.strip():
            errors.append("review figure is missing descriptive alt text")
        if re.match(r"(?:https?|data):", target.strip(), re.I):
            errors.append("review figure must use a local extracted asset")
    selected = manifest.get("selected_figures", [])
    if not isinstance(selected, list):
        return errors + ["manifest selected_figures must be a list"]
    if not 1 <= len(selected) <= 2:
        errors.append("manifest must contain 1 or 2 selected figures")
    selected_names = {
        Path(figure.get("path", "")).name
        for figure in selected
        if isinstance(figure, dict) and figure.get("path")
    }
    for _, target in figures:
        name = Path(target.strip()).name
        if name and name not in selected_names:
            errors.append(f"review figure is not registered in manifest: {name}")
    for figure in selected:
        if not isinstance(figure, dict):
            errors.append("manifest selected figure must be an object")
            continue
        figure_path = Path(figure.get("path", ""))
        if not figure_path.is_file():
            errors.append(f"selected figure is missing: {figure_path.name}")
        elif figure_path.name not in review:
            errors.append(f"selected figure is not referenced in review: {figure_path.name}")
        else:
            try:
                from PIL import Image
                with Image.open(figure_path) as img:
                    img.verify()
                with Image.open(figure_path) as img:
                    img.load()
            except Exception as exc:
                errors.append(f"selected figure cannot be decoded: {figure_path.name}: {exc}")
    return errors


def validate_asset_paths(review: str, manifest: dict[str, Any], digest_dir: Path) -> list[str]:
    """Check actual Markdown targets, not merely matching basenames."""
    registered = {Path(item["path"]).resolve() for item in manifest.get("selected_figures", [])}
    errors = []
    for target in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", review):
        path = Path(target)
        if path.is_absolute() or ".." in path.parts:
            errors.append(f"figure must be a repository-relative asset: {target}")
            continue
        resolved = (digest_dir / path).resolve()
        if resolved not in registered or not resolved.is_file():
            errors.append(f"figure target does not resolve to registered asset: {target}")
    return errors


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
    affiliations = escape_markdown_table_cell("、".join(metadata["affiliations"]))
    direction = escape_markdown_table_cell(metadata["direction"])
    keywords = escape_markdown_table_cell("、".join(metadata["keywords"]))
    return (
        f"| [{title}]({paper['abs_url']}) | {affiliations} | "
        f"{direction} | {keywords} |"
    )


def assemble(
    prepared_path: Path,
    output: Path | None,
    selected_path: Path,
) -> Path:
    prepared = load_json(prepared_path, {})
    selected = read_selected(prepared, selected_path, require_evidence=True)
    decisions = read_screening(prepared, selected_path)
    if output is None:
        output = prepared_path.parents[2] / "digests" / f"搜广推论文速递-{prepared_path.parent.name}.md"
    overview_rows = []
    rendered_reviews = []
    for paper in selected:
        manifest_path = prepared_path.parent / "papers" / paper["versioned_id"] / "manifest.json"
        manifest = load_json(manifest_path, {})
        if manifest.get("status") not in SUCCESS_STATUSES:
            raise ValueError(f"{paper['versioned_id']} is not verified")
        review_path = prepared_path.parent / "reviews" / f"{paper['versioned_id']}.md"
        metadata_path = prepared_path.parent / "reviews" / f"{paper['versioned_id']}.json"
        review = review_path.read_text(encoding="utf-8") if review_path.is_file() else ""
        metadata = load_json(metadata_path, None)
        errors = (
            validate_paper_metadata(metadata)
            + validate_review_structure(review)
            + lint_markdown_math(review)
            + validate_figures(review, manifest)
            + validate_asset_paths(review, manifest, output.parent)
        )
        if errors:
            raise ValueError(f"{paper['versioned_id']}: {'; '.join(errors)}")
        overview_rows.append(render_overview_row(paper, metadata))
        rendered_reviews.append(render_review(paper, metadata, review))
    content = format_digest(
        prepared,
        prepared_path.parent.name,
        overview_rows,
        rendered_reviews,
        decisions,
    )
    atomic_write_text(output, content)
    return output


def format_digest(
    prepared: dict[str, Any],
    date: str,
    overview_rows: list[str],
    rendered_reviews: list[str],
    decisions: dict[str, Any] | None = None,
) -> str:
    """Shared serialization lets finish reject stale or altered assemblies."""
    lines = [
        f"# 搜广推论文速递｜{date[:4]}-{date[4:6]}-{date[6:8]}",
        "",
        "## 今日概览",
        "",
        f"- 抓取窗口：{prepared.get('window', {}).get('start', '')} 至 {prepared.get('window', {}).get('end', '')}",
        f"- cs.IR 候选：{len(prepared.get('candidates', []))}",
        f"- 大厂线上 A/B 论文：{len(rendered_reviews)}",
    ]
    if decisions is not None:
        pending = sum(item["status"] == "pending" for item in decisions.values())
        lines.append(f"- 待核实：{pending}（不计为已完成筛选）")
    coverage = prepared.get("coverage", {})
    if coverage.get("status") == "limited":
        lines.extend(["", "> 覆盖说明：本次来源未认证历史 cross-list 公告完整性；入选结论仅针对已取得的候选。"])
    if prepared.get("replay"):
        lines.extend(["", "> 历史候选回放预览，未发布，也未推进正式运行状态。"])
    if overview_rows:
        lines.extend([
            "",
            "### 入选论文概览",
            "",
            "| 论文 | 组织 | 方向 | 关键词 |",
            "| --- | --- | --- | --- |",
            *overview_rows,
        ])
    lines.extend(["", "## 详细解读", ""])
    lines.append(
        "\n\n---\n\n".join(rendered_reviews)
        if rendered_reviews else "本次没有选择详细解读论文。"
    )
    lines.append("")
    return "\n".join(lines)

def finish(
    workspace: Path,
    prepared_path: Path,
    digest_path: Path,
    selected_path: Path,
    *, preview: bool = False,
) -> Path:
    prepared = load_json(prepared_path, {})
    selected = read_selected(prepared, selected_path, require_evidence=True)
    decisions = read_screening(prepared, selected_path)
    digest = digest_path.read_text(encoding="utf-8") if digest_path.is_file() else ""
    if len(digest.strip()) < 100 or not digest.startswith("# 搜广推论文速递"):
        raise ValueError("digest is missing or invalid")
    overview_rows = []
    rendered_reviews = []
    for paper in selected:
        manifest = load_json(
            prepared_path.parent / "papers" / paper["versioned_id"] / "manifest.json", {}
        )
        if manifest.get("status") not in SUCCESS_STATUSES:
            raise ValueError(f"{paper['versioned_id']} is not verified")
        review_path = prepared_path.parent / "reviews" / f"{paper['versioned_id']}.md"
        metadata_path = prepared_path.parent / "reviews" / f"{paper['versioned_id']}.json"
        review = review_path.read_text(encoding="utf-8") if review_path.is_file() else ""
        metadata = load_json(metadata_path, None)
        errors = (
            validate_paper_metadata(metadata)
            + validate_review_structure(review)
            + lint_markdown_math(review)
            + validate_figures(review, manifest)
            + validate_asset_paths(review, manifest, digest_path.parent)
        )
        if errors:
            raise ValueError(f"{paper['versioned_id']}: {'; '.join(errors)}")
        if paper["title"] not in digest:
            raise ValueError(f"{paper['versioned_id']} is valid but missing from digest")
        overview_rows.append(render_overview_row(paper, metadata))
        rendered_reviews.append(render_review(paper, metadata, review))
    if digest != format_digest(
        prepared,
        prepared_path.parent.name,
        overview_rows,
        rendered_reviews,
        decisions,
    ):
        raise ValueError("digest differs from current reviews or selection; run assemble again")
    paths = Paths(workspace, prepared_path.parent.name)
    state = load_json(paths.state, {"screened_versions": {}, "digested_versions": {}})
    completed_at = datetime.now(UTC).isoformat()
    if preview:
        report = prepared_path.parent / "preview-run.json"
        atomic_write_json(report, {
            "status": "validated_preview", "published": False, "state_updated": False,
            "selected_versions": [p["versioned_id"] for p in selected],
            "counts": {status: sum(d["status"] == status for d in decisions.values())
                       for status in ("selected", "excluded", "pending")},
            "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "digest_sha256": hashlib.sha256(digest_path.read_bytes()).hexdigest(),
            "checked_at": completed_at,
        })
        return report
    for paper in prepared.get("candidates", []):
        decision = decisions[paper["versioned_id"]]
        if decision["status"] == "pending":
            state.setdefault("screened_versions", {}).pop(paper["versioned_id"], None)
            state.setdefault("pending_versions", {})[paper["versioned_id"]] = {
                "paper": paper, "decision": decision, "last_attempt_at": completed_at,
            }
            continue
        state.setdefault("pending_versions", {}).pop(paper["versioned_id"], None)
        state.setdefault("screened_versions", {})[paper["versioned_id"]] = {
            "title": paper["title"],
            "screened_at": completed_at,
            "decision": decision,
        }
    for paper in selected:
        state.setdefault("digested_versions", {})[paper["versioned_id"]] = {
            "title": paper["title"],
            "completed_at": completed_at,
            "digest": str(digest_path.resolve()),
        }
    selected_ids = {paper["versioned_id"] for paper in selected}
    current_digest = str(digest_path.resolve())
    for versioned_id, record in list(state.get("digested_versions", {}).items()):
        if versioned_id not in selected_ids and record.get("digest") == current_digest:
            del state["digested_versions"][versioned_id]
    prepared_end = parse_time(prepared.get("window", {}).get("end", ""))
    existing_end = parse_time(state.get("last_success_at", ""))
    if prepared_end or existing_end:
        state["last_success_at"] = max(
            value for value in (prepared_end, existing_end) if value is not None
        ).isoformat()
    state["updated_at"] = completed_at
    rss_batch = prepared.get("coverage", {}).get("rss_batch")
    if rss_batch and parse_time(rss_batch):
        old_batch = parse_time(state.get("last_rss_batch", ""))
        if not old_batch or parse_time(rss_batch) > old_batch:
            state["last_rss_batch"] = rss_batch
    atomic_write_json(paths.state, state)
    run_manifest = {
        "status": "partial" if any(d["status"] == "pending" for d in decisions.values()) else "success",
        "finished_at": completed_at,
        "category": CATEGORY,
        "counts": {
            "screened": len(prepared.get("candidates", [])),
            "digested": len(selected),
        },
        "selected_versions": [paper["versioned_id"] for paper in selected],
        "digest_path": str(digest_path.resolve()),
    }
    run_path = prepared_path.parent / "run.json"
    atomic_write_json(run_path, run_manifest)
    return run_path


def check_environment() -> dict[str, Any]:
    import importlib.util

    modules = ["requests", "bs4", "markdownify", "pymupdf", "pymupdf4llm", "PIL"]
    missing = [name for name in modules if importlib.util.find_spec(name) is None]
    return {"ok": not missing, "missing_modules": missing, "category": CATEGORY}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prepare and validate a daily arXiv cs.IR digest")
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    prepare_parser = sub.add_parser("prepare")
    prepare_parser.add_argument("--initial-hours", type=int, default=72)
    prepare_parser.add_argument("--overlap-hours", type=int, default=6)
    prepare_parser.add_argument("--page-size", type=int, default=100)
    prepare_parser.add_argument("--max-pages", type=int, default=20)
    prepare_parser.add_argument("--primary-only", action="store_true")
    materialize_parser = sub.add_parser("materialize")
    materialize_parser.add_argument("--prepared", type=Path, required=True)
    materialize_parser.add_argument("--shortlist", type=Path, required=True)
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
    finish_parser = sub.add_parser("finish")
    finish_parser.add_argument("--prepared", type=Path, required=True)
    finish_parser.add_argument("--digest", type=Path, required=True)
    finish_parser.add_argument("--selected", type=Path, required=True)
    finish_parser.add_argument("--preview", action="store_true", help="Validate without updating incremental state or claiming publication")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    workspace = args.workspace.resolve()
    skill_root = Path(__file__).resolve().parent.parent
    if args.command == "check":
        result = check_environment()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 2
    if args.command == "prepare":
        result = prepare(
            workspace,
            initial_hours=args.initial_hours,
            overlap_hours=args.overlap_hours,
            page_size=args.page_size,
            max_pages=args.max_pages,
            primary_only=args.primary_only,
        )
    elif args.command == "materialize":
        result = materialize(
            args.prepared.resolve(), skill_root, args.shortlist.resolve(),
        )
    elif args.command == "render-pages":
        print("\n".join(str(path) for path in render_pages(args.manifest.resolve(), args.pages)))
        return 0
    elif args.command == "extract-figure":
        result = extract_figure(
            args.manifest.resolve(), args.page, args.clip, args.output, args.caption,
        )
    elif args.command == "approve-visual-review":
        result = approve_visual_review(args.manifest.resolve(), args.checked_pages, args.note)
    elif args.command == "assemble":
        result = assemble(
            args.prepared.resolve(), args.output.resolve() if args.output else None,
            args.selected.resolve(),
        )
    else:
        result = finish(
            workspace, args.prepared.resolve(), args.digest.resolve(), args.selected.resolve(),
            preview=args.preview,
        )
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
