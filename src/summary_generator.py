import json
import os
import re
import urllib.request
from typing import Dict, List

from settings import load_local_env


load_local_env()


class SummaryGenerator:
    def __init__(self) -> None:
        self.api_key = os.getenv("LLM_API_KEY", "").strip()
        self.base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.model = os.getenv("LLM_MODEL", "gpt-4.1-mini").strip()
        self.target_language = os.getenv("SUMMARY_TARGET_LANGUAGE", "zh").strip().lower()

    def _contains_cjk(self, text: str) -> bool:
        return bool(re.search(r"[\u4e00-\u9fff]", text))

    def _clean_text(self, text: str) -> str:
        text = text.replace("\n", " ").strip()
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"#\w+", "", text)
        return text.strip()

    def _basic_chinese_summary(self, content: Dict) -> str:
        title = self._clean_text(content.get("title", ""))
        text = self._clean_text(content.get("text", ""))
        topic = content.get("topic", "其他")
        platform_map = {"youtube": "YouTube", "x": "X", "wechat": "公众号"}
        platform = platform_map.get(content.get("platform"), content.get("platform"))
        author = content.get("author_name", "未知来源")

        if self._contains_cjk(f"{title} {text}"):
            core = text[:110] if text else title[:110]
            return f"这条{platform}内容来自 {author}，主题偏向{topic}。核心信息：{core}"

        fragments = [fragment.strip() for fragment in re.split(r"[.!?]", text) if fragment.strip()]
        core = fragments[0][:120] if fragments else title[:120]
        return f"这条{platform}内容来自 {author}，主题偏向{topic}。核心信息：{core}"

    def _llm_summary(self, content: Dict) -> str:
        prompt = (
            "你是一名VC研究助理。请把输入内容压缩成2句简体中文摘要。"
            "第1句说明发生了什么，第2句说明为什么值得投资人关注。"
            "不要编造原文中没有出现的事实。"
        )
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": prompt},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "platform": content.get("platform"),
                            "topic": content.get("topic"),
                            "title": content.get("title"),
                            "text": content.get("text"),
                            "author": content.get("author_name"),
                            "url": content.get("url"),
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
            "temperature": 0.2,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return payload["choices"][0]["message"]["content"].strip()

    def generate_summary(self, content: Dict) -> Dict:
        try:
            if self.api_key:
                content["summary"] = self._llm_summary(content)
                content["summary_method"] = "llm_zh"
            else:
                content["summary"] = self._basic_chinese_summary(content)
                content["summary_method"] = "rule_based_zh"
        except Exception as exc:
            content["summary"] = self._basic_chinese_summary(content)
            content["summary_method"] = f"rule_based_zh_fallback_after_error: {exc}"
        return content

    def batch_generate_summaries(self, content_list: List[Dict]) -> List[Dict]:
        return [self.generate_summary(item) for item in content_list]
