# LLM-Agent-Enhanced AIoT Smart Shopping Cart

面向课程设计 / IoT 演示的智能购物车原型：FastAPI 后端 + 规则/Ollama 双模式 Agent + ESP32（Wokwi）设备联动。

- **开箱即用**：默认 `rule` 模式，无需 API Key、无需本地大模型
- **可升级**：通过环境变量切换到本地 **Ollama（推荐 `qwen3:1.7b`）** 做自然语言意图解析
- **设备友好**：RFID 只上传 UID；Agent 回复可通过第二块 LCD 轮询显示

---

## 目录

- [系统架构](#系统架构)
- [功能一览](#功能一览)
- [项目结构](#项目结构)
- [快速开始](#快速开始)
- [Agent 模式](#agent-模式)
- [API 参考](#api-参考)
- [自然语言示例](#自然语言示例)
- [店内地图与路径规划](#店内地图与路径规划)
- [商品与 RFID](#商品与-rfid)
- [ESP32 / Wokwi 联调](#esp32--wokwi-联调)
- [测试与调试](#测试与调试)
- [常见问题](#常见问题)
- [后续扩展](#后续扩展)

---

## 系统架构

```text
用户自然语言 / 设备按钮 / RFID
        │
        ▼
┌───────────────────┐     ┌─────────────────────┐
│  POST /agent_chat │────▶│ Intent Parser       │
│  (或其他 REST)    │     │ rule 或 ollama      │
└───────────────────┘     └──────────┬──────────┘
        │                            │ intent + parameters
        ▼                            ▼
┌───────────────────────────────────────────────────┐
│  Tool 层（确定性业务逻辑）                          │
│  cart_service · recommendation · store_routing  │
└───────────────────────────────────────────────────┘
        │
        ▼
  JSON tool_result + 中/英文 reply
        │
        ▼
  GET /agent/latest_reply  ← ESP32 轮询显示
```

**设计原则**：大模型只负责「理解 → 结构化 intent」；加购、推荐打分、最短路等业务由 Python 代码执行，保证可测、可控。

---

## 功能一览

| 模块 | 说明 |
|------|------|
| 商品目录 | 10 种内置商品，含类别、价格、区域、热度、折扣 |
| 购物车 | 加购、查看、撤销最后一件、结账 |
| RFID | UID → 类别 → 随机选该类商品加入购物车 |
| 推荐 Agent | 按类别 / 预算 / 折扣偏好打分推荐 |
| 路径 Agent | A–E 区域图 + BFS 最短路径 |
| 消费分析 | 累计/今日消费、分类统计、零食分析 |
| 多语言 | 中英文自然语言（规则 Agent + 回复生成） |

---

## 项目结构

```text
aiot_shopping_agent/
├── main.py              # FastAPI 入口、路由、Agent 编排
├── models.py            # Pydantic 请求/响应模型
├── database.py          # 内存商品库、购物车、RFID、最新回复缓存
├── cart_service.py      # 购物车与消费统计
├── recommendation.py    # 推荐算法（热度/折扣/价格适中）
├── store_routing.py     # 店内区域图与 BFS 最短路
├── rule_agent.py        # 规则意图解析 + 中/英文回复
├── llm_agent.py         # Ollama 意图解析（JSON only）
├── smoke_test.py        # 不启服务，直接调 agent_chat 验收
├── test_ollama.ps1      # 单独调试 Ollama prompt（建议先跑通再迁后端）
├── requirements.txt
├── .env.example
├── cart/                # Wokwi Arduino 草图（可选）
└── cart_pio/            # PlatformIO ESP32 + Wokwi 仿真（推荐）
    ├── src/main.cpp
    ├── diagram.json     # 双 LCD + RFID + 按钮
    └── wokwi.toml
```

---

## 快速开始

### 环境

- Python **3.10+**（推荐 3.11）
- （可选）本地 [Ollama](https://ollama.com/) + `qwen3:1.7b`

### 安装与启动

```powershell
cd E:\aiot_shopping_agent
pip install -r requirements.txt
uvicorn main:app --reload
```

浏览器打开 Swagger 文档：**http://127.0.0.1:8000/docs**

### 不启动 HTTP 的快速验收

```powershell
python smoke_test.py
```

---

## Agent 模式

### 1) `rule`（默认）

- 基于关键词 + 商品名/区域抽取
- **无需** Ollama，适合课堂演示、离线环境
- 对固定句式稳定；口语变体覆盖有限

### 2) `ollama`（本地千问）

在 **运行 uvicorn 的同一个终端** 设置环境变量后启动：

```powershell
$env:AGENT_MODE="ollama"
$env:OLLAMA_MODEL="qwen3:1.7b"
$env:OLLAMA_BASE_URL="http://localhost:11434"
uvicorn main:app --reload
```

也可参考 `.env.example`。

**回退策略**（`main.py`）：

1. 优先调用 `ollama_parse_message()`
2. 若 Ollama 失败、或解析结果为 `unknown`，自动回退 **rule_agent**
3. 控制台会打印：`[agent_chat] AGENT_MODE=ollama`

> **注意**：在 A 终端设了 `$env:AGENT_MODE`，但 B 终端启动 uvicorn 是无效的。必须以启动 uvicorn 的终端为准。

### Ollama 输出约束（`llm_agent.py` 已对齐 `test_ollama.ps1`）

- `think: false` + `options.num_predict: 80` + `temperature: 0`
- 只输出紧凑 JSON：`{"intent":"...","parameters":{...}}`
- 支持 intent：`add_item`, `remove_last_item`, `checkout`, `recommend_items`, `plan_path`, `get_current_cart`, `get_customer_summary`, `unknown`

先用脚本单独验证 prompt，再测后端：

```powershell
.\test_ollama.ps1
```

拉取模型（首次）：

```powershell
ollama pull qwen3:1.7b
```

---

## API 参考

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/` | 系统信息 |
| GET | `/products` | 商品列表 |
| POST | `/cart/add` | 按商品名加购 |
| POST | `/cart/scan_rfid` | 按 UID 加购（类别内随机商品） |
| GET | `/cart/current` | 当前购物车 |
| POST | `/cart/remove_last` | 撤销最后一件 |
| POST | `/cart/checkout` | 结账并清空 |
| GET | `/recommend` | 推荐（可带 category、budget_max、prefer_discount） |
| GET | `/summary/customer` | 消费汇总 |
| GET | `/store/map` | 区域图 |
| GET | `/store/shortest_path` | 两区域最短路（`from_zone`, `to_zone`） |
| POST | `/agent_chat` | **自然语言 Agent 主入口** |
| GET | `/agent/latest_reply` | 设备轮询最新回复（`since_id`） |

### `/agent_chat` 响应结构

```json
{
  "intent": "recommend_items",
  "tool_result": { "...": "工具执行原始结果" },
  "reply": "给用户的中/英文短回复"
}
```

### 支持的 intent

- `add_item` — 加购（参数 `item_name`）
- `get_current_cart` — 查看购物车
- `remove_last_item` — 撤销最后一件
- `checkout` — 结账
- `recommend_items` — 推荐（`category`, `budget_max`, `prefer_discount`）
- `plan_path` — 路径（`from_zone`, `to_zone`, `to_item_name`）
- `get_customer_summary` — 消费汇总（可选 `include_snack_analysis`）
- `unknown` — 无法理解

---

## 自然语言示例

默认 `customer_id` 为 `customer_001`。

### 中文（rule / ollama 均可尝试）

```powershell
curl -X POST http://127.0.0.1:8000/agent_chat -H "Content-Type: application/json" -d "{\"customer_id\":\"customer_001\",\"message\":\"帮我加入牛奶\"}"
```

```powershell
curl -X POST http://127.0.0.1:8000/agent_chat -H "Content-Type: application/json" -d "{\"customer_id\":\"customer_001\",\"message\":\"购物车里有什么\"}"
```

```powershell
curl -X POST http://127.0.0.1:8000/agent_chat -H "Content-Type: application/json" -d "{\"customer_id\":\"customer_001\",\"message\":\"推荐一个饮料，预算5元以内，要优惠\"}"
```

```powershell
curl -X POST http://127.0.0.1:8000/agent_chat -H "Content-Type: application/json" -d "{\"customer_id\":\"customer_001\",\"message\":\"我在E区，牛奶在哪里\"}"
```

```powershell
curl -X POST http://127.0.0.1:8000/agent_chat -H "Content-Type: application/json" -d "{\"customer_id\":\"customer_001\",\"message\":\"现在结账\"}"
```

### 英文（更适合测 Ollama 口语理解）

```powershell
curl -X POST http://127.0.0.1:8000/agent_chat -H "Content-Type: application/json" -d "{\"customer_id\":\"customer_001\",\"message\":\"What's a good drink to grab?\"}"
```

期望：`intent` 为 `recommend_items`，`parameters.category` 为 `Drink`。

### 其他常用 curl

```powershell
curl http://127.0.0.1:8000/products
```

```powershell
curl -X POST http://127.0.0.1:8000/cart/scan_rfid -H "Content-Type: application/json" -d "{\"customer_id\":\"customer_001\",\"uid\":\"11 22 33 44\"}"
```

---

## 店内地图与路径规划

```text
  y=1:   D -- E
          |
  y=0: A -- B -- C
```

- 商品绑定区域（如 milk → A，chips → B）
- `plan_path`：用户提供 `from_zone` + 目标商品名或 `to_zone`，后端 BFS 计算路径
- 缺 `from_zone` 时会返回友好错误，提示补充当前位置

直接测 API：

```powershell
curl "http://127.0.0.1:8000/store/shortest_path?from_zone=A&to_zone=E"
```

---

## 商品与 RFID

### 商品（节选）

| 商品 | 类别 | 区域 | 参考价 |
|------|------|------|--------|
| milk | Drink | A | $3.50 |
| orange juice | Drink | A | $4.00 |
| coffee | Drink | A | $5.00 |
| bread | Snack | B | $2.50 |
| chips | Snack | B | $3.00 |
| chocolate | Snack | B | $2.80 |
| apple | Fruit | C | $1.50 |
| banana | Fruit | C | $1.20 |
| shampoo | DailyNecessities | D | $6.50 |
| toothpaste | DailyNecessities | D | $4.50 |

完整列表：`GET /products`

### RFID UID → 类别

| UID | 类别 |
|-----|------|
| `11 22 33 44` | Drink |
| `55 66 77 88` | Fruit |
| `C0 FF EE 99` | Snack |
| `AA BB CC DD` | DailyNecessities |

扫码后在该类别内**随机**选一件商品加入购物车。

---

## ESP32 / Wokwi 联调

固件目录：`cart_pio/`

1. 本机启动后端（仿真访问宿主机用 Wokwi 标准主机名）：

   ```powershell
   uvicorn main:app --reload --host 0.0.0.0 --port 8000
   ```

2. `cart_pio/src/main.cpp` 中 API 基址：

   ```cpp
   static const char* API_BASE = "http://host.wokwi.internal:8000";
   ```

3. VS Code 安装 Wokwi 扩展，打开 `cart_pio`，启用 **Private IoT Gateway**，启动仿真。

4. 设备行为概要：
   - **RFID** → `POST /cart/scan_rfid` → 主 LCD 显示商品与总价
   - **撤销/结账** → 对应 cart API
   - **轮询** → `GET /agent/latest_reply` → 第二块 LCD 显示 Agent 短回复
   - 按钮双击可触发推荐/路径等 Agent 演示（见 `main.cpp`）

---

## 测试与调试

### 推荐测试顺序

1. `python smoke_test.py` — 规则链路
2. `GET /docs` — 手动点 API
3. `.\test_ollama.ps1` — 单独验证 Ollama JSON 输出
4. `$env:AGENT_MODE="ollama"` + `/agent_chat` — 端到端
5. Wokwi 刷卡 + Agent 轮询 — 全链路

### PS1 与后端 prompt 对齐

`test_ollama.ps1` 用于快速迭代 prompt；稳定后再同步到 `llm_agent.py` 的 `system` 字符串与 `payload.options`。

### 已知模型行为（调 prompt 时注意）

- 小模型可能**臆测** `budget_max`、`prefer_discount`（用户未提及时也会填）
- 解决方向：在 prompt 中写死「只抽取显式信息、缺参省略」+ few-shot 反例
- 路径规划缺 `from_zone` 时应返回 `unknown` 或让后端报错提示补全

---

## 常见问题

### Q: `/agent_chat` 返回 `unknown`，但 `test_ollama.ps1` 正常？

1. 看 uvicorn 日志是否有 `[agent_chat] AGENT_MODE=ollama`（没有 = 没切模式）
2. 确认 Ollama 已启动：`ollama run qwen3:1.7b`
3. Ollama 返回 `unknown` 时会**回退 rule**；口语英文可能 rule 也不认识
4. 对比 PS1 与后端是否同一模型、同一 `OLLAMA_BASE_URL`

### Q: Ollama 很慢？

- 已用 `num_predict=80`、`temperature=0`、`think=false` 限制输出
- 若仍慢，检查是否 GPU 推理、是否输出过长
- 用 `test_ollama.ps1` 对比「聊天模式」vs「JSON parser 模式」耗时

### Q: Wokwi 连不上后端（GET /products 失败）？

- 后端需 `--host 0.0.0.0`
- 启用 Private IoT Gateway 并重启仿真
- 使用 `host.wokwi.internal`，不要用无法解析的自定义主机名

### Q: 重启后购物车没了？

当前为**内存存储**，进程结束即清空。后续可替换 `database.py` 为 SQLite 等。

### Q: 端口 8000 被占用？

```powershell
netstat -ano | findstr :8000
taskkill /PID <pid> /F
```

---

## 后续扩展

- Prompt：预算/折扣「禁止臆测」+ 路径/基础功能 few-shot
- `AGENT_DEBUG=1`：返回 Ollama raw content 便于观测
- intent 归一化（trim/lowercase）避免匹配失败
- 持久化数据库
- 云端 LLM function calling（`llm_agent.py` 已预留 ToolSpec）

---

## 说明

本仓库为课程/演示原型，使用内存存储，服务重启后购物车和历史记录会清空。可按需修改使用。
