```markdown
# 比价 Agent 开发进度（Progress）

## 项目目标
先完成比价 Agent 的稳定性、可信度与工程化闭环，再补评测/文档，最后转到 RAG/Agent 项目。

## 已完成（已落地）

### 1. 会话隔离与前端
- 前端改为左侧多会话列表 + 右侧对话区。
- 每个会话使用独立 `session_id`（`user_xxx`），通过 `localStorage` 持久化，请求体传 `{ query, session_id }`，实现 LangGraph `thread_id` 隔离。
- 支持“+ 新建对话”，不弹窗清空提示；旧会话保留在侧边栏。
- 前端区分 `[SYS]` 状态与错误：普通进度放折叠思考框，致命错误以独立红色错误框展示，不再塞进“执行失败/思考过程”。
- 前端请求不再使用后端默认 `"default_user"`。

### 2. 配置与运行模式
- `app/core/config.py` 改为从环境变量加载模型名、URL、API Key 和淘宝配置。
- 增加抓取模式开关 `FETCHER_MODE`（mock / live），并接入本地 mock 数据源，避免 justoneapi 余额不足/字段不完整阻塞主链路调试。
- 真实 justoneapi 返回 `601 INSUFFICIENT BALANCE` 等上游配额信息只留在后端日志，不透出给前端用户。

### 3. 统一错误协议与工作流路由
- `ShoppingState` 增加顶层 `error: Dict`，统一结构：`{"node", "code", "message"}`。
- `parser.py` / `retriever.py` 失败改为返回脱敏后的统一 `error`，不再直接 `raise` 击穿链路。
- `routes.py` 的 `initial_state` 带 `error: {}`，流式事件读取 `node_state["error"]["message"]`，返回友好提示。
- `graph.py` 整理路由函数：
  - 修复 parser 错误判断：`END if state.get("error") else "retriever"`。
  - retriever 无候选或报错直接 END。
  - 意图路由容错：`"追问" in intent`，不再严格 `== "追问"`。
- `checkpoints.db` / `smart_shopping.db` 改为基于项目根目录的绝对路径。

### 4. 价格防幻觉与降级标记
- `filter.py`：LLM 选的 `selected_sku_name` 必须回查 `product["skus"]`；`final_price` 以真实 SKU 价格为准，匹配不到时回退规则（预算内最便宜 SKU / 商品基础价），不再直接采用 LLM 返回价格。
- 单个商品 LLM 审查失败降级放行时标记 `degraded: True`，并写入 `sku_data`。
- `db_manager.py` 增加 `import json`，`raw_json` 使用 `json.dumps(product, ensure_ascii=False)`，不再存 Python repr。

### 5. 状态指纹与循环治理
- 新增 `app/core/utils.py`：`_report_fingerprint` + `_reports_similar`。
- `ShoppingState` 增加 `_prev_report`、`convergence_failed`。
- `routes.py` 的 `initial_state` 重置 `_prev_report: ""`、`convergence_failed: False`。
- `reporter.py` 返回时写入上一轮 `final_report` 到 `_prev_report`。
- `critic.py` 在 `retry_count > 0` 时才做状态指纹检测，避免同一 session 第二次正常购买误判收敛失败；触发时修改 `final_report` 加收敛失败提示。
- `retry_count` 仅在驳回时递增；达到上限仍未通过时在 `critic_node` 给 `final_report` 加“经过 2 次重写仍未通过审查”提示。

### 6. LLM 客户端与可观测性
- `llm_client.py`：增加 `import time`；4xx（除 429）立即抛 `LLMRequestError` 不重试；429/5xx/网络异常保留指数退避；超时收敛。
- 新增 `app/core/trace.py`，`graph.py` 节点用 `traced(node_name, fn)` 包装，输出 `logs/trace.jsonl`（节点、耗时、异常、输入/输出键）。
- 已确认 `.gitignore` 排除 `.env`、数据库、`logs/`。

### 7. 检索与筛选重构（降本与预算治理）
- `retriever.py` 移除预算硬拦截，只负责抓取候选；预算统一交由 `filter.py`，避免软预算失效和硬预算/价差比例失真。
- `filter.py` 重构：
  - 规则前置过滤（店铺评分 < 4.5、预算）；
  - 确定性 SKU 选择（回查真实 `product["skus"]`，预算内关键词匹配/最便宜）；
  - 多个候选商品合并为一次批量 LLM 调用做评价真实性、优缺点、雷点判断；
  - 保留 `degraded` 标记与证据快照写入。
- 预算软硬上限：
  - `router` 解析 `budget_strict`（明确卡死预算时为 true）；
  - `filter.py` 增加 `_compute_hard_budget`：非严格预算时按候选最高/最低价差 ÷ 均价动态浮动，钳制在 5%～20%，候选不足 2 个默认 15%；
  - 超出软预算但不超过硬上限的商品保留并标 `is_over_budget=True`；
  - `reporter.py` 在报告中说明超预算比例；`scorer.py` 对超预算商品价格分乘 0.9 轻微惩罚。

### 8. Critic 确定性校验与循环治理
- `critic.py` 改为纯 Python 确定性校验：
  - 解析 Markdown 表格，校验真实到手价必须与 `valid_skus.real_price` 一致；
  - 校验报告中的商品必须在 `valid_skus` 中存在；
  - 不再调用 LLM，审查节点 token 成本降为 0；
  - 驳回时生成具体原因（`【驳回】价格幻觉/推荐逻辑错误...`）回传 `reporter` 修正。
- 保留 `retry_count > 0` 时的状态指纹收敛止损与重试上限提示；移除无必要的 `CRITIC_USE_LLM` 环境变量开关。

### 9. Router + Parser 合并与跨轮追问
- `router.py` 合并意图路由与购物需求解析为单次 LLM JSON 调用；`graph.py` 移除 `parser` 节点（`parser.py` 不再被图引用）。
- 增加规则追问快路径（0 LLM 调用）：有历史 + 命中回指/追问正则 + 无新购买动词时直接 `intent="追问"` 走 `chat`。
- 回指正则覆盖“刚才 / 之前 / 这两个 / 有什么区别 / 哪个更好 / 为什么贵 / 选哪个 / 第 N 个”等。
- 合并 LLM prompt 时带入最近轮次极简摘要（`turn_history` + `session_events`），降低回头追问被误判成新购买的概率。

### 10. 统一会话记忆与报告按需提取
- 新增 `app/core/session_store.py`（SQLite `session_history.db`）：
  - `session_events`：统一记录购买轮与追问轮时间线（`session_id, turn_no, intent, user_query, assistant_content, turn_summary_json`）；
  - `reports`：保存报告全文（`report_id, session_id, user_query, report_content`）。
- `ShoppingState` 增加 `session_id`、`current_report_id`、`turn_history`；`report_history` 改为只存最近 3 个报告 ID，不再存整篇 Markdown。
- `reporter.py` 生成报告后落库并返回 `current_report_id`；`critic.py` 终止时追加 `turn_history`（含 `report_id` 和结构化商品摘要）并维护 `report_history` ID 列表。
- `chat.py` 两阶段回答：
  1. 先用结构化 `turn_history` + 最近 `session_events` + 报告元数据直接回答或判断是否需要全文；
  2. 需要时按 `report_id` 从 SQLite 提取最多 2 份报告全文片段再生成回答。
- `routes.py` 在流结束且无错误时，将本轮（购买/追问）写入 `session_events`，支持连续追问与跨轮指代。

## 当前状态
- 比价 Agent 的 P0 稳定性、错误脱敏、SKU 价格防幻觉、降级标记、状态指纹、LLM 重试策略、节点 trace、多会话前端、预算软硬上限、Critic 确定性校验、Router+Parser 合并、跨轮追问与会话时间线代码均已落地。
- justoneapi 数据不完整/余额受限，当前默认走 mock 模式跑通主链路。
- 刚完成会话时间线、报告 ID 化和跨轮追问改造，**待重启后端做一次完整链路与连续追问验证**。

## 下一步（待办，按顺序）

1. 重启后端并验证：
   - 购买链路：mock 模式完整跑通 `router → retriever → filter → reporter → critic`；
   - 连续追问：“这两个有什么区别 / 哪个更好 / 为什么贵 / 我选哪个”能连贯回答；
   - 跨轮问旧商品：`turn_history` + `session_events` 能定位；
   - 检查 `session_history.db` 的 `session_events` / `reports` 写入，`logs/trace.jsonl` 中 `router` 1 次 LLM、`critic` 0 次 LLM。
2. 接入新的数据源适配层，保持 `fetch_*` 返回标准商品结构；retriever/taobao 并发抓取与缓存（mock 继续作为默认可复现模式）。
3. 建立 30 条评测集（12 normal / 10 edge / 8 refuse）与 `eval` 脚本，记录任务成功率、平均步数、LLM 调用次数、P95 延迟、越界拦截率；重构前后做对比。
4. 安全治理：8 条应拒绝用例与权限矩阵（沙箱/hook 说明），落成文件。
5. 最后补：README 三段、Makefile、Mermaid 架构图、冒烟脚本、演示脚本与面试材料。
6. 比价 Agent 收口后再转 RAG/Agent 项目（`AGENTS.md` 改名 `SYSTEM_RULES.md`、Qwen Code 修 BM25 懒重建）。

## 恢复上下文注意事项
- 当前以 mock 模式为主调试，不依赖 justoneapi 余额。
- `ShoppingState.error` 是统一字典，判断有无错误用 `if state.get("error")`。
- 状态指纹只在 `retry_count > 0` 时检测。
- 前端请求必须带 `session_id`，否则回落 `default_user` 会破坏会话隔离。
- 预算统一在 `filter.py` 处理（`budget_strict` / `_compute_hard_budget` / `is_over_budget`），`retriever.py` 不做预算硬淘汰。
- `critic.py` 是纯 Python 确定性校验（0 LLM），价格/商品存在性不通过直接返回 `【驳回】`。
- `router.py` 已合并 parser，`parser.py` 不再被图引用；命中追问规则快路径时 0 LLM 进 `chat`。
- `report_history` 现在存的是报告 ID 列表；报告全文在 `session_history.db` 的 `reports` 表；结构化跨轮商品在 `turn_history`（state）与 `session_events`（SQLite）。
- 修改 `ShoppingState` 字段后必须重启 FastAPI，否则 LangGraph 会按旧结构过滤字段。
```