"""
报告模块单元测试
覆盖：print_report 的纯文本输出路径（无 Rich 依赖）
"""
import io
import sys
from unittest.mock import patch, MagicMock

import pytest

from src.detector import DetectionResult, Match
from src import reporter


def _make_result_with_match(word="顶级", category="广告法", severity="high",
                             alternatives=None):
    m = Match(
        word=word,
        category=category,
        severity=severity,
        start=2,
        end=2 + len(word),
        alternatives=alternatives or [],
    )
    return DetectionResult(text=f"这是{word}产品", matches=[m], elapsed_ms=0.1)


# ─── 纯文本输出测试（不依赖 Rich）──────────────────────────────────────────────

class TestPlainOutput:
    def _capture(self, result, show_context=True):
        buf = io.StringIO()
        with patch("builtins.print", side_effect=lambda *a, **kw: buf.write(" ".join(str(x) for x in a) + "\n")):
            reporter._plain_print(result, show_context)
        return buf.getvalue()

    def test_clean_text_output(self):
        r = DetectionResult(text="正常文本", matches=[], elapsed_ms=0.5)
        out = self._capture(r)
        assert "检测通过" in out

    def test_violation_output_contains_word(self):
        r = _make_result_with_match("顶级")
        out = self._capture(r)
        assert "顶级" in out

    def test_violation_output_contains_category(self):
        r = _make_result_with_match("顶级", category="广告法")
        out = self._capture(r)
        assert "广告法" in out

    def test_output_contains_char_count(self):
        r = DetectionResult(text="hello world", matches=[], elapsed_ms=0.1)
        out = self._capture(r)
        assert "11" in out  # len("hello world") == 11


# ─── SEVERITY_ICONS / SEVERITY_COLORS 映射测试 ─────────────────────────────────

class TestSeverityMappings:
    def test_all_severities_have_icons(self):
        for sev in ("critical", "high", "medium", "low"):
            assert sev in reporter.SEVERITY_ICONS

    def test_all_severities_have_colors(self):
        for sev in ("critical", "high", "medium", "low"):
            assert sev in reporter.SEVERITY_COLORS

    def test_all_risk_levels_have_messages(self):
        for level in ("safe", "low", "medium", "high", "critical"):
            assert level in reporter.RISK_MESSAGES


# ─── print_report 调用路径测试 ──────────────────────────────────────────────────

class TestPrintReport:
    def test_print_report_clean_no_exception(self):
        r = DetectionResult(text="正常文本", matches=[], elapsed_ms=0.1)
        # 不应抛异常
        with patch.object(reporter, "HAS_RICH", False):
            with patch("builtins.print"):
                reporter.print_report(r)

    def test_print_report_violation_no_exception(self):
        r = _make_result_with_match("顶级", alternatives=["优质", "高端"])
        with patch.object(reporter, "HAS_RICH", False):
            with patch("builtins.print"):
                reporter.print_report(r)

    def test_print_report_uses_rich_when_available(self):
        r = DetectionResult(text="正常文本", matches=[], elapsed_ms=0.1)
        mock_console = MagicMock()
        with patch.object(reporter, "HAS_RICH", True):
            with patch.object(reporter, "console", mock_console):
                reporter.print_report(r)
        assert mock_console.print.called
