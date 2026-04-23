import json
import os
from collections import Counter, defaultdict
from datetime import datetime
from typing import Dict, List


class FeedbackStore:
    def __init__(self, data_dir: str = "data") -> None:
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.data_dir = os.path.join(project_root, data_dir)
        os.makedirs(self.data_dir, exist_ok=True)
        self.feedback_path = os.path.join(self.data_dir, "feedback.json")

    def _load(self) -> List[Dict]:
        if not os.path.exists(self.feedback_path):
            return []
        with open(self.feedback_path, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def _save(self, records: List[Dict]) -> None:
        with open(self.feedback_path, "w", encoding="utf-8") as handle:
            json.dump(records, handle, ensure_ascii=False, indent=2)

    def record_feedback(self, *, item: Dict, label: str) -> None:
        if label not in {"useful", "not_interested"}:
            raise ValueError("label must be 'useful' or 'not_interested'")

        records = self._load()
        records.append(
            {
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "label": label,
                "item_id": item.get("id"),
                "platform": item.get("platform"),
                "topic": item.get("topic"),
                "author_handle": item.get("author_handle"),
                "title": item.get("title"),
                "url": item.get("url"),
                "keywords": self.extract_keywords(item),
            }
        )
        self._save(records)

    def extract_keywords(self, item: Dict) -> List[str]:
        text = f"{item.get('title', '')} {item.get('text', '')}".lower()
        tokens = []
        for raw in text.replace("/", " ").replace("-", " ").split():
            token = "".join(ch for ch in raw if ch.isalnum())
            if len(token) >= 4:
                tokens.append(token)
        counts = Counter(tokens)
        return [token for token, _ in counts.most_common(8)]

    def build_preferences(self) -> Dict[str, Dict[str, int]]:
        records = self._load()
        preferences = {
            "platform": defaultdict(int),
            "topic": defaultdict(int),
            "author_handle": defaultdict(int),
            "keyword": defaultdict(int),
        }

        for record in records:
            delta = 1 if record["label"] == "useful" else -1
            if record.get("platform"):
                preferences["platform"][record["platform"]] += delta
            if record.get("topic"):
                preferences["topic"][record["topic"]] += delta
            if record.get("author_handle"):
                preferences["author_handle"][record["author_handle"].lower()] += delta
            for keyword in record.get("keywords", []):
                preferences["keyword"][keyword] += delta

        return {
            bucket: dict(values)
            for bucket, values in preferences.items()
        }
