"""
违禁词检测核心模块
使用 Aho-Corasick 自动机实现高效多模字符串匹配
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, Union

try:
    import ahocorasick
    USE_AHO_CORASICK = True
except ImportError:
    USE_AHO_CORASICK = False


@dataclass
class Match:
    """一条违禁词匹配结果"""
    word: str
    category: str
    severity: str
    start: int
    end: int
    alternatives: list[str] = field(default_factory=list)

    @property
    def position_desc(self) -> str:
        return f"位置 {self.start}-{self.end}"

    @property
    def severity_label(self) -> str:
        labels = {
            "critical": "严重",
            "high": "高危",
            "medium": "中危",
            "low": "提示",
        }
        return labels.get(self.severity, self.severity)


@dataclass
class DetectionResult:
    """检测结果"""
    text: str
    matches: list[Match] = field(default_factory=list)
    elapsed_ms: float = 0.0

    @property
    def is_clean(self) -> bool:
        return len(self.matches) == 0

    @property
    def total_words(self) -> int:
        return len(self.text)

    @property
    def unique_words(self) -> list[str]:
        return list(dict.fromkeys(m.word for m in self.matches))

    @property
    def by_category(self) -> dict[str, list[Match]]:
        result: dict[str, list[Match]] = {}
        for m in self.matches:
            result.setdefault(m.category, []).append(m)
        return result

    @property
    def by_severity(self) -> dict[str, list[Match]]:
        result: dict[str, list[Match]] = {}
        for m in self.matches:
            result.setdefault(m.severity, []).append(m)
        return result

    @property
    def risk_level(self) -> str:
        if not self.matches:
            return "safe"
        severities = {m.severity for m in self.matches}
        if "critical" in severities:
            return "critical"
        if "high" in severities:
            return "high"
        if "medium" in severities:
            return "medium"
        return "low"


class WordLibrary:
    """违禁词库管理"""

    DEFAULT_PATH = Path(__file__).parent.parent / "data" / "words.json"

    def __init__(self, path: Optional[Path] = None):
        self.path = path or self.DEFAULT_PATH
        self.data: dict = {}
        self.word_meta: dict[str, dict] = {}  # word -> {category, severity}
        self._load()

    def _load(self):
        with open(self.path, "r", encoding="utf-8") as f:
            self.data = json.load(f)

        self.word_meta = {}
        for cat_name, cat_data in self.data.get("categories", {}).items():
            severity = cat_data.get("severity", "medium")
            for word in cat_data.get("words", []):
                # 同一词出现在多个类别时，取最高 severity
                if word not in self.word_meta:
                    self.word_meta[word] = {"category": cat_name, "severity": severity, "alternatives": []}
                else:
                    existing = self.word_meta[word]
                    if self._severity_rank(severity) > self._severity_rank(existing["severity"]):
                        self.word_meta[word] = {"category": cat_name, "severity": severity, "alternatives": []}

        # 加载替换词映射
        alternatives_map = self.data.get("alternatives", {})
        for word, alts in alternatives_map.items():
            if word in self.word_meta:
                self.word_meta[word]["alternatives"] = alts

    @staticmethod
    def _severity_rank(severity: str) -> int:
        return {"low": 1, "medium": 2, "high": 3, "critical": 4}.get(severity, 0)

    @property
    def all_words(self) -> list[str]:
        return list(self.word_meta.keys())

    @property
    def total_count(self) -> int:
        return len(self.word_meta)

    def get_meta(self, word: str) -> dict:
        return self.word_meta.get(word, {"category": "未知", "severity": "medium", "alternatives": []})

    def add_word(self, word: str, category: str = "自定义", severity: str = "medium"):
        """添加自定义词汇"""
        if "categories" not in self.data:
            self.data["categories"] = {}
        if category not in self.data["categories"]:
            self.data["categories"][category] = {
                "description": "用户自定义词库",
                "severity": severity,
                "words": []
            }
        if word not in self.data["categories"][category]["words"]:
            self.data["categories"][category]["words"].append(word)
        self.word_meta[word] = {"category": category, "severity": severity}
        self._save()

    def remove_word(self, word: str) -> bool:
        """删除词汇"""
        found = False
        for cat_data in self.data.get("categories", {}).values():
            if word in cat_data.get("words", []):
                cat_data["words"].remove(word)
                found = True
        if word in self.word_meta:
            del self.word_meta[word]
        if found:
            self._save()
        return found

    def _save(self):
        # 更新 total
        total = sum(len(c.get("words", [])) for c in self.data.get("categories", {}).values())
        self.data["total"] = total
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)


class Detector:
    """违禁词检测器"""

    def __init__(self, library: Optional[WordLibrary] = None):
        self.library = library or WordLibrary()
        self._automaton = None
        self._build_automaton()

    def _build_automaton(self):
        if USE_AHO_CORASICK:
            self._automaton = ahocorasick.Automaton()
            for word in self.library.all_words:
                self._automaton.add_word(word, word)
            self._automaton.make_automaton()
        # fallback: 不用自动机，直接用字符串查找

    def detect(self, text: str) -> DetectionResult:
        """检测文本中的违禁词"""
        if not text or not text.strip():
            return DetectionResult(text=text)

        start_time = time.perf_counter()
        matches = self._find_matches(text)
        elapsed = (time.perf_counter() - start_time) * 1000

        result = DetectionResult(text=text, matches=matches, elapsed_ms=elapsed)
        return result

    def _find_matches(self, text: str) -> list[Match]:
        matches: list[Match] = []
        seen: set[tuple] = set()  # (word, start) dedup

        if USE_AHO_CORASICK and self._automaton:
            for end_idx, word in self._automaton.iter(text):
                start_idx = end_idx - len(word) + 1
                key = (word, start_idx)
                if key not in seen:
                    seen.add(key)
                    meta = self.library.get_meta(word)
                    matches.append(Match(
                        word=word,
                        category=meta["category"],
                        severity=meta["severity"],
                        start=start_idx,
                        end=end_idx + 1,
                        alternatives=meta.get("alternatives", []),
                    ))
        else:
            # 回退：逐词查找（性能略低）
            for word in self.library.all_words:
                pos = 0
                while True:
                    idx = text.find(word, pos)
                    if idx == -1:
                        break
                    key = (word, idx)
                    if key not in seen:
                        seen.add(key)
                        meta = self.library.get_meta(word)
                        matches.append(Match(
                            word=word,
                            category=meta["category"],
                            severity=meta["severity"],
                            start=idx,
                            end=idx + len(word),
                            alternatives=meta.get("alternatives", []),
                        ))
                    pos = idx + 1

        # 按位置排序
        matches.sort(key=lambda m: m.start)
        return matches

    def detect_file(self, filepath: Union[str, Path]) -> DetectionResult:
        """检测文件内容"""
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在：{filepath}")
        text = path.read_text(encoding="utf-8")
        return self.detect(text)
