import json
import os
import urllib.request
from typing import Dict, List

from settings import load_local_env


load_local_env()


class FeishuPusher:
    def __init__(self) -> None:
        self.webhook = os.getenv("FEISHU_WEBHOOK", "").strip()
        self.max_preview_items = 12

    def is_enabled(self) -> bool:
        return bool(self.webhook)

    def _resolve_preview_items(self, content_list: List[Dict]) -> List[Dict]:
        if len(content_list) <= self.max_preview_items:
            return content_list
        return content_list[: self.max_preview_items]

    def _build_text(self, report_title: str, content_list: List[Dict], report_path: str, signals: List[str] = None) -> str:
        preview_items = self._resolve_preview_items(content_list)
        preview_count = len(preview_items)
        lines = [
            report_title,
            "",
            f"共筛出 {len(content_list)} 条内容，以下展示前 {preview_count} 条重点相关内容。",
        ]

        for item in preview_items:
            lines.extend(
                [
                    f"- [{item.get('topic')}] {item.get('title')}",
                    f"  平台: {item.get('platform')} | 作者: {item.get('author_name')}",
                    f"  摘要: {item.get('summary')}",
                    f"  反馈ID: {item.get('feedback_id')}",
                    f"  链接: {item.get('url')}",
                ]
            )

        if signals:
            lines.extend(
                [
                    "",
                    "## 横向信号",
                ]
            )
            for sig in signals:
                lines.append(f"- {sig}")

        lines.extend(
            [
                "",
                "反馈格式:",
                "useful <反馈ID>",
                "not_interested <反馈ID>",
            ]
        )
        return "\n".join(lines)

    def push_report(self, *, report_title: str, content_list: List[Dict], report_path: str, signals: List[str] = None) -> None:
        if not self.webhook:
            return

        payload = {
            "msg_type": "text",
            "content": {
                "text": self._build_text(report_title, content_list, report_path, signals)
            },
        }
        request = urllib.request.Request(
            self.webhook,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=30):
            return
