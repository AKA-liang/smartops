# 测试与发布

## 公开源码

`master` 是公开源码主线。2026-12-20 重新建立了公开提交起点。请从最新主线重新克隆，避免推送旧克隆中的分支、标签或备份。现有部署的版本以部署记录为准。

[GitHub Actions](../.github/workflows/ci.yml) 在推送到主线、提交拉取请求或手动触发时运行。检查使用临时测试数据，不需要生产凭据，不会登录第三方平台、同步数据或自动部署。

## 本地复测

在仓库根目录使用 Python 3.12 的独立虚拟环境。不要加载生产环境变量。

```powershell
python -m pip install -r langgraph-service/requirements.txt -r sync-worker/requirements.txt pytest pytest-asyncio
python -m pip check
python -Werror::SyntaxWarning -m compileall -q langgraph-service sync-worker test/chanmama
cd langgraph-service
python -m pytest -q tests ../sync-worker/test_sync_worker.py
cd ..
```

前端需要 Node.js 24 和 Chrome。浏览器测试会启动仅监听本机的临时服务，使用编译后的页面，在模拟接口下验证切换会话、连续提问和刷新后的消息。

```powershell
cd agent-app
npm ci
npm run db:generate
npx --no-install tsc --noEmit
npm run build
node --test tests/chat.test.cjs
cd ..
```

## 提交与推送

- 开发分支可使用 `codex/<topic>`。逐个列出要暂存的文件，禁止 `git add .`。
- 执行 `git diff --cached --check` 并审阅暂存差异。发现真实凭据、个人资料、会话或数据导出时，取消暂存并清理。已暴露的密钥应在签发处撤销或轮换。
- 使用 Git 凭据管理器或 GitHub CLI 登录。远端为 `https://github.com/AKA-liang/smartops.git`，不要在地址或提交内容中写入令牌。
- 推送后核对 Actions 中对应提交的两项检查。自动测试通过只说明已覆盖的场景通过。

## 独立部署验收

按[运维手册](OPERATIONS.md)准备独立环境。仅在获准部署后核对实际容器版本和服务状态，再执行以下检查。

```powershell
docker compose --profile prod exec -T chanmama-sync python service/acceptance_check.py
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:3000/login).StatusCode
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/docs).StatusCode
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8900/health).Content
```
