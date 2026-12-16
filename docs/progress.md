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

## 当前状态
- 比价 Agent 的 P0 稳定性、错误脱敏、SKU 价格回查、降级标记、状态指纹、LLM 重试策略、trace、多会话前端已基本落地。
- justoneapi 数据不完整/余额受限，当前默认走 mock 模式跑通主链路，后续替换正式数据源。

## 下一步（待办，按顺序）

1. `critic.py` 增加确定性校验（价格、SKU/商品存在性优先 Python 校验），LLM 只做语义兜底。
2. 优化 `router` + `parser`（合并调用或规则预筛），减少头部串行 LLM 调用。
3. 接入新的数据源适配层，保持返回结构稳定；retriever/taobao 并发抓取与缓存。
4. 建立 30 条评测集（12 normal / 10 edge / 8 refuse）与 `eval` 脚本，记录成功率、平均步数、LLM 调用次数、P95 延迟、越界拦截率；重构前后做对比。
5. 安全治理：8 条应拒绝用例与权限矩阵（沙箱/hook 说明）。
6. 最后补：README 三段、Makefile、Mermaid 架构图、演示脚本与面试材料。

## 恢复上下文注意事项
- 当前以 mock 模式为主调试，不依赖 justoneapi 余额。
- `ShoppingState.error` 是统一字典，判断有无错误用 `if state.get("error")`。
- 状态指纹只在 `retry_count > 0` 时检测。
- 前端请求必须带 `session_id`，否则回落 `default_user` 会破坏会话隔离。