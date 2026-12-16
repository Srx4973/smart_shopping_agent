---

# 比价 Agent 工程化评估报告

## 一、LangGraph 节点 LLM 调用画像

图拓扑（`app/core/graph.py`）：
`router → (条件) parser / chat`，`parser → (条件) retriever / END`，`retriever → (条件) filter / END`，`filter → reporter → critic → (条件) reporter / END`（**唯一循环**在 reporter↔critic，上限 3 轮）。

| 节点 | LLM 调用 | 次数 | 位置特征 | 主要成本/延迟 |
|---|---|---|---|---|
| `router_node` (`app/nodes/router.py`) | ✅ | 1 | 全链路第一个串行调用 | 每次请求头部固定 1~3s 延迟；失败兜底“购买”反而继续走重流程 |
| `parser_node` (`app/nodes/parser.py`) | ✅ | 1 | 串行 | JSON 输出 + 本地清洗；失败写入 `parsed_needs["error"]` 后短路 END |
| `retriever_node` (`app/nodes/retriever.py`) | ❌ | 0 | 串行 | **非 LLM 但更重**：`fetch_taobao_data` 内 1 次搜索 + 3 商品 × (detail/comment/shop) = **10 次串行 HTTP**（`app/fetchers/taobao.py`），每次 timeout 15s，最坏 150s |
| `filter_node` (`app/nodes/filter.py`) | ✅ | **N 次（=候选数，当前 3）** | **for 循环内逐商品串行调用** | 全链路最大可变成本：每个 prompt 含 5 条评价全文 + 关键词 + SKU 表，单次 2~5s；失败“降级放行” |
| `reporter_node` (`app/nodes/reporter.py`) | ✅ | 1 次/轮，**循环下最多 3 轮** | 循环回写点 | 全部 SKU 数据拼进单 prompt，长输出 5~15s |
| `critic_node` (`app/nodes/critic.py`) | ✅ | 1 次/轮，**最多 3 轮** | 循环判定点（`check_critic`，`retry >= 2` 停） | 报告全文 + 底层数据回灌，token 双倍消耗 |
| `chat_node` (`app/nodes/chat.py`) | ✅ | 1 | 分支终点 | prompt 塞最多 3 份**完整 Markdown 报告**，token 随历史线性膨胀 |

**单次购买请求总账（happy path）**：7 次 LLM 调用 + 10 次淘宝 HTTP + 3 次 SQLite 快照写 + checkpointer 写入。**最坏路径**：11 次 LLM 逻辑调用 × 每次 3 重试（`app/core/llm_client.py` timeout=50、无退避）→ 最坏 33 次 LLM HTTP 尝试，叠加 10 次串行抓取，**端到端无超时预算，极端可达 20 分钟级**。粗估 token：filter ~1.5-3k/商品，reporter+critic 各 2-3k，单次查询 10~15k tokens。GLM-4-Flash 下成本不敏感，**真正的瓶颈是延迟和串行度**，不是单价。

## 二、冗余 LLM 调用与替代方案

1. **`router_node` —— 最典型的冗余**。二分类任务，且 prompt 里连路由规则都是确定性的（“抱怨/改格式/问刚聊过的”）。三选一改造：① 与 `parser_node` 合并为一次结构化调用（输出 intent + needs 一个 JSON）；② 关键词/正则预筛（“链接/多少钱/刚才/哪个最好/简短”），命中直接走 chat，未命中再降级 LLM；③ 至少换最小档模型。省掉每次请求头部 1 次串行往返。

2. **`filter_node` 的 SKU 选择 —— prompt 自己承认是规则**：“如果用户没有特殊要求，选最便宜的那个。如果全部超预算，选最便宜的”。这就是 `min(skus, key=price)`，纯 Python 可做（可加 `core_needs`/`compare_keys` 对 SKU name 的关键词匹配）。同理“店铺评分低于 4.5 淘汰”也是确定性的——`app/tools/scorer.py` 的 `evaluate_relative_scores` **已经在解析同格式的 "4.8分" 字符串**，直接复用。真正需要 LLM 的只剩“评价真实性 + 优缺点提取”，且应**批处理**：N 个商品合成 1 次调用输出 JSON 数组（N=3 时收益明确），或并行化。当前 N 次串行调用可压缩为 1 次。

3. **`critic_node` —— 两项审查标准全是确定性任务**。“价格必须一模一样，差 0.01 也驳回”用浮点比较比 LLM 看表格更可靠；“推荐了不存在的商品”用名称/链接 membership 判断。可整体替换为纯 Python 校验（或更彻底：见第四节“reporter 模板化”）。当前设计最坏额外烧 6 次 LLM 调用来修排版。

4. **`critic_node` 的判定用 `"【通过】" in feedback`（`app/nodes/critic.py:57`）**：模型输出“通过”（无括号）会被误判驳回，触发不必要的整轮 reporter 重写。这是“LLM 做确定性判断 + 字符串脆弱匹配”的双重反模式。

5. **`chat_node` 用 3 份完整 Markdown 报告当上下文**：`valid_skus`（含结构化价格、评分、排序结果）本来就存在 checkpointer state 里。“哪个最好”→ scorer 已排序，取第一条即可；自由问答才需要 LLM，且喂结构化 JSON 而非报告全文。

6. **`app/tools/calculator.py` 是死代码**：全项目无 import。它的定位（纯 Python 算价防幻觉）恰恰是 filter 该用的方向，应接入而非闲置。

## 三、P0 稳定性问题（按影响排序，仅列问题与位置）

