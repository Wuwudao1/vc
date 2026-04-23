import argparse
import hashlib
import json
import os
from typing import Dict, List

from content_filter import ContentFilter
from data_collector import MultiPlatformCollector
from feedback_store import FeedbackStore
from feishu_pusher import FeishuPusher
from report_generator import ReportGenerator
from scheduler_service import SchedulerService
from summary_generator import SummaryGenerator


class VCAggregatorAgent:
    def __init__(self) -> None:
        self.collector = MultiPlatformCollector()
        self.filter = ContentFilter()
        self.summary_generator = SummaryGenerator()
        self.report_generator = ReportGenerator()
        self.feedback_store = FeedbackStore()
        self.feishu_pusher = FeishuPusher()
        self.project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.state_dir = os.path.join(self.project_root, "data")
        os.makedirs(self.state_dir, exist_ok=True)
        self.latest_items_path = os.path.join(self.state_dir, "latest_items.json")

    def _feedback_id(self, item: Dict) -> str:
        raw = f"{item.get('platform')}|{item.get('id')}|{item.get('url')}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest()[:10]

    def _persist_latest_items(self, items: List[Dict]) -> None:
        with open(self.latest_items_path, "w", encoding="utf-8") as handle:
            json.dump(items, handle, ensure_ascii=False, indent=2)

    def _load_latest_items(self) -> List[Dict]:
        if not os.path.exists(self.latest_items_path):
            return []
        with open(self.latest_items_path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def run(self) -> str:
        print("Starting VC aggregation pipeline...")

        collection_result = self.collector.collect_all()
        print(f"Collected {len(collection_result.items)} raw items.")

        filtered = self.filter.filter_content(collection_result.items)
        print(f"Retained {len(filtered)} high-signal items after filtering.")

        for item in filtered:
            item["feedback_id"] = self._feedback_id(item)

        summarized = self.summary_generator.batch_generate_summaries(filtered)
        self._persist_latest_items(summarized)

        report = self.report_generator.generate_report(
            summarized,
            warnings=collection_result.warnings,
            errors=collection_result.errors,
        )
        filepath = self.report_generator.save_report(report)

        signals = self.filter.derive_signals(summarized)

        if self.feishu_pusher.is_enabled():
            self.feishu_pusher.push_report(
                report_title="VC 信息聚合日报",
                content_list=summarized,
                report_path=filepath,
                signals=signals,
            )
            print("Pushed report to Feishu.")

        print(f"Saved report to {filepath}")
        return filepath

    def submit_feedback(self, feedback_id: str, label: str) -> None:
        latest_items = self._load_latest_items()
        matched = next((item for item in latest_items if item.get("feedback_id") == feedback_id), None)
        if not matched:
            raise ValueError(f"feedback_id '{feedback_id}' not found in latest_items.json")
        self.feedback_store.record_feedback(item=matched, label=label)
        print(f"Recorded feedback: {label} for {feedback_id}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="VC information aggregation agent")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("run", help="run the pipeline once")
    subparsers.add_parser("serve", help="run the pipeline continuously")

    feedback_parser = subparsers.add_parser("feedback", help="record useful / not interested feedback")
    feedback_parser.add_argument("label", choices=["useful", "not_interested"])
    feedback_parser.add_argument("feedback_id")

    return parser


if __name__ == "__main__":
    parser = build_parser()
    args = parser.parse_args()
    agent = VCAggregatorAgent()

    if args.command in {None, "run"}:
        agent.run()
    elif args.command == "serve":
        SchedulerService(agent).run_forever()
    elif args.command == "feedback":
        agent.submit_feedback(args.feedback_id, args.label)
