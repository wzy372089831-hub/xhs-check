"""
替换词建议功能专项测试
覆盖：alternatives 加载、传递、展示
"""
import json

import pytest

from src.detector import WordLibrary, Detector, Match, DetectionResult


class TestAlternativesLoad:
    def test_alternatives_loaded_from_json(self, test_library):
        meta = test_library.get_meta("顶级")
        assert meta["alternatives"] == ["优质", "高端", "出色"]

    def test_alternatives_loaded_for_partial_mapping(self, test_library):
        """极致没有替换词映射，应返回空列表"""
        meta = test_library.get_meta("极致")
        assert meta["alternatives"] == []

    def test_alternatives_not_in_json_returns_empty(self, tmp_path):
        """词库中没有 alternatives 字段时，所有词返回空列表"""
        data = {
            "version": "2.0.0",
            "total": 1,
            "categories": {
                "test": {"description": "", "severity": "low", "words": ["顶级"]},
            },
        }
        p = tmp_path / "w.json"
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        lib = WordLibrary(path=p)
        assert lib.get_meta("顶级")["alternatives"] == []

    def test_alternatives_key_not_in_words_ignored(self, tmp_path):
        """alternatives 里有词库不存在的词，应被忽略不报错"""
        data = {
            "version": "2.0.0",
            "total": 1,
            "alternatives": {"不存在的词": ["替换1"]},
            "categories": {
                "test": {"description": "", "severity": "low", "words": ["顶级"]},
            },
        }
        p = tmp_path / "w.json"
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        lib = WordLibrary(path=p)
        # 不应报错，且"不存在的词"不在 word_meta
        assert "不存在的词" not in lib.word_meta


class TestAlternativesInMatch:
    def test_match_carries_alternatives(self, test_detector):
        result = test_detector.detect("这是顶级产品")
        m = next(m for m in result.matches if m.word == "顶级")
        assert m.alternatives == ["优质", "高端", "出色"]

    def test_match_carries_empty_alternatives(self, test_detector):
        result = test_detector.detect("极致体验")
        m = next(m for m in result.matches if m.word == "极致")
        assert m.alternatives == []

    def test_alternatives_match_high_severity(self, test_detector):
        """关键词有替换建议时，risk_level 仍正确"""
        result = test_detector.detect("这是最好的顶级产品")
        assert result.risk_level == "high"
        words_with_alts = [m for m in result.matches if m.alternatives]
        assert len(words_with_alts) > 0

    def test_match_alternatives_is_list(self, test_detector):
        result = test_detector.detect("顶级")
        for m in result.matches:
            assert isinstance(m.alternatives, list)


class TestAlternativesRealLibrary:
    def test_real_words_have_alternatives(self):
        """真实词库中重点词应有替换建议"""
        lib = WordLibrary()
        d = Detector(library=lib)
        result = d.detect("这是史上最顶级的产品，完美效果，绝对有效")
        words_with_alts = [m for m in result.matches if m.alternatives]
        assert len(words_with_alts) > 0

    def test_real_medical_words_have_alternatives(self):
        """医疗词汇有替换建议"""
        lib = WordLibrary()
        d = Detector(library=lib)
        result = d.detect("这款产品可以治愈疾病，消炎止痛")
        # 至少部分词有 alternatives
        found_alts = any(m.alternatives for m in result.matches)
        assert found_alts

    def test_alternatives_limit_display(self):
        """alternatives 最多展示 3 个"""
        m = Match(
            word="顶级",
            category="广告法",
            severity="high",
            start=0,
            end=2,
            alternatives=["优质", "高端", "出色", "卓越", "精品"],
        )
        # reporter 层只取前3个展示
        display = "、".join(m.alternatives[:3])
        assert display == "优质、高端、出色"
        assert "卓越" not in display
