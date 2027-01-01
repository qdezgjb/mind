# MindGraph 工作区 Agent 开发规范

## 1. 双仓目录与远程约定

- **平台源码仓库**：`MindGraph/`（已由外层 `.gitignore` 忽略，独立 Git 管理）：
  - `origin` = `https://github.com/lycosa9527/MindGraph.git`（平台官方主仓：拉取最新 `main`、完稿后经用户确认推送提 PR）
  - `mine` = `https://github.com/qdezgjb/MindGraph.git`（个人备份与双设备中转仓：保存 `main`、`concept-map`、`feat/causal-loop`、`feat/local-preview` 等分支）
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

## 3. 三分支协同与回流规范（`feat/local-preview` 边看边改）

为了在本地同时查看最新官方平台与全部自研功能，同时保持各功能分支干净以便分别向官方提 PR，遵循以下分支分工：

- `main`：纯官方基准分支，只同步 `origin/main`，严禁编写业务代码。
- `concept-map`：概念图二期独立 PR 分支（自动评分、自动重排、AI 协同共创、流式逐步展示等）。
- `feat/causal-loop`：因果循环图（CLD）独立 PR 分支。
- `feat/local-preview`：**本地全量集成预览分支**（`origin/main` + `concept-map` + `feat/causal-loop`），供本地日常启动、完整页面联调和边看边改；**严禁直接将 `feat/local-preview` 向官方提 PR**。

在 `feat/local-preview` 上边看边改并保持模块分离的执行规则：

1. **平时停留在 `feat/local-preview` 联调**：可直接在该分支修改代码并通过前后端热更新在完整页面上验证效果。
2. **单次提交只改一个模块**：提交前按模块拆开 commit（例如 `feat(concept-map): ...`、`fix(causal-loop): ...`），绝不将概念图与因果循环图的改动混入同一个 commit。
3. **验证满意后按模块回流**：
   - 属于概念图的改动 → `git cherry-pick` 回 `concept-map` 分支；
   - 属于因果循环图的改动 → `git cherry-pick` 回 `feat/causal-loop` 分支；
   - 若改动涉及双模块共享的公共入口文件（`frontend/src/pages/CanvasPage.vue`、`frontend/src/components.d.ts`、`agents/core/workflow.py`、`agents/core/generate_pipeline.py`、`routers/api/diagram_generation.py`、`models/requests/requests_diagram.py`、`services/diagram/generation_result_cache.py`），回流时**必须审查 `git diff`**，确保只带入目标模块改动、绝不混入另一模块代码。
4. **保持分支同步**：每当 `origin/main`、`concept-map` 或 `feat/causal-loop` 有更新，将其合并到 `feat/local-preview`；从 `feat/local-preview` 回流提交后，按需把对应独立分支合并回 `feat/local-preview` 对齐记录。
5. **不污染 PR 分支的本地临时改动**：本地环境临时兼容补丁（如未提交的 Windows 兼容修复）不要混入独立功能分支的业务提交，除非用户明确确认提交。

## 4. 当用户明确要求“上传/同步到我自己的仓库”时

- **上传平台代码**：在 `MindGraph/` 中推送到个人远程 `mine`（例如 `git push mine <当前分支>`，并可视情况同步 `git push mine main`），**不要误推到官方 `origin`**（除非用户明确说要推送到官方仓库）。
- **上传调研文档/工作区配置**：在外层 `mind-main/` 中提交并推送到 `origin`（`https://github.com/qdezgjb/mind.git`）。
