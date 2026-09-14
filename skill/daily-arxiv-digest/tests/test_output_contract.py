import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).parents[1] / "scripts" / "arxiv_digest.py"
SPEC = importlib.util.spec_from_file_location("arxiv_digest", SCRIPT)
digest = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = digest
SPEC.loader.exec_module(digest)


PAPER = {
    "versioned_id": "2609.12345v1",
    "title": "A Production Recommender",
    "authors": ["Alice Zhang", "Bo Li"],
    "abs_url": "https://arxiv.org/abs/2609.12345v1",
}
METADATA = {
    "affiliations": ["Example Technology"],
    "direction": "推荐召回｜多兴趣向量检索",
    "keywords": ["多兴趣召回", "集合预测", "动态检索"],
    "abstract_translation": "本文研究大规模推荐系统中的多兴趣召回，并报告离线实验与生产线上对照实验。",
}


def review(method_body: str = "方法以用户序列为输入，并输出用于检索的兴趣向量。") -> str:
    bodies = {
        "论文推荐理由": "论文来自工业推荐场景，问题和线上证据明确。",
        "一句话总结": "作者用集合预测减少兴趣表示坍缩，并按置信度调度检索。",
        "背景痛点": "固定数量的兴趣向量会浪费查询预算，也可能遗漏动态偏好。",
        "核心洞察": "兴趣是否存在与兴趣表示本身应当联合学习。",
        "关键方法": method_body,
        "实验结论": "主结果、消融和效率实验分别支持准确率与查询成本主张。",
        "落地收益": "线上 A/B：已报告\n\n生产流量实验设置了对照组。",
        "应用风险": "收益依赖行为密度，冷启动用户仍需单独处理。",
    }
    return "\n\n".join(f"## {name}\n\n{bodies[name]}" for name in digest.REVIEW_SECTIONS)


class PaperMetadataTests(unittest.TestCase):
    def test_card_uses_source_identity_and_translated_abstract(self):
        self.assertEqual([], digest.validate_paper_metadata(METADATA))
        card = digest.render_paper_card(PAPER, METADATA)
        self.assertIn(PAPER["title"], card)
        self.assertIn(PAPER["abs_url"], card)
        self.assertIn(METADATA["abstract_translation"], card)

    def test_metadata_rejects_summary_side_channels(self):
        value = {**METADATA, "summary": "解读者总结"}
        self.assertIn(
            "paper metadata has unsupported fields: summary",
            digest.validate_paper_metadata(value),
        )


class MarkdownMathTests(unittest.TestCase):
    def test_supported_math_passes(self):
        text = "变量 $x$ 表示兴趣。\n\n$$\nL = L_{main} + \\lambda L_{aux}\n$$\n\n其中 $L$ 是训练目标。"
        self.assertEqual([], digest.lint_markdown_math(text))

    def test_escaped_delimiters_and_unbalanced_math_fail(self):
        errors = digest.lint_markdown_math(r"错误的 \(x\) 与 $y")
        self.assertTrue(any("escaped LaTeX" in error for error in errors))
        self.assertTrue(any("unbalanced" in error for error in errors))

    def test_math_in_table_fails(self):
        errors = digest.lint_markdown_math("| 指标 | $AUC$ |")
        self.assertTrue(any("tables" in error for error in errors))


class ReviewAssemblyTests(unittest.TestCase):
    def test_review_contract_and_local_figure(self):
        with tempfile.TemporaryDirectory() as directory:
            figure = Path(directory) / "architecture.png"
            figure.write_bytes(b"png")
            body = review(
                "先看整体数据流。\n\n"
                f"![集合预测与动态检索架构]({figure})\n\n"
                "编码器产生候选兴趣，匹配目标负责去重，存在概率控制在线查询数量。"
            )
            manifest = {"selected_figures": [{"path": str(figure)}]}
            self.assertEqual([], digest.validate_review_structure(body))
            self.assertEqual([], digest.validate_figures(body, manifest))

    def test_information_card_is_not_allowed_in_review_source(self):
        body = "## 📄 论文信息\n\n手写信息卡。\n\n" + review()
        errors = digest.validate_review_structure(body)
        self.assertTrue(any("eight exact level-2 sections" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
