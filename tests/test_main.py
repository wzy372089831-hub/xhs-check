"""
CLI 入口测试
使用 typer.testing.CliRunner 测试命令行接口
"""
import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from src.main import app


runner = CliRunner()


class TestCheckCommand:
    def test_check_clean_text(self):
        result = runner.invoke(app, ["check", "今天天气真不错"])
        assert result.exit_code == 0

    def test_check_violation_exits_1(self):
        result = runner.invoke(app, ["check", "这是顶级产品"])
        assert result.exit_code == 1

    def test_check_file(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("今天天气不错", encoding="utf-8")
        result = runner.invoke(app, ["check", "--file", str(f)])
        assert result.exit_code == 0

    def test_check_file_with_violation(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("这是最好的顶级产品", encoding="utf-8")
        result = runner.invoke(app, ["check", "--file", str(f)])
        assert result.exit_code == 1

    def test_check_nonexistent_file_exits_1(self, tmp_path):
        result = runner.invoke(app, ["check", "--file", str(tmp_path / "nope.txt")])
        assert result.exit_code == 1

    def test_check_json_output(self, tmp_path):
        out = tmp_path / "result.json"
        runner.invoke(app, ["check", "--json", str(out), "顶级产品"])
        assert out.exists()
        data = json.loads(out.read_text(encoding="utf-8"))
        assert "matches" in data
        assert "risk_level" in data

    def test_check_no_context_flag(self):
        result = runner.invoke(app, ["check", "--no-context", "顶级产品"])
        assert result.exit_code == 1

    def test_check_whitespace_text(self):
        result = runner.invoke(app, ["check", "   "])
        assert result.exit_code == 0


class TestWordsCommand:
    def test_words_list(self):
        result = runner.invoke(app, ["words", "list"])
        assert result.exit_code == 0

    def test_words_add_and_remove(self, tmp_path, monkeypatch):
        """通过 monkeypatch 隔离真实词库"""
        import json
        from src.detector import WordLibrary
        data = {
            "version": "2.0.0",
            "total": 0,
            "alternatives": {},
            "categories": {},
        }
        p = tmp_path / "words.json"
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        # patch WordLibrary.DEFAULT_PATH
        monkeypatch.setattr(WordLibrary, "DEFAULT_PATH", p)
        result = runner.invoke(app, ["words", "add", "测试词", "--category", "自定义"])
        assert result.exit_code == 0
        result2 = runner.invoke(app, ["words", "remove", "测试词"])
        assert result2.exit_code == 0

    def test_words_add_no_word_exits_1(self):
        result = runner.invoke(app, ["words", "add"])
        assert result.exit_code == 1

    def test_words_remove_no_word_exits_1(self):
        result = runner.invoke(app, ["words", "remove"])
        assert result.exit_code == 1

    def test_words_unknown_action_exits_1(self):
        result = runner.invoke(app, ["words", "unknown_action"])
        assert result.exit_code == 1


class TestInfoCommand:
    def test_info_shows_categories(self):
        result = runner.invoke(app, ["info"])
        assert result.exit_code == 0


class TestBatchCommand:
    def test_batch_clean_files(self, tmp_path):
        f1 = tmp_path / "a.txt"
        f2 = tmp_path / "b.txt"
        f1.write_text("今天天气不错", encoding="utf-8")
        f2.write_text("推荐好物", encoding="utf-8")
        result = runner.invoke(app, ["batch", str(tmp_path / "*.txt")])
        assert result.exit_code == 0

    def test_batch_no_files_exits_1(self, tmp_path):
        result = runner.invoke(app, ["batch", str(tmp_path / "*.nonexistent")])
        assert result.exit_code == 1

    def test_batch_with_violations_exits_1(self, tmp_path):
        f = tmp_path / "violation.txt"
        f.write_text("顶级产品最好", encoding="utf-8")
        result = runner.invoke(app, ["batch", str(tmp_path / "*.txt")])
        assert result.exit_code == 1
