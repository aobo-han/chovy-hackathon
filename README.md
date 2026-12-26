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
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com/v1` | API 地址（代码内配置） |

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
| API 调用失败 / 超时 | 前端自动降级到本地模拟辩论 |
| 产品数据不足 | 使用内置 4 个默认美妆产品 |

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
