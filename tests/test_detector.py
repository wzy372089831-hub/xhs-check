"""
核心检测器单元测试
覆盖：WordLibrary 加载、Detector 检测、Match 属性、DetectionResult 属性
"""
import json
import tempfile
from pathlib import Path

import pytest

from src.detector import (
    Detector,
    DetectionResult,
    Match,
    WordLibrary,
)


# ─── WordLibrary 测试 ─────────────────────────────────────────────────────────

class TestWordLibrary:
    def test_load_word_count(self, test_library):
        assert test_library.total_count == 4

    def test_all_words_contains_loaded(self, test_library):
        assert "顶级" in test_library.all_words
        assert "最好" in test_library.all_words
        assert "治愈" in test_library.all_words

    def test_get_meta_known_word(self, test_library):
        meta = test_library.get_meta("顶级")
        assert meta["category"] == "广告法"
        assert meta["severity"] == "high"

    def test_get_meta_unknown_word(self, test_library):
        meta = test_library.get_meta("不存在的词")
        assert meta["severity"] == "medium"
        assert meta["category"] == "未知"

    def test_get_meta_returns_alternatives(self, test_library):
        meta = test_library.get_meta("顶级")
        assert meta["alternatives"] == ["优质", "高端", "出色"]

    def test_get_meta_no_alternatives(self, test_library):
        meta = test_library.get_meta("极致")
        assert meta["alternatives"] == []

    def test_severity_rank_for_multiple_categories(self, tmp_path):
        """同一词出现在多个类别时，取最高 severity"""
        data = {
            "version": "2.0.0",
            "total": 2,
            "alternatives": {},
            "categories": {
                "low_cat": {"description": "", "severity": "low", "words": ["测试词"]},
                "high_cat": {"description": "", "severity": "high", "words": ["测试词"]},
            },
        }
        p = tmp_path / "words.json"
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        lib = WordLibrary(path=p)
        assert lib.get_meta("测试词")["severity"] == "high"

    def test_add_and_remove_word(self, test_library):
        test_library.add_word("自定义词", category="自定义", severity="low")
        assert "自定义词" in test_library.all_words
        assert test_library.get_meta("自定义词")["category"] == "自定义"

        removed = test_library.remove_word("自定义词")
        assert removed is True
        assert "自定义词" not in test_library.all_words

    def test_remove_nonexistent_word_returns_false(self, test_library):
        assert test_library.remove_word("不存在的词") is False

    def test_real_library_loads(self):
        lib = WordLibrary()
        assert lib.total_count >= 1000


# ─── Detector 测试 ─────────────────────────────────────────────────────────────

