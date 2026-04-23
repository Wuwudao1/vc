import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Dict, List

from feedback_store import FeedbackStore


class ContentFilter:
    def __init__(self) -> None:
        self.authoritative_handles = {
            "openai",
            "anthropicai",
            "nvidia",
            "amd",
            "tsmc",
            "bostondynamics",
            "tesla_ai",
            "andrejkarpathy",
            "sequoiacap",
            "a16z",
            "ycombinator",
            "ai interconnect",
            "the fund-ai-mentals",
            "stock alpha",
        }
        self.topic_keywords = {
            "AI": {
                "ai",
                "llm",
                "gpt",
                "model",
                "agent",
                "inference",
                "training",
                "大模型",
                "人工智能",
            },
            "半导体": {
                "chip",
                "semiconductor",
                "gpu",
                "cpu",
                "foundry",
                "hbm",
                "wafer",
                "半导体",
                "芯片",
            },
            "机器人": {
                "robot",
                "robotics",
                "autonomous",
                "humanoid",
                "manipulation",
                "factory",
                "机器人",
                "具身智能",
            },
        }
        self.noise_keywords = {
            "giveaway",
            "sponsored",
            "discount",
            "promo",
            "buy now",
            "telegram",
            "link in bio",
            "subscribe now",
            "viral",
        }
        self.feedback_store = FeedbackStore()

    def _parse_time(self, value: str) -> datetime:
        normalized = value.replace("Z", "+00:00")
        return datetime.fromisoformat(normalized)

    def _engagement_score(self, item: Dict) -> int:
        metrics = item.get("metrics", {})
        return sum(int(value) for value in metrics.values() if isinstance(value, int))

    def _contains_cjk(self, text: str) -> bool:
        return bool(re.search(r"[\u4e00-\u9fff]", text))

    def _topic_scores(self, text: str) -> Dict[str, int]:
        lowered = text.lower()
        return {
            topic: sum(1 for keyword in keywords if keyword.lower() in lowered)
            for topic, keywords in self.topic_keywords.items()
        }

    def _classify_topic(self, item: Dict) -> str:
        text = f"{item.get('title', '')}\n{item.get('text', '')}"
        scores = self._topic_scores(text)
        topic, score = max(scores.items(), key=lambda pair: pair[1])
        return topic if score > 0 else "Other"

    def _looks_like_garbage(self, item: Dict) -> bool:
        title = item.get("title", "")
        text = item.get("text", "")
        merged = f"{title}\n{text}".lower()

        if any(keyword in merged for keyword in self.noise_keywords):
            return True
        if merged.count("#") >= 6:
            return True
        if text.count("http") >= 3:
            return True
        if len(title) < 8:
            return True
        if len(re.findall(r"[^\w\s\u4e00-\u9fff]", title)) > 18:
            return True
        return False

    def _quality_adjustment(self, item: Dict) -> int:
        adjustment = 0
        extra = item.get("extra", {})
        title = item.get("title", "")
        text = item.get("text", "")

        if extra.get("channel_whitelisted"):
            adjustment += 12
        if extra.get("content_language") == "zh":
            adjustment += 8
        if self._contains_cjk(f"{title}\n{text}"):
            adjustment += 8
        if "shorts" in title.lower() or "#shorts" in text.lower():
            adjustment -= 12
        if len(text.split()) < 20 and not self._contains_cjk(text):
            adjustment -= 10
        if text.count("http") >= 2:
            adjustment -= 8
        return adjustment

    def _preference_adjustment(self, item: Dict) -> int:
        preferences = self.feedback_store.build_preferences()
        adjustment = 0

        platform = item.get("platform")
        if platform:
            adjustment += preferences["platform"].get(platform, 0) * 5

        topic = item.get("topic")
        if topic:
            adjustment += preferences["topic"].get(topic, 0) * 6

        handle = item.get("author_handle", "").lower()
        if handle:
            adjustment += preferences["author_handle"].get(handle, 0) * 8

        text_blob = f"{item.get('title', '')} {item.get('text', '')}".lower()
        for keyword, delta in preferences["keyword"].items():
            if keyword in text_blob:
                adjustment += delta * 2

        return adjustment

    def filter_content(self, content_list: List[Dict], *, max_age_days: int = 7) -> List[Dict]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
        dedupe_seen = set()
        filtered: List[Dict] = []

        for item in content_list:
            text_blob = f"{item.get('title', '')}\n{item.get('text', '')}".strip()
            if not text_blob:
                continue
            if self._looks_like_garbage(item):
                continue

            published_at = self._parse_time(item["published_at"])
            if published_at.tzinfo is None:
                published_at = published_at.replace(tzinfo=timezone.utc)
            if published_at < cutoff:
                continue

            signature = " ".join(text_blob.lower().split())[:240]
            dedupe_key = (item.get("platform"), signature)
            if dedupe_key in dedupe_seen:
                continue
            dedupe_seen.add(dedupe_key)

            engagement = self._engagement_score(item)
            item["topic"] = self._classify_topic(item)
            topic_scores = self._topic_scores(text_blob)
            relevance = max(topic_scores.values())
            if relevance == 0:
                continue

            handle = item.get("author_handle", "").lower()
            authoritative_bonus = 24 if handle in self.authoritative_handles else 0
            freshness_bonus = max(0, 12 - (datetime.now(timezone.utc) - published_at).days * 2)
            engagement_bonus = min(engagement // 150, 20)
            score = authoritative_bonus + relevance * 12 + freshness_bonus + engagement_bonus
            score += self._quality_adjustment(item)
            score += self._preference_adjustment(item)

            if score < 20:
                continue

            item["score"] = score
            item["engagement_total"] = engagement
            filtered.append(item)

        filtered.sort(key=lambda item: (item.get("score", 0), item.get("engagement_total", 0)), reverse=True)
        return filtered

    def derive_signals(self, filtered_content: List[Dict]) -> List[str]:
        if not filtered_content:
            return []

        topic_counter = Counter(item.get("topic", "Other") for item in filtered_content)
        platform_counter = Counter(item.get("platform", "unknown") for item in filtered_content)
        chinese_counter = sum(1 for item in filtered_content if item.get("extra", {}).get("content_language") == "zh")

        signals = []
        top_topic, top_topic_count = topic_counter.most_common(1)[0]
        signals.append(f"{top_topic} is the densest stream today with {top_topic_count} high-signal items.")

        top_platform, top_platform_count = platform_counter.most_common(1)[0]
        signals.append(f"{top_platform.upper()} contributed the most candidates today with {top_platform_count} items.")

        if chinese_counter:
            signals.append(f"{chinese_counter} shortlisted items are already Chinese-language, which improves mobile readability.")

        high_engagement = [item for item in filtered_content if item.get("engagement_total", 0) >= 1000]
        if high_engagement:
            signals.append(
                f"{len(high_engagement)} items crossed the 1,000-engagement threshold, suggesting unusually strong market attention."
            )

        return signals
