import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from settings import load_local_env


load_local_env()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _read_json(url: str, headers: Optional[Dict[str, str]] = None) -> Dict:
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


@dataclass
class CollectionResult:
    items: List[Dict] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


class BaseCollector:
    platform = "unknown"

    def collect(self) -> CollectionResult:
        raise NotImplementedError

    def _normalize_item(
        self,
        *,
        item_id: str,
        title: str,
        text: str,
        url: str,
        author_name: str,
        author_handle: str,
        published_at: str,
        metrics: Optional[Dict[str, int]] = None,
        extra: Optional[Dict] = None,
    ) -> Dict:
        return {
            "id": item_id,
            "platform": self.platform,
            "title": title.strip(),
            "text": text.strip(),
            "url": url,
            "author_name": author_name.strip(),
            "author_handle": author_handle.strip(),
            "published_at": published_at,
            "collected_at": _utc_now_iso(),
            "metrics": metrics or {},
            "extra": extra or {},
        }


class YouTubeCollector(BaseCollector):
    platform = "youtube"
    api_base = "https://www.googleapis.com/youtube/v3"

    def __init__(self) -> None:
        self.api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
        self.max_results = int(os.getenv("YOUTUBE_MAX_RESULTS", "8"))
        self.zh_queries = self._parse_csv(
            os.getenv(
                "YOUTUBE_QUERIES_ZH",
                "AI 创业 融资,半导体 行业 分析,机器人 行业 分析,大模型 创业 公司",
            )
        )
        self.en_queries = self._parse_csv(
            os.getenv(
                "YOUTUBE_QUERIES_EN",
                "AI startup funding,semiconductor industry analysis,robotics market analysis",
            )
        )
        self.channel_whitelist = {
            item.lower()
            for item in self._parse_csv(
                os.getenv(
                    "YOUTUBE_CHANNEL_WHITELIST",
                    "AI InterConnect,The Fund-AI-Mentals,TechTalk by Ravindra,Stock Alpha",
                )
            )
        }
        self.preferred_language = os.getenv("YOUTUBE_PREFERRED_LANGUAGE", "zh-CN").strip()
        self.region_code = os.getenv("YOUTUBE_REGION_CODE", "CN").strip()
        self.published_after = os.getenv("YOUTUBE_PUBLISHED_AFTER", "2026-01-01T00:00:00Z").strip()

    def _parse_csv(self, raw: str) -> List[str]:
        return [item.strip() for item in raw.split(",") if item.strip()]

    def _contains_cjk(self, text: str) -> bool:
        return bool(re.search(r"[\u4e00-\u9fff]", text))

    def _is_garbage_candidate(self, title: str, description: str, channel_title: str) -> bool:
        lowered = f"{title} {description} {channel_title}".lower()
        noise_markers = {
            "#shorts",
            "youtubeshorts",
            "viral",
            "giveaway",
            "promo",
            "discount",
            "follow me",
            "subscribe now",
            "link in bio",
        }
        if any(marker in lowered for marker in noise_markers):
            return True
        if title.count("#") >= 4:
            return True
        if description.count("http") >= 3:
            return True
        if len(re.findall(r"[^\w\s]", title)) > 15:
            return True
        return False

    def _search_once(self, *, query: str, language: str) -> List[str]:
        search_params = {
            "key": self.api_key,
            "part": "snippet",
            "type": "video",
            "order": "date",
            "q": query,
            "maxResults": str(min(max(self.max_results, 1), 50)),
            "publishedAfter": self.published_after,
            "relevanceLanguage": language,
            "regionCode": self.region_code,
        }
        search_url = f"{self.api_base}/search?{urllib.parse.urlencode(search_params)}"
        search_payload = _read_json(search_url)
        return [
            item["id"]["videoId"]
            for item in search_payload.get("items", [])
            if item.get("id", {}).get("videoId")
        ]

    def collect(self) -> CollectionResult:
        result = CollectionResult()
        if not self.api_key:
            result.warnings.append("YouTube collector skipped: missing YOUTUBE_API_KEY.")
            return result

        seen_video_ids = set()
        search_plan = [(query, self.preferred_language) for query in self.zh_queries]
        search_plan.extend((query, "en") for query in self.en_queries)

        for query, language in search_plan:
            try:
                video_ids = self._search_once(query=query, language=language)
                video_ids = [video_id for video_id in video_ids if video_id not in seen_video_ids]
                seen_video_ids.update(video_ids)
                if not video_ids:
                    continue

                video_params = {
                    "key": self.api_key,
                    "part": "snippet,statistics,contentDetails",
                    "id": ",".join(video_ids),
                }
                video_url = f"{self.api_base}/videos?{urllib.parse.urlencode(video_params)}"
                video_payload = _read_json(video_url)

                for item in video_payload.get("items", []):
                    snippet = item.get("snippet", {})
                    statistics = item.get("statistics", {})
                    description = snippet.get("description", "") or snippet.get("title", "")
                    title = snippet.get("title", "")
                    channel_title = snippet.get("channelTitle", "Unknown")

                    if self._is_garbage_candidate(title, description, channel_title):
                        continue

                    language_hint = "zh" if self._contains_cjk(f"{title}\n{description}") else "en"
                    channel_bonus = channel_title.lower() in self.channel_whitelist
                    result.items.append(
                        self._normalize_item(
                            item_id=item["id"],
                            title=title,
                            text=description,
                            url=f"https://www.youtube.com/watch?v={item['id']}",
                            author_name=channel_title,
                            author_handle=channel_title,
                            published_at=snippet.get("publishedAt", _utc_now_iso()),
                            metrics={
                                "view_count": int(statistics.get("viewCount", 0)),
                                "like_count": int(statistics.get("likeCount", 0)),
                                "comment_count": int(statistics.get("commentCount", 0)),
                            },
                            extra={
                                "query": query,
                                "search_language": language,
                                "content_language": language_hint,
                                "channel_whitelisted": channel_bonus,
                            },
                        )
                    )
            except urllib.error.HTTPError as exc:
                result.errors.append(f"YouTube collector failed for query '{query}' with HTTP {exc.code}.")
            except Exception as exc:
                result.errors.append(f"YouTube collector failed for query '{query}': {exc}")

        return result


class MultiPlatformCollector:
    def __init__(self) -> None:
        self.collectors = [YouTubeCollector()]

    def collect_all(self) -> CollectionResult:
        final_result = CollectionResult()
        dedupe_keys = set()
        for collector in self.collectors:
            partial = collector.collect()
            final_result.warnings.extend(partial.warnings)
            final_result.errors.extend(partial.errors)
            for item in partial.items:
                key = (item["platform"], item["url"])
                if key in dedupe_keys:
                    continue
                dedupe_keys.add(key)
                final_result.items.append(item)
        return final_result


if __name__ == "__main__":
    collection = MultiPlatformCollector().collect_all()
    print(json.dumps(collection.items, ensure_ascii=False, indent=2))
    print("warnings:", collection.warnings)
    print("errors:", collection.errors)