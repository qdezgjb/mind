# MindGraph 工作区 Agent 开发规范

## 1. 双仓目录与远程约定

- **平台源码仓库**：`MindGraph/`（已由外层 `.gitignore` 忽略，独立 Git 管理）：
  - `origin` = `https://github.com/lycosa9527/MindGraph.git`（平台官方主仓：拉取最新 `main`、完稿后经用户确认推送提 PR）
  - `mine` = `https://github.com/qdezgjb/MindGraph.git`（个人备份与双设备中转仓：保存 `main`、`concept-map`、`feat/causal-loop` 等分支）
- **外层调研工作区仓库**：工作区根目录 `mind-main/`（`origin` = `https://github.com/qdezgjb/mind.git`），仅托管 `concept_map_research/`、`causal_loop_diagram_research/`、PDF、`README.md`、`AGENTS.md` 等调研与规范文件。
- **禁止修改只读备份**：不要在无 `.git` 的旧目录 `MindGraph-main/` 中做任何开发修改。

## 2. 每次开发前必须自动拉取并同步官方最新 `main`

每当用户要求在 `MindGraph/` 中**开发新功能、修改代码或修复 Bug** 时，Agent 在动手改代码前**必须先自动执行以下 Git 同步检查**：

1. **检查当前分支与本地状态**
   - 在 `MindGraph/` 中运行 `git status -sb` 和 `git branch --show-current`。
   - **严禁直接在 `main` 分支编写业务代码**。如果当前在 `main` 分支：
     - 先执行 `git pull origin main`；
     - 再按功能切出独立分支（`git checkout -b feat/<功能名>`），或切到用户指定的功能分支（如 `concept-map`、`feat/causal-loop`）。
2. **保护未提交的本地修改**
   - 同步前若工作区存在未提交改动，**绝不可丢弃或覆盖**；可先 `git stash push -u -m "auto-stash before syncing origin/main"` 暂存（合并完成后 `git stash pop` 恢复），或先告知用户确认后再合并。
3. **自动拉取并同步官方最新 `main`**
   - 执行 `git fetch origin`。
   - 若本机还配置了个人同步远程 `mine`（双设备中转），同时执行 `git fetch mine`，检查当前分支是否落后于另一台设备推送的 `mine/<当前分支>`；如落后且工作区干净，先 `git merge mine/<当前分支>` 同步另一台设备的进度。
   - 检查当前分支是否落后于 `origin/main`（`git rev-list --count HEAD..origin/main`）：
     - 若落后数为 `0`：确认已是最新环境，直接开始开发。
     - 若落后数 `> 0`：自动执行 `git merge origin/main` 将官方最新提交合入当前功能分支，并向用户简报已同步到最新 `origin/main`（含 `VERSION` 与 commit 哈希）。
   - **冲突处理原则**：若 `git merge` 出现冲突，**立即暂停新代码编写**，列出冲突文件并妥善保留官方与本地双方改动（或请用户确认），**严禁静默覆盖官方代码或丢弃用户本地代码**。
4. **依赖与迁移提醒**
   - 若刚刚合入的官方更新修改了 `requirements.txt`、`frontend/package.json` 或 `alembic/versions/`，在回复中主动提醒用户更新对应依赖或执行数据库迁移。
5. **只拉不推（安全底线）**
   - 上述自动流程**仅执行本地拉取与本地合并**；**未经用户明确要求，严禁执行 `git push`、`git push -f` 或创建 PR**。
   - 若本次对话仅做纯问答或只读代码阅读（不修改代码），无需自动执行 `git merge`。

## 3. 当用户明确要求“上传/同步到我自己的仓库”时

- **上传平台代码**：在 `MindGraph/` 中推送到个人远程 `mine`（例如 `git push mine <当前分支>`，并可视情况同步 `git push mine main`），**不要误推到官方 `origin`**（除非用户明确说要推送到官方仓库）。
- **上传调研文档/工作区配置**：在外层 `mind-main/` 中提交并推送到 `origin`（`https://github.com/qdezgjb/mind.git`）。
