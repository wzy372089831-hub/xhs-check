"""
pytest 公共 fixtures
"""
import json
import tempfile
from pathlib import Path

import pytest

from src.detector import WordLibrary, Detector


@pytest.fixture
def minimal_words_json(tmp_path):
    """最小测试词库（不依赖真实 words.json）"""
    data = {
        "version": "2.0.0",
        "total": 4,
        "alternatives": {
            "顶级": ["优质", "高端", "出色"],
            "最好": ["非常好", "品质出众"],
        },
        "categories": {
            "广告法": {
                "description": "测试用广告法词",
                "severity": "high",
                "words": ["最好", "顶级", "极致"],
            },
            "医疗健康": {
                "description": "测试用医疗词",
                "severity": "critical",
                "words": ["治愈"],
            },
        },
    }
    p = tmp_path / "words.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


@pytest.fixture
def test_library(minimal_words_json):
    return WordLibrary(path=minimal_words_json)


@pytest.fixture
def test_detector(test_library):
    return Detector(library=test_library)


@pytest.fixture
def real_detector():
    """使用真实词库的检测器（集成测试用）"""
    return Detector()
