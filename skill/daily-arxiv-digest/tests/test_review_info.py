import importlib.util
from pathlib import Path
import sys


SCRIPT = Path(__file__).parents[1] / "scripts" / "arxiv_digest.py"
SPEC = importlib.util.spec_from_file_location("arxiv_digest", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def test_structured_card_replaces_legacy_direction(tmp_path):
    workspace = tmp_path
    pdf = workspace / "runs" / "20260830" / "papers" / "2608.1v1" / "paper.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"pdf")
    asset = workspace / "digests" / "assets" / "20260830" / "figure.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"png")
    title = "Exact Paper Title"
    card = f"""# {title}

## 📄 论文信息

> - 🔗 **论文链接**：[{title}](https://arxiv.org/abs/2608.1v1)
> - 👥 **作者**：Alice、Bob
> - 🏢 **组织**：Example Technology
> - 🧭 **方向**：推荐精排｜多任务学习
> - 🔑 **关键词**：推荐精排、多任务学习、线上实验
> - 📝 **摘要**：{"这是忠实的中文摘要，说明论文问题、方法设计、实验设置和主要结论。" * 5}
"""
    sections = []
    for name in MODULE.REVIEW_SECTIONS:
        size = MODULE.MIN_SECTION_CJK[name] + 20
        body = "方法与证据边界需要结合生产实验进行解释。" * (size // 18 + 1)
        if name == "落地收益":
            body = "线上 A/B：已报告\n\n" + body
        if name == "关键方法":
            body += "\n\n![核心架构](assets/20260830/figure.png)\n\n" + body
        sections.append(f"## {name}\n\n{body}")
    review = card + "\n" + "\n\n".join(sections)
    manifest = {
        "pdf_path": str(pdf),
        "paper": {"title": title, "versioned_id": "2608.1v1"},
    }
    assert MODULE.validate_review(review, manifest) == []


def test_missing_card_is_rejected():
    manifest = {"paper": {"title": "Exact Paper Title", "versioned_id": "2608.1v1"}}
    errors = MODULE.validate_review("# Exact Paper Title", manifest)
    assert "review is missing structured paper information" in errors
