# SmartOps

SmartOps 是本机生产部署的电商运营数据系统，当前重点模块包括商品数据分析、蝉妈妈热榜采集、爆款视频、达人、店铺和直播数据能力。

## 服务架构

本项目使用 Docker Compose 的 `prod` profile 在本机运行生产环境。

| 服务 | 端口 | 说明 |
| --- | --- | --- |
| `nextjs` | `3000` | 前端和 Next.js API |
| `langgraph` | `8000` | 智能分析服务 |
| `chanmama-sync` | `8900` | 蝉妈妈采集服务 |
| `mysql-readonly` | `3307` | 本地商品和蝉妈妈数据 MySQL |
| `mysql-agent` | `3308` | Agent 业务库 |
| `redis` | `6379` | 缓存和任务状态 |
| `milvus` | `19530` | 向量检索 |

## 首次检查

只想检查源码时，从[本地复测](docs/RELEASE.md#本地复测)开始。Python 和前端可分别验证，浏览器用例需要本机安装 Chrome。无需启动数据库、配置模型账号或运行同步任务。

## 独立环境启动

先阅读[部署准备](docs/OPERATIONS.md#部署准备)。在仓库根目录运行 `docker compose --profile prod config --quiet`，检查服务定义和变量提示。确认数据库、凭据和采集范围已配置后再运行下方命令。它会启动实际服务和后台任务。

```powershell
docker compose --profile prod up -d --build
```

常用访问地址：

- 前端登录页：http://127.0.0.1:3000/login
- LangGraph 文档：http://127.0.0.1:8000/docs
- 蝉妈妈健康检查：http://127.0.0.1:8900/health

## 蝉妈妈数据

当前蝉妈妈模块已经覆盖：

- 每日前一日热销商品榜，按 17 个业务分组采集。
- 爆款视频榜，按日期和业务分组生成快照。
- 达人画像库，按最新状态维护，不按日期做榜单。
- 店铺干净榜，按官方类目展示，业务分组仅作为采集来源追溯。
- 直播榜单和基础状态采集。

详细口径见 [docs/CHANMAMA.md](docs/CHANMAMA.md)。

## 运维和发布

- 运维手册：[docs/OPERATIONS.md](docs/OPERATIONS.md)
- 自动测试与发布流程：[docs/RELEASE.md](docs/RELEASE.md)
- 变更记录：[CHANGELOG.md](CHANGELOG.md)

## 仓库维护规则

- `master` 是公开源码主线，推送和拉取请求会自动检查 Python 服务、前端构建与会话隔离。
- 大功能使用 `codex/<topic>` 分支。
- 请基于最新主线开发，不要将旧提交、旧标签和本地备份推回公开仓库。
- 不提交 `.env`、cookie、session、token、数据库 dump、采集截图和临时日志。
- 重要功能必须同时维护代码、验收结果和文档。