class TestDetector:
    def test_detect_clean_text(self, test_detector):
        result = test_detector.detect("今天天气真不错")
        assert result.is_clean
        assert len(result.matches) == 0

    def test_detect_single_word(self, test_detector):
        result = test_detector.detect("这是顶级产品")
        assert not result.is_clean
        words = [m.word for m in result.matches]
        assert "顶级" in words

    def test_detect_multiple_words(self, test_detector):
        result = test_detector.detect("最好的顶级体验")
        found = {m.word for m in result.matches}
        assert "最好" in found
        assert "顶级" in found

    def test_detect_empty_string(self, test_detector):
        result = test_detector.detect("")
        assert result.is_clean

    def test_detect_whitespace_only(self, test_detector):
        result = test_detector.detect("   ")
        assert result.is_clean

    def test_detect_returns_position(self, test_detector):
        text = "这是顶级产品"
        result = test_detector.detect(text)
        m = next(m for m in result.matches if m.word == "顶级")
        assert m.start == 2
        assert m.end == 4
        assert text[m.start:m.end] == "顶级"

    def test_detect_sorted_by_position(self, test_detector):
        result = test_detector.detect("最好的顶级体验")
        starts = [m.start for m in result.matches]
        assert starts == sorted(starts)

    def test_elapsed_ms_recorded(self, test_detector):
        result = test_detector.detect("顶级产品")
        assert result.elapsed_ms >= 0

    def test_detect_file(self, test_detector, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("顶级产品", encoding="utf-8")
        result = test_detector.detect_file(f)
        assert not result.is_clean

    def test_detect_file_not_found(self, test_detector, tmp_path):
        with pytest.raises(FileNotFoundError):
            test_detector.detect_file(tmp_path / "no_such_file.txt")


# ─── Match 属性测试 ────────────────────────────────────────────────────────────

class TestMatch:
    def test_position_desc(self):
        m = Match(word="顶级", category="广告法", severity="high", start=2, end=4)
        assert "2" in m.position_desc
        assert "4" in m.position_desc

    def test_severity_label(self):
        cases = {
            "critical": "严重",
            "high": "高危",
            "medium": "中危",
            "low": "提示",
        }
        for sev, label in cases.items():
            m = Match(word="x", category="c", severity=sev, start=0, end=1)
            assert m.severity_label == label

    def test_severity_label_unknown(self):
        m = Match(word="x", category="c", severity="unknown", start=0, end=1)
        assert m.severity_label == "unknown"

    def test_alternatives_default_empty(self):
        m = Match(word="x", category="c", severity="low", start=0, end=1)
        assert m.alternatives == []

    def test_alternatives_carried(self, test_detector):
        result = test_detector.detect("顶级产品")
        m = next(m for m in result.matches if m.word == "顶级")
        assert m.alternatives == ["优质", "高端", "出色"]


# ─── DetectionResult 属性测试 ──────────────────────────────────────────────────

class TestDetectionResult:
    def _make_result(self, *words_and_severities):
        matches = [
            Match(word=w, category="测试", severity=s, start=i, end=i + len(w))
            for i, (w, s) in enumerate(words_and_severities)
        ]
        return DetectionResult(text="dummy", matches=matches)

    def test_is_clean_true(self):
        r = DetectionResult(text="hello")
        assert r.is_clean

    def test_is_clean_false(self):
        r = self._make_result(("顶级", "high"))
        assert not r.is_clean

    def test_total_words(self):
        r = DetectionResult(text="hello")
        assert r.total_words == 5

    def test_unique_words_dedup(self):
        r = self._make_result(("顶级", "high"), ("顶级", "high"), ("最好", "high"))
        assert len(r.unique_words) == 2
        assert "顶级" in r.unique_words

    def test_by_category(self):
        matches = [
            Match(word="顶级", category="广告法", severity="high", start=0, end=2),
            Match(word="治愈", category="医疗健康", severity="critical", start=3, end=5),
        ]
        r = DetectionResult(text="dummy", matches=matches)
        cats = r.by_category
        assert "广告法" in cats
        assert "医疗健康" in cats

    def test_risk_level_safe(self):
        r = DetectionResult(text="hello")
        assert r.risk_level == "safe"

    def test_risk_level_critical(self):
        r = self._make_result(("治愈", "critical"))
        assert r.risk_level == "critical"

    def test_risk_level_high(self):
        r = self._make_result(("顶级", "high"))
        assert r.risk_level == "high"

    def test_risk_level_medium(self):
        r = self._make_result(("某词", "medium"))
        assert r.risk_level == "medium"

    def test_risk_level_low(self):
        r = self._make_result(("某词", "low"))
        assert r.risk_level == "low"

    def test_risk_level_worst_wins(self):
        r = self._make_result(("a", "low"), ("b", "medium"), ("c", "critical"))
        assert r.risk_level == "critical"


# ─── 负向测试（正常内容不被误判）─────────────────────────────────────────────

class TestNegative:
    def test_normal_content_is_clean(self, test_detector):
        texts = [
            "今天分享一款护肤品，用了两周感觉皮肤变好了",
            "这款面膜价格实惠，质地轻薄，推荐敏感肌试试",
            "早安！今天天气真不错，出去走走吧",
            "刚买的咖啡机，第一次用，味道还不错",
        ]
        for text in texts:
            result = test_detector.detect(text)
            assert result.is_clean, f"误判了正常文本：{text!r}"

    def test_partial_word_not_matched(self, tmp_path):
        """不应该把子串误判为违禁词（当词库只有完整词时）"""
        data = {
            "version": "2.0.0",
            "total": 1,
            "alternatives": {},
            "categories": {
                "test": {"description": "", "severity": "low", "words": ["违禁词"]},
            },
        }
        p = tmp_path / "w.json"
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        lib = WordLibrary(path=p)
        d = Detector(library=lib)
        # "违禁" 不是词库里的词，不应被匹配
        result = d.detect("这是一段正常的违禁相关讨论")
        # "违禁词" 不在文本中，应为空
        assert result.is_clean
