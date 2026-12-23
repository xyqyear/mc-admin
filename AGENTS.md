# MC Admin

Minecraft server administration through Docker Compose. One application image
contains the FastAPI backend and built React frontend; the Go API E2E runner is
built independently.

| Working area | Instructions | Documentation |
| --- | --- | --- |
| `backend/` — Python, FastAPI, SQLAlchemy | [Backend rules](backend/AGENTS.md) | [Backend topics](backend/docs/README.md) |
| `frontend-react/` — React, TypeScript, TanStack Query | [Frontend rules](frontend-react/AGENTS.md) | [Frontend topics](frontend-react/docs/README.md) |
| `e2e/` — deployed API scenarios and owned environments | [E2E rules](e2e/AGENTS.md) | [E2E topics](e2e/docs/README.md) |

Read the applicable component instructions before editing that component. Use the
[documentation index](docs/README.md) to select the topics needed for the task.
Environment setup and binary prerequisites belong to [development](docs/development.md).

## 开发与设计

- Python 用 uv，Node 用 pnpm。Windows 前端使用本机工具，后端和 API E2E 分别走 `scripts/dev/backend.ps1`、`scripts/dev/e2e.ps1`。WSL 使用独立 Linux 环境，勿覆盖 Windows 的 `backend/.venv`。浏览器测试由 Go 管理部署与清理。开发账号按[开发环境](docs/development.md#local-development-login)复用。
- 界面与公开错误使用中文。前后端同时发布，接口、调用方与测试同步变更，按[数据库支持基线](backend/docs/database-migrations.md)保留持久化数据迁移和故障恢复。
- 只实现当前需求，业务决定就近维护。清掉旧调用链和重复实现，避免给测试维护一套不同的生产逻辑。
- 不记录凭据或带登录票据的原始帧。生产 Uvicorn 使用 INFO。
- shadcn 生成文件遵循[前端规则](frontend-react/AGENTS.md#generated-ui)。OpenSpec 生成技能由 CLI 管理。

## 交付与测试要求

- 以用户操作、可见结果和副作用为依据。合并测试时保留独立的权限、失败、并发、数据完整性与清理断言。异步操作等到真实终态，区分受理、断线、取消和完成。
- 本地仅按明确文件、节点、包或用例运行受影响测试，不拆批凑全量。按组件执行静态检查与构建。纯文档变更不跑本地测试。
- 优先使用独立分支。定向验证后提交并推送，按 [CI 验证流程](docs/ci.md#validation) 等待最新 SHA 的自动验证，报告提交、Actions 链接及结论。失败后修复并验证新提交。
- 可观察的后端变化同步维护 [API 场景](e2e/suites/)及[覆盖清单](e2e/docs/coverage.md)。设置变更贯穿默认值、校验、接口、页面和导航。
- [OpenSpec](openspec/specs/) 记录行为约定，组件文档解释实现。按[文档归属](docs/documentation.md)更新主题与索引，AGENTS.md 只保留工作规则和入口。
