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
node --test tests/lint.test.cjs
npm run build
node --test tests/chat.test.cjs
cd ..
```

### 怎么判断前端检查通过

[工作流](../.github/workflows/ci.yml) 在 `agent-app/` 使用 Node.js 24。网页运行时仍为 Next.js 14 和 React 18。代码检查由 ESLint 10 单独执行，配置见 [eslint.config.mjs](../agent-app/eslint.config.mjs)。`npm run build` 会先运行 `npm run lint`，检查失败时不会开始打包。仅排查代码规则时，在应用目录执行 `npm run lint` 即可。

| 步骤 | 结果与排查方法 |
| --- | --- |
| 安装 | `npm ci` 从锁文件全新安装。在更新检查工具后可以用 `npm ci --strict-peer-deps` 和 `npm ls eslint` 检查插件对 ESLint 版本的要求。安装失败应先核对 Node.js、npm 和锁文件，不要强制忽略冲突 |
| 生成和类型 | 先运行 `npm run db:generate`，再运行 TypeScript 检查。找不到 Prisma 客户端时检查生成日志和安装脚本权限，此步骤无需连接业务库或写入数据 |
| 规则验证 | `node --test tests/lint.test.cjs` 在内存中检查示例代码。应识别匿名导出、缺失图片说明、列表缺少 key、条件调用 Hook、同步脚本与未使用变量六类问题 |
| 构建 | 核对代码检查、编译、类型检查和静态页面生成均完成。若规则报错，查看第一个文件和行号，再运行单独的 lint 命令复现 |
| 会话 | `node --test tests/chat.test.cjs` 使用已构建的页面和真实中间件。切换会话后连续提问两次，核对每次只保存新增消息，刷新后顺序一致且没有重复。找不到可执行文件时检查 Chrome 的安装位置 |

**更新依赖时的兼容性检查**。当前 import、jsx-a11y 和 react 三个插件声明的 ESLint 支持范围仍止于 9。为避免把旧版引擎带回安装树，`package.json` 仅在 `eslint-config-next` 下指定三者共用根版本。升级时先跑上面的规则验证，再对整个 `src/` 执行检查。插件正式支持当前版本后，移除相应覆盖并重建锁文件，再用严格安装复测。

React 18 项目保留原有的 Hooks 调用顺序与依赖数组检查，未引入 React Compiler 的额外规则。更换 React 版本时应重新评估这一范围。浏览器测试使用临时凭据和本地响应，仅覆盖页面会话逻辑。实际模型、线上数据库和部署配置需要独立验收。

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
