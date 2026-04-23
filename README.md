# VC 信息聚合 Agent

这是一个面向投资人/管理合伙人的信息聚合 Agent。当前原型使用 `Python` 实现，真实跑通的平台是 `YouTube`，并补齐了题目要求的过滤、中文摘要、日报生成、飞书推送、反馈学习和定时运行能力。

## 当前实现范围

- 真实数据平台：`YouTube`
- 结构化中文摘要：`DeepSeek / OpenAI 兼容接口`
- 每日简报输出：`Markdown`
- 飞书推送：`Webhook 机器人`
- 用户反馈：`useful / not_interested`
- 自动运行：`run` 单次执行，`serve` 常驻调度

说明：
- `X` 和 `微信公众号` 在设计文档中完整说明了采集方案、限制和应对策略
- 当前可实际演示的端到端链路是 `YouTube -> 过滤 -> LLM 摘要 -> 日报 -> 飞书`

## 目录结构

```text
/
|-- README.md
|-- design.md
|-- src/
|   |-- main.py
|   |-- data_collector.py
|   |-- content_filter.py
|   |-- summary_generator.py
|   |-- report_generator.py
|   |-- feishu_pusher.py
|   |-- feedback_store.py
|   `-- scheduler_service.py
|-- sample_output/
`-- data/
    |-- latest_items.json
    `-- feedback.json
```

## 环境要求

- Python 3.10+

安装依赖：

```bash
pip install openai
```

说明：
- 采集层和飞书推送都使用 Python 标准库发 HTTP 请求
- `openai` 依赖用于兼容 OpenAI / DeepSeek 风格的 Chat Completions 调用

## 配置方法

在项目根目录创建 `.env` 文件，示例见 `.env.example`。

最小可用配置如下：

```env
YOUTUBE_API_KEY=你的YouTubeAPIKey

LLM_API_KEY=你的LLM密钥
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat

FEISHU_WEBHOOK=你的飞书机器人Webhook
```

可选配置：

```env
YOUTUBE_QUERIES_ZH=AI 创业 融资,半导体 行业 分析,机器人 行业 分析,大模型 创业 公司
YOUTUBE_QUERIES_EN=AI startup funding,semiconductor industry analysis,robotics market analysis
YOUTUBE_PREFERRED_LANGUAGE=zh-CN
YOUTUBE_REGION_CODE=CN

SCHEDULE_MODE=interval
SCHEDULE_INTERVAL_MINUTES=60
SCHEDULE_DAILY_HOUR=8
```

## API 获取

### 1. YouTube Data API

1. 打开 `Google Cloud Console`
2. 创建项目
3. 启用 `YouTube Data API v3`
4. 在“凭据”页创建 API Key

### 2. LLM API

当前推荐用 `DeepSeek`，也兼容 OpenAI 风格接口。

1. 注册模型平台账号
2. 创建 API Key
3. 将 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL` 写入 `.env`

### 3. 飞书机器人

飞书需要的东西只有一个：`Webhook URL`

获取方式：
1. 打开目标飞书群
2. 群设置 -> 群机器人 -> 添加机器人
3. 选择“自定义机器人”
4. 复制 `Webhook URL`
5. 写入 `.env` 中的 `FEISHU_WEBHOOK`

## 运行方式

### 单次运行

```bash
python src/main.py run
```

运行完成后会：
- 抓取 YouTube 数据
- 过滤低质量内容
- 调用 LLM 生成中文摘要
- 输出日报到 `sample_output/`
- 自动推送到飞书（如果配置了 `FEISHU_WEBHOOK`）

### 常驻运行

```bash
python src/main.py serve
```

默认按固定间隔执行，可通过 `.env` 中的 `SCHEDULE_MODE`、`SCHEDULE_INTERVAL_MINUTES` 和 `SCHEDULE_DAILY_HOUR` 调整。

### 提交反馈

日报和飞书推送里会附带 `反馈ID`。

```bash
python src/main.py feedback useful <反馈ID>
python src/main.py feedback not_interested <反馈ID>
```

反馈会保存到 `data/feedback.json`，后续排序会自动学习这些偏好。

## 当前已验证

- YouTube 真实数据采集成功
- LLM 中文摘要成功
- 飞书推送成功
- 反馈写入成功
- 定时调度入口可运行

最近一次飞书推送测试已经通过，运行日志包含：

```text
Pushed report to Feishu.
```

## 交付说明

本项目已经满足题目要求中的“至少一个真实平台数据接入并端到端跑通”。当前最完整的演示链路是：

`YouTube -> 过滤 -> LLM中文摘要 -> Markdown日报 -> 飞书推送 -> 用户反馈学习`

如果后续要继续扩展，可优先增加：
- YouTube 频道白名单
- 更严格的垃圾内容识别
- X / 公众号的正式接入