1. **所有用户共享同一条会话状态**：`frontend/index.html` 的 `ask()` 请求体只有 `query` 不传 `session_id` → `app/api/routes.py:16` 默认 `"default_user"` → checkpointer `thread_id` 全局唯一。`report_history`/`valid_skus` 跨用户串扰，chat 节点会回答别人的比价结果；多用户部署即数据泄露。

2. **淘宝接口失败以未捕获异常击穿全链路**：`app/nodes/retriever.py` 中 `raise ValueError(...)`，而 `app/fetchers/base_fetcher.py` 的 `request_taobao_api` 对任何业务错误静默返回 `{}`（配额耗尽/风控时必然触发空结果）。graph.py 里为空结果设计的“candidates 为空 → END”安检门被这个 raise 绕过，`routes.py` 兜底 catch 把内部报错原文（含“Token 余额”等运维信息）直接吐给用户。

3. **端到端无超时预算，并发下线程池耗尽**：`app/core/llm_client.py` timeout=50s × 3 次重试且无退避（单次调用最坏 150s）；`filter_node` N 次串行；critic 循环再放大 3 倍；`routes.py` 的同步生成器全程阻塞式 `requests`。SSE 连接会先于流程断开，用户侧表现为永久“思考中”。

4. **LLM 编造的价格进入“真实数据”证据链**：`app/nodes/filter.py:82` `final_price = float(review_data.get("final_price", ...))` 不与 `product["skus"]` 交叉验证。幻觉价格 → `db_manager.save_product_snapshot` 存档 → critic 校验 → 报告，全链“自洽但失真”。critic 只保证报告与 state 一致，**不保证与淘宝一致**——对比价产品这是核心信任问题。

5. **意图路由严格相等判断**：`app/core/graph.py` `lambda state: "chat" if state.get("intent") == "追问" else "parser"`。模型输出“追问。”（带标点）即误路由，一次追问触发 10 次 HTTP + 多次 LLM + 数据库重写。

6. **模块级共享 SQLite 连接 + cwd 相对路径**：`app/core/graph.py:14` `sqlite3.connect("checkpoints.db", check_same_thread=False)`（跨线程共用单连接、永不关闭）；`app/tools/db_manager.py` 的 `DB_PATH="smart_shopping.db"` 相对路径且 import 时执行 `init_db()` 副作用。换目录启动 = 记忆与证据链静默清零。

P1（次级，不展开）：filter LLM 失败“降级放行”（质检节点 fail-open）；parser 无 JSON mode、一次格式错误即终止；reporter 失败文案“服务繁忙”不含 critic 的免审标记，会空转 2 轮重写；全项目 `print` 无日志/request-id；无 requirements/pyproject、无任何测试；`app/main.py` CORS `allow_origins=["*"]` 与 `allow_credentials=True` 组合非法。

## 四、改造优先级路线图

**先修（P0，不动架构，预计 1~2 天）**
1. 前端生成 uuid 作 `session_id` 随请求发送，`routes.py` 透传（修 #1）。
2. `retriever_node` 改为返回 `{"candidates": [], ...}` 走既有 END 安检门，不 raise；`request_taobao_api` 把业务错误码显式返回（修 #2）。
3. `filter_node` 拿到 LLM 结果后用 `selected_sku_name` 回查 `product["skus"]`，`final_price` 以 SKU 表为准（修 #4）。
4. `call_llm` 增加指数退避 + 区分可重试状态码（429/5xx vs 4xx）+ 单次超时降到 15s 级；图入口加全局 deadline（修 #3）。
5. 路由判断改 containment/规范化匹配（修 #5）。
6. DB/checkpointer 路径改为基于配置的绝对路径（修 #6）。

**后重构（P1，分步独立提交，每步可回滚）**
1. **reporter 结构化 + 模板化**：LLM 只产出结构化 JSON（推荐结论/叙事段落），Markdown 表格由代码（Jinja2）渲染，价格列直接填已验证数值 → 价格幻觉结构性消失，critic LLM 节点随之删除，循环消失。
2. **filter 拆分**：SKU 选择、店铺分门槛建成确定性规则；评价真实性/优缺点单次批处理调用（或小模型）；`calculator.py` 接入。
3. **router+parser 合并**为一次 JSON mode 调用。
4. **retriever 并行化 + 缓存**：`ThreadPoolExecutor` 并发抓取，同 query 短 TTL 缓存；候选量从 3 提到 8~10 才配得上“比价”。
5. **chat 改读 `valid_skus` 结构化状态**，LLM 只兜自由问答。
6. 基建：logging 替换 print、requirements/pyproject、路径/配置 dataclass 化、graph 边与确定性规则的最小 pytest。

**暂时不要动**
- LangGraph 拓扑骨架与 `ShoppingState` TypedDict 设计——规模匹配，改流式/事件驱动是过度设计。
- SqliteSaver checkpointer 机制本身（修完 thread_id 后够用；多平台/多用户上量后才考虑换 saver 实现）。
- `app/tools/scorer.py` 的比例打分与权重（确定性、可测试；权重调整属业务 A/B，不是工程问题）。
- `db_manager.py` 的快照表结构（`raw_json` 存 `str(product)` 改 JSON 序列化可放最后）。
- 前端整体（只动 session_id 一处）。
- 多平台 fetcher 扩展（京东/拼多多）——淘宝单链路稳定之前不接入第二数据源。

**核心结论**：这套系统的 LLM 分布是“两头该确定的用了大模型（router、critic），中间真正需要判断的（filter）却串行烧钱且 fail-open”。先修 6 个 P0（全部是小改动），再按“reporter 模板化 → critic 删除 → filter 批处理”的顺序重构，可把单次请求 LLM 调用从 7~11 次压到 3~4 次、延迟从分钟级压到 10 秒级，同时价格可信度从“LLM 自洽”升级为“结构性防幻觉”。
