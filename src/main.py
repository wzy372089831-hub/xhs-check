"""
小红书违禁词检测工具 - CLI 入口
"""

import sys
import json
from pathlib import Path

try:
    import typer
    from typing import Annotated, Optional
    HAS_TYPER = True
except ImportError:
    HAS_TYPER = False

try:
    from rich.console import Console
    from rich.prompt import Prompt
    console = Console()
    HAS_RICH = True
except ImportError:
    HAS_RICH = False
    console = None

from .detector import Detector, WordLibrary
from .reporter import print_report

# ---- 工具初始化 ----

def _get_detector() -> Detector:
    lib = WordLibrary()
    return Detector(lib)


# ---- Typer CLI ----

if HAS_TYPER:
    app = typer.Typer(
        name="xhs-check",
        help="小红书违禁词检测工具 🔍 - 发布前快速检测违禁词",
        add_completion=False,
    )

    @app.command("check")
    def check_text(
        text: Annotated[Optional[str], typer.Argument(help="要检测的文本（留空进入交互模式）")] = None,
        file: Annotated[Optional[Path], typer.Option("--file", "-f", help="检测指定文件")] = None,
        no_context: Annotated[bool, typer.Option("--no-context", help="不显示原文高亮")] = False,
        output_json: Annotated[Optional[Path], typer.Option("--json", "-j", help="导出 JSON 结果")] = None,
    ):
        """检测文本或文件中的违禁词"""
        detector = _get_detector()

        if file:
            try:
                result = detector.detect_file(file)
            except FileNotFoundError as e:
                _error(str(e))
                raise typer.Exit(1)
        elif text:
            if not text.strip():
                _warn("请输入需要检测的文本")
                raise typer.Exit(0)
            result = detector.detect(text)
        else:
            # 交互模式
            result = _interactive_mode(detector)
            if result is None:
                raise typer.Exit(0)

        print_report(result, show_context=not no_context)

        if output_json:
            _export_json(result, output_json)
            _info(f"结果已导出到：{output_json}")

        # 返回码：有违禁词时返回 1
        if not result.is_clean:
            raise typer.Exit(1)

    @app.command("words")
    def manage_words(
        action: Annotated[str, typer.Argument(help="操作：list / add / remove")] = "list",
        word: Annotated[Optional[str], typer.Argument(help="要添加/删除的词")] = None,
        category: Annotated[str, typer.Option("--category", "-c", help="分类名称")] = "自定义",
        severity: Annotated[str, typer.Option("--severity", "-s", help="严重等级: low/medium/high/critical")] = "medium",
    ):
        """词库管理（查看、添加、删除违禁词）"""
        lib = WordLibrary()

        if action == "list":
            _print_word_list(lib)
        elif action == "add":
            if not word:
                _error("请提供要添加的词")
                raise typer.Exit(1)
            lib.add_word(word, category, severity)
            _info(f"已添加词汇：「{word}」→ [{category}]")
        elif action == "remove":
            if not word:
                _error("请提供要删除的词")
                raise typer.Exit(1)
            if lib.remove_word(word):
                _info(f"已删除词汇：「{word}」")
            else:
                _warn(f"词汇「{word}」不在词库中")
        else:
            _error(f"未知操作：{action}（可用：list / add / remove）")
            raise typer.Exit(1)

    @app.command("info")
    def show_info():
        """显示词库统计信息"""
        lib = WordLibrary()
        if HAS_RICH:
            from rich.table import Table
            from rich import box
            table = Table(title="词库信息", box=box.ROUNDED)
            table.add_column("分类", style="cyan")
            table.add_column("描述", style="dim")
            table.add_column("词数", justify="right")
            table.add_column("严重等级", justify="center")
            for cat_name, cat_data in lib.data.get("categories", {}).items():
                count = len(cat_data.get("words", []))
                table.add_row(
                    cat_name,
                    cat_data.get("description", ""),
                    str(count),
                    cat_data.get("severity", "medium"),
                )
            console.print(table)
            console.print(f"\n[bold]总词条数：{lib.total_count}[/bold]")
        else:
            for cat_name, cat_data in lib.data.get("categories", {}).items():
                count = len(cat_data.get("words", []))
                print(f"  {cat_name}: {count} 词")
            print(f"\n总计：{lib.total_count} 词条")

    @app.command("batch")
    def batch_check(
        pattern: Annotated[str, typer.Argument(help="文件路径或通配符（如 *.txt）")],
        no_context: Annotated[bool, typer.Option("--no-context", help="不显示原文高亮")] = True,
        output_json: Annotated[Optional[Path], typer.Option("--json", "-j", help="导出批量报告")] = None,
    ):
        """批量检测多个文件"""
        import glob as glob_mod
        files = glob_mod.glob(pattern, recursive=True)
        if not files:
            _warn(f"未找到匹配文件：{pattern}")
            raise typer.Exit(1)

        detector = _get_detector()
        all_results = []
        has_violation = False

        for fp in files:
            if HAS_RICH:
                console.rule(f"[cyan]{fp}[/cyan]")
            else:
                print(f"\n--- {fp} ---")
            try:
                result = detector.detect_file(fp)
                print_report(result, show_context=not no_context)
                all_results.append({"file": fp, "matches": len(result.matches), "risk": result.risk_level})
                if not result.is_clean:
                    has_violation = True
            except Exception as e:
                _error(f"处理文件 {fp} 时出错：{e}")

        if output_json:
            output_json.write_text(json.dumps(all_results, ensure_ascii=False, indent=2), encoding="utf-8")
            _info(f"批量报告已导出到：{output_json}")

        if has_violation:
            raise typer.Exit(1)

    def _interactive_mode(detector: Detector):
        if HAS_RICH:
            console.print("[bold cyan]小红书违禁词检测工具[/bold cyan] - 交互模式")
            console.print("粘贴需要检测的文本，然后按 Enter（输入 'q' 退出）\n")
            text = Prompt.ask("请输入文本")
        else:
            print("请输入文本（输入 'q' 退出）：")
            text = input("> ").strip()

        if text.lower() == "q":
            return None
        if not text.strip():
            _warn("请输入需要检测的文本")
            return None
        return detector.detect(text)

    def _print_word_list(lib: WordLibrary):
        if HAS_RICH:
            from rich.table import Table
            from rich import box
            table = Table(title=f"词库（共 {lib.total_count} 条）", box=box.SIMPLE)
            table.add_column("分类", style="cyan")
            table.add_column("词汇", style="dim")
            for cat_name, cat_data in lib.data.get("categories", {}).items():
                words = cat_data.get("words", [])
                preview = "、".join(words[:10]) + (f"... 共{len(words)}个" if len(words) > 10 else f" 共{len(words)}个")
                table.add_row(cat_name, preview)
            console.print(table)
        else:
            print(f"词库（共 {lib.total_count} 条）：")
            for cat_name, cat_data in lib.data.get("categories", {}).items():
                words = cat_data.get("words", [])
                print(f"\n  [{cat_name}] {len(words)} 个")
                print(f"  {', '.join(words[:10])}{'...' if len(words) > 10 else ''}")

    def _info(msg: str):
        if HAS_RICH:
            console.print(f"[green]{msg}[/green]")
        else:
            print(msg)

    def _warn(msg: str):
        if HAS_RICH:
            console.print(f"[yellow]⚠ {msg}[/yellow]")
        else:
            print(f"警告: {msg}")

    def _error(msg: str):
        if HAS_RICH:
            console.print(f"[red]✗ {msg}[/red]")
        else:
            print(f"错误: {msg}", file=sys.stderr)

    def _export_json(result, path: Path):
        data = {
            "total_chars": result.total_words,
            "elapsed_ms": result.elapsed_ms,
            "risk_level": result.risk_level,
            "is_clean": result.is_clean,
            "matches": [
                {
                    "word": m.word,
                    "category": m.category,
                    "severity": m.severity,
                    "start": m.start,
                    "end": m.end,
                }
                for m in result.matches
            ]
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def main():
        app()


# ---- 无 Typer 的轻量入口 ----

else:
    def main():
        import argparse
        parser = argparse.ArgumentParser(description="小红书违禁词检测工具")
        parser.add_argument("text", nargs="?", help="检测文本")
        parser.add_argument("-f", "--file", help="检测文件")
        args = parser.parse_args()

        detector = _get_detector()
        if args.file:
            result = detector.detect_file(args.file)
        elif args.text:
            result = detector.detect(args.text)
        else:
            print("请输入文本：")
            text = input("> ")
            result = detector.detect(text)

        print_report(result)
        sys.exit(1 if not result.is_clean else 0)


if __name__ == "__main__":
    main()
