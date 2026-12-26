# Chovy - 从种草到决策

> Hackathon 美妆选品原型。选择一个示例视频，看 4 个候选产品在群聊中辩论，最终决出冠军。

## 简介

Chovy 用内置视频和商品演示「微信群聊辩论」。输入链接只会随机选择一个示例，系统不会抓取或解析真实视频。照片仅用于预览，面部画像来自可调整的随机模板。系统按品类与画像筛选候选产品，没有画像时随机抽选并生成演示分数。辩论可接入 DeepSeek，也可直接使用本地模拟。

**核心特点：**

- **LLM 驱动辩论** — 产品们自己发言、互相反驳，像真人微信群聊
- **用户默认旁观** — 不需要操作也能跑完全流程
- **可选轻量反馈** — 点赞/踩微调排序，不阻塞流程
- **自然淘汰** — 由 LLM 基于辩论表现 + 用户反馈决定，非硬编码规则
- **SSE 流式输出** — 聊天气泡逐条出现，体验流畅

## 流程概览

```
选择示例 → 调整或跳过画像 → 4 产品入群 → 自动辩论 → 逐步淘汰 → 决赛 → 冠军诞生 → 偏好画像
```

| 阶段 | 说明 |
|------|------|
| 入群 | DM 欢迎，4 个产品各自自我介绍 |
| 辩论 | 每轮 4 个产品各发 1-2 句，互相辩论，轮末淘汰 1 个 |
| 决赛 | 最后 2 个深度对线 |
| 揭晓 | 宣布冠军，跳转结果页（含偏好画像） |

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

依赖：`flask`、`flask-cors`、`openai`

### 2. 配置 DeepSeek API（可选）

通过环境变量配置，不配置则自动使用内置 fallback 辩论逻辑：

```bash
# Linux / macOS
export DEEPSEEK_API_KEY="sk-xxxxxxxx"
export DEEPSEEK_MODEL="deepseek-chat"          # 默认值，可不设

# Windows PowerShell
$env:DEEPSEEK_API_KEY="sk-xxxxxxxx"
$env:DEEPSEEK_MODEL="deepseek-chat"
```

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `DEEPSEEK_API_KEY` | 无 | DeepSeek API 密钥；未配置时自动使用本地 fallback |
| `DEEPSEEK_MODEL` | `deepseek-chat` | 模型名，自动路由到最新可用模型 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI-compatible Chat Completions 地址，可通过环境变量覆盖 |

也可以连接 MiniMax-M4 等 Chat Completions 兼容服务；保留原有变量名以兼容旧配置：

```powershell
$env:DEEPSEEK_BASE_URL = "http://10.219.177.125:18080/v1"
$env:DEEPSEEK_MODEL = "MiniMax-M4"
# PowerShell 7：不在命令历史中写入密钥。
$env:DEEPSEEK_API_KEY = Read-Host "API key" -MaskInput
```

模型客户端每次网络操作超时为 30 秒，关闭 SDK 自动重试。请求不设置较小的
`max_tokens`，避免推理模型在输出正文前耗尽预算；这不是全局 Token 配额限制。

### 3. 启动服务

```bash
python server.py
```

服务默认运行在 `http://localhost:5000`。

### 4. 打开浏览器

访问 `http://localhost:5000`，点击示例视频，再选「跳过，直接选品」。无需链接、照片或 API Key。

离线验证：`python -m unittest discover -s tests -v`。测试会检查匹配分数只出现在本次选品响应中，不会写回商品库或出现在其他会话的对战与结果中。

## 项目结构

