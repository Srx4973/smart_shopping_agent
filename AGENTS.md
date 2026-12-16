# Qwen Code 开发约束（比价 Agent）

## 一、安全与读取边界
- 禁止读取、修改或输出 `.env`、`.env.*`、`*.db`、`checkpoints.db`、`smart_shopping.db`、`logs/` 中的密钥和运行数据。
- 需要配置项时只允许查看 `.env.example` 或代码里的 `os.getenv` 变量名，不得打印真实密钥。
- 禁止执行 `git push`、删除数据库、删除文件。

## 二、修改约束
- 每次只处理一个明确的原子任务；只允许修改我指定的文件，完成后立即停止。
- 修改前先展示计划或 diff；不要自动继续下一处。
- 除非我明确要求，否则保持函数签名和返回结构不变，不得引入新第三方依赖。

## 三、Git 与提交纪律
1. 开始任务前先只读检查：`git status --short`、`git log -n 5 --oneline`，用 2-3 句话说明当前工作区状态和最近一次提交。
2. 若工作区已有未提交改动且不属于本次任务，先提醒我提交或 stash，禁止把新旧改动混在一起。
3. 每个原子任务完成后，只输出：
   - 本次修改的文件列表；
   - `git diff --stat` 摘要；
   - 建议的 commit message（`type(scope): 描述`）。
4. 禁止自动执行 `git commit` / `git push`，必须等我确认。
5. 每次任务完成并确认后，同步更新 `docs/progress.md` 的“已完成 / 下一步”，并展示变更内容。

## 四、上下文恢复规则
- 新会话或切换模型后，先只读 `AGENTS.md`、`docs/audit_report.md`、`docs/progress.md` 和本次目标文件，不需要全仓库重新扫描。