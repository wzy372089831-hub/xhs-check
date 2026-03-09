"""
检测报告渲染模块
使用 Rich 提供彩色终端输出
"""

from .detector import DetectionResult, Match

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.text import Text
    from rich import box
    HAS_RICH = True
except ImportError:
    HAS_RICH = False

# 全局 console
console = Console() if HAS_RICH else None

SEVERITY_COLORS = {
    "critical": "bold red",
    "high": "red",
    "medium": "yellow",
    "low": "cyan",
}

SEVERITY_ICONS = {
    "critical": "🚨",
    "high": "🔴",
    "medium": "🟡",
    "low": "🟢",
}

RISK_MESSAGES = {
    "safe": ("✅ 检测通过", "green", "未发现违禁词，内容安全！"),
    "low": ("⚠️  低风险", "cyan", "发现少量提示性词汇，建议关注。"),
    "medium": ("⚠️  中等风险", "yellow", "发现中危词汇，建议修改后发布。"),
    "high": ("🔴 高风险", "red", "发现高危违禁词，请修改后再发布！"),
    "critical": ("🚨 严重风险", "bold red", "发现严重违规词汇，发布前必须处理！"),
}


def _plain_print(result: DetectionResult, show_context: bool = True):
    """无 Rich 时的纯文本输出"""
    print(f"\n=== 违禁词检测报告 ===")
    print(f"文本长度: {result.total_words} 字符")
    print(f"检测耗时: {result.elapsed_ms:.1f} ms")

    if result.is_clean:
        print("\n✅ 检测通过，未发现违禁词！")
        return

    print(f"\n发现 {len(result.matches)} 处违禁词（{len(result.unique_words)} 个唯一词）：\n")
    for i, m in enumerate(result.matches, 1):
        print(f"  {i}. [{m.category}] 「{m.word}」 {m.position_desc} ({m.severity_label})")

    print("\n--- 分类统计 ---")
    for cat, ms in result.by_category.items():
        words = ", ".join(set(m.word for m in ms))
        print(f"  {cat}: {words}")


def print_report(result: DetectionResult, show_context: bool = True):
    """打印彩色检测报告"""
    if not HAS_RICH:
        _plain_print(result, show_context)
        return

    risk = result.risk_level
    title_text, title_color, risk_msg = RISK_MESSAGES[risk]

    # 头部信息
    header = Text()
    header.append(f"文本长度: {result.total_words} 字符  ", style="dim")
    header.append(f"检测耗时: {result.elapsed_ms:.1f} ms", style="dim")

    if result.is_clean:
        console.print(Panel(
            f"[green]{risk_msg}[/green]",
            title=f"[green]{title_text}[/green]",
            border_style="green"
        ))
        console.print(header)
        return

    # 风险摘要
    console.print(Panel(
        f"[{title_color}]{risk_msg}[/{title_color}]\n"
        f"发现 [bold]{len(result.matches)}[/bold] 处匹配，"
        f"共 [bold]{len(result.unique_words)}[/bold] 个唯一词",
        title=f"[{title_color}]{title_text}[/{title_color}]",
        border_style=title_color.replace("bold ", "")
    ))
    console.print(header)
    console.print()

    # 违禁词列表表格
    has_alternatives = any(m.alternatives for m in result.matches)
    table = Table(
        title="违禁词明细",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold",
    )
    table.add_column("#", style="dim", width=4)
    table.add_column("违禁词", style="bold")
    table.add_column("分类", style="cyan")
    table.add_column("风险等级", justify="center")
    table.add_column("位置", style="dim")
    if has_alternatives:
        table.add_column("建议替换", style="green")

    for i, m in enumerate(result.matches, 1):
        icon = SEVERITY_ICONS.get(m.severity, "")
        color = SEVERITY_COLORS.get(m.severity, "white")
        row = [
            str(i),
            f"[{color}]{m.word}[/{color}]",
            m.category,
            f"{icon} {m.severity_label}",
            m.position_desc,
        ]
        if has_alternatives:
            row.append("、".join(m.alternatives[:3]) if m.alternatives else "-")
        table.add_row(*row)

    console.print(table)

    # 分类统计
    if len(result.by_category) > 1:
        console.print()
        cat_table = Table(title="分类汇总", box=box.SIMPLE)
        cat_table.add_column("分类", style="cyan")
        cat_table.add_column("词数", justify="right")
        cat_table.add_column("词汇", style="dim")
        for cat, ms in result.by_category.items():
            unique = list(dict.fromkeys(m.word for m in ms))
            cat_table.add_row(cat, str(len(ms)), "、".join(unique[:5]) + ("..." if len(unique) > 5 else ""))
        console.print(cat_table)

    # 高亮原文（仅前 300 字）
    if show_context and result.text:
        console.print()
        _print_highlighted_text(result)


def _print_highlighted_text(result: DetectionResult):
    """在原文中高亮显示违禁词"""
    text = result.text
    PREVIEW_LEN = 300
    truncated = len(text) > PREVIEW_LEN
    display_text = text[:PREVIEW_LEN]

    rich_text = Text()
    last_end = 0
    # 只处理在预览范围内的匹配
    visible_matches = [m for m in result.matches if m.start < PREVIEW_LEN]

    for m in visible_matches:
        if m.end <= last_end:
            continue  # 完全被前一个词覆盖，跳过
        # 正常文字
        start = max(m.start, last_end)
        if start > last_end:
            rich_text.append(display_text[last_end:start])
        # 违禁词高亮（只高亮未被覆盖的部分）
        end = min(m.end, PREVIEW_LEN)
        color = SEVERITY_COLORS.get(m.severity, "red")
        rich_text.append(display_text[start:end], style=f"bold {color} on white")
        last_end = end

    if last_end < len(display_text):
        rich_text.append(display_text[last_end:])

    if truncated:
        rich_text.append(f"\n... (仅显示前 {PREVIEW_LEN} 字)", style="dim")

    console.print(Panel(rich_text, title="原文高亮（违禁词已标红）", border_style="dim"))
