import os
from datetime import datetime
from typing import Dict, List

from content_filter import ContentFilter


class ReportGenerator:
    def __init__(self) -> None:
        self.output_dir = "sample_output"
        os.makedirs(self.output_dir, exist_ok=True)
        self.filter = ContentFilter()

    def generate_report(
        self,
        content_list: List[Dict],
        *,
        warnings: List[str] = None,
        errors: List[str] = None,
    ) -> str:
        warnings = warnings or []
        errors = errors or []

        date_str = datetime.now().strftime("%Y-%m-%d")
        read_min = min(max(len(content_list) // 3, 3), 5)
        signals = self.filter.derive_signals(content_list)

        lines = [
            "# VC 信息聚合日报",
            "",
            f"**日期**：{date_str}",
            f"**阅读时长**：约 {read_min} 分钟",
            f"**有效条目数**：{len(content_list)}",
            "",
            "## 手机速览",
            "",
        ]

        for item in content_list[:5]:
            lines.append(
                f"- {item.get('topic', '其他')} | {item.get('title', '')[:60]} | {item.get('platform', '')}"
            )

        lines.append("")
        lines.append("## 今日重点")
        lines.append("")

        grouped = {}
        for item in content_list:
            topic = item.get("topic", "其他")
            grouped.setdefault(topic, []).append(item)

        for topic, items in grouped.items():
            lines.append(f"### {topic}")
            lines.append("")
            for item in items:
                title = item.get("title", "无标题")
                author = item.get("author_name", "Unknown")
                platform = item.get("platform", "")
                summary = item.get("summary", "无摘要")
                fid = item.get("feedback_id", "")
                url = item.get("url", "")

                lines.append(f"**{title}**")
                lines.append(f"- 平台：{platform} | 作者：{author}")
                lines.append(f"- 摘要：{summary}")
                lines.append(f"- 反馈ID：`{fid}`")
                lines.append(f"- 操作：`useful {fid}` / `not_interested {fid}`")
                lines.append(f"- 链接：{url}")
                lines.append("")

        if signals:
            lines.append("## 横向信号")
            lines.append("")
            for sig in signals:
                lines.append(f"- {sig}")
            lines.append("")

        if warnings or errors:
            lines.append("## 运行状态")
            lines.append("")
            for w in warnings:
                lines.append(f"- ⚠️ {w}")
            for e in errors:
                lines.append(f"- ❌ {e}")
            lines.append("")

        lines.append("## 备注")
        lines.append("")
        lines.append("- 本报告只使用运行时实际采集到的内容，不写入任何虚拟新闻、虚拟链接或固定模板结论。")
        lines.append("- 用户反馈会写入本地 `data/feedback.json`，并在后续排序中影响平台、主题、作者与关键词权重。")
        lines.append("- 配置 `FEISHU_WEBHOOK` 后，系统会把简报自动推送到飞书机器人。")

        return "\n".join(lines)

    def save_report(self, markdown: str) -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"daily_report_{timestamp}.md"
        filepath = os.path.join(self.output_dir, filename)
        with open(filepath, "w", encoding="utf-8") as handle:
            handle.write(markdown)
        return filepath