```
Chovy/
├── server.py              # Flask 后端（API + SSE 流式辩论）
├── index.html             # SPA 入口
├── requirements.txt       # Python 依赖
├── css/
│   └── style.css          # 全局样式（iOS/WeChat 风格）
├── js/
│   ├── app.js             # SPA 编排、全局状态、路由注册
│   ├── router.js          # Hash 路由器
│   ├── storage.js         # localStorage 用户画像管理
│   ├── home.js            # 首页（链接输入 + 历史记录）
│   ├── thinking.js        # AI 分析动画（气泡 + 工具卡片）
│   ├── arena.js           # 辩论群聊（LLM 流式 + 反馈 + 淘汰动画）
│   ├── result.js          # 结果页（冠军展示 + 战报回顾）
│   ├── discover.js        # 发现页
│   └── profile.js         # 个人画像页
└── data/
    ├── videos.json         # 示例视频数据
    ├── battles.json        # 示例商品库（口红、粉底液）
    ├── ai_messages.json    # Thinking 阶段的 AI 对话模板
    └── dm_questions.json   # 旧版 DM 问题（V2 已不使用）
```

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/videos` | 获取示例视频列表 |
| POST | `/api/parse` | 解析视频链接（模拟） |
| POST | `/api/thinking-data` | 获取 AI 分析数据 + 4 个候选产品 |
| POST | `/api/battles` | 获取竞技场选手 |
| POST | `/api/result` | 提交选择，获取冠军详情 |
| **POST** | **`/api/arena/stream`** | **SSE 流式辩论端点（V2 核心）** |

### `/api/arena/stream` 请求体

```json
{
  "contestants": [/* 4 个产品完整数据 */],
  "eliminated_ids": ["b004"],
  "user_signals": [
    {"type": "like", "product_id": "b001", "context": "持久度强"},
    {"type": "dislike", "product_id": "b003", "context": "太贵了"}
  ],
  "phase": "debate",
  "round": 2,
  "history": [
    {"speaker": "dm", "text": "第 1 轮辩论开始"},
    {"speaker": "product_a", "text": "持久度方面我最强"}
  ]
}
```

### SSE 响应格式

每条消息以 `data: ` 前缀，JSON Lines 格式：

```
data: {"speaker":"dm","text":"欢迎来到选品辩论赛！"}
data: {"speaker":"product_a","text":"持久度方面，我8小时不脱色！"}
data: {"speaker":"product_b","text":"滋润才是王道！"}
data: {"type":"eliminate","product_id":"b004","exit_line":"好吧，你们继续 😏"}
data: {"type":"champion","product_id":"b001"}
data: [DONE]
```

服务器现在先验证输入，再选择在线模型或本地降级路径：

- `contestants` 必须包含 2–4 个不重复的产品目录 ID；产品事实从服务器目录读取，
  客户端传入的名称、价格等字段不覆盖目录。
- `phase=debate` 需要 3–4 位未淘汰选手，`phase=finale` 恰好需要 2 位；
  `eliminated_ids` 必须属于本局选手且不重复，`round` 为 1–3。
- 请求体最大 128 KiB；历史最多 80 条、反馈最多 60 条，并限制各文本字段长度。
  无效请求在流开始前返回 HTTP 400。
- 模型的 JSONL 必须符合消息、反馈或本阶段决策的结构。未知/已淘汰选手、
  无效反馈选项和重复决策不会发送给前端。
- 普通对话仍逐条流式显示。淘汰/冠军决定缓冲到模型正常 `stop` 后才发布，
  保证截断、网络异常或后续冲突事件不会提前改变比赛状态。
- 每轮最多 64 条模型事件，单行最多 4,096 字符，公开输出总计最多 32,768 字符；
  不读取或保存 `reasoning_content`。已关闭或取消的响应会关闭上游流。

模型不可用、输出缺失/损坏/截断或请求失败时，服务器发送一个诊断事件，随后
发送完整本地降级轮次，最后发送一次 `[DONE]`：

```text
data: {"type":"fallback","reason":"invalid_model_output"}
```

`reason` 也可能为 `model_unavailable` 或 `model_error`。现有页面忽略该诊断事件，
继续显示后续有效消息。先前已经显示的模型对话可能保留，降级轮次补齐对话和唯一
决策；不会先淘汰一个模型选手后又淘汰一个降级选手。响应和日志不回显上游异常正文。

模型对话、反馈问题/选项、退场词和冠军引用均按纯文本渲染，不解释为 HTML。
静态文件路由只开放 `index.html`、`css/`、`js/` 和页面需要的
`data/ai_messages.json`；服务器源码、`.env`、虚拟环境和测试文件均返回 404。

## 技术栈

| 层 | 技术 |
|----|------|
| 后端 | Python + Flask |
| LLM | DeepSeek V4（通过 OpenAI 兼容 SDK） |
| 前端 | 原生 HTML/CSS/JS SPA |
| 通信 | SSE (Server-Sent Events) |
| 样式 | iOS / WeChat 风格，Material Icons |
| 存储 | localStorage（用户画像） |

## 降级策略

系统设计了完整的 fallback 机制：

| 场景 | 行为 |
|------|------|
| DeepSeek API Key 未配置 | 使用内置 fallback 辩论逻辑 |
| `openai` 包未安装 | 同上，控制台打印警告 |
| API 调用失败 / 超时 | 服务器发送完整本地降级轮次；前端网络失败仍保留本地模拟 |
| 模型输出无效、缺少决策或被截断 | 未发布的模型决策作废，服务器补齐有效降级轮次 |
| 产品数据不足 | 使用内置 4 个默认美妆产品 |

## 验证

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

前端渲染回归测试需要 Node.js 22（无需在线模型或启动服务器）：

```bash
npm ci
npm test
```

测试使用 Flask test client 和模拟模型流，不连接外部模型，也不需要 API Key。
GitHub Actions 对 push/PR 运行同样的测试，覆盖分块 JSONL、流尾决策、截断、未知
选手、重复决策、非法输入、本地降级和取消关闭。独立的 Node/DOM 测试覆盖模型文本
显示与反馈按钮交互，静态路由测试确认源码和配置文件不可访问。真实模型的文字质量及偏好判断
不在这些协议测试的结论范围内。

## 设计参考

- iPhone iOS 状态栏 + 圆角手机壳
- 微信群聊气泡样式
- Material Icons Outlined 图标库
- 绿色主色调 (#07c160)

## 项目背景与边界

- 2026 年 5 月杭州抖音开发者线下 Hackathon 四人团队参赛项目。
- 本仓库保留活动期间的中期原型，用于展示限时产品设计、LLM 接入、SSE 流式交互与团队协作。
- 项目未获奖，不宣称为完整生产产品。
- 示例产品和视频数据仅用于本地演示；请勿据此作出真实消费决策。
- 仓库不包含任何 API 密钥。使用在线模型时必须通过本地环境变量提供自己的密钥。
