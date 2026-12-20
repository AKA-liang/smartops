# 蝉妈妈采集实验目录

这个目录保留蝉妈妈逆向、采集服务和本地验证脚本。

当前主文档已经迁移到：

- [../../docs/CHANMAMA.md](../../docs/CHANMAMA.md)
- [../../docs/OPERATIONS.md](../../docs/OPERATIONS.md)

运行时数据、截图、session、cookie 和抓包文件不能提交到仓库。

关键目录：

- `service/`：FastAPI 采集服务、模型、schema、同步逻辑和验收脚本。
- `analysis/`：历史逆向分析记录。
- `capture/`：运行时 session 和采集缓存目录，已被 `.gitignore` 排除。

## 本地配置

浏览器实验和对比脚本从进程环境变量 CHANMAMA_COOKIES 读取已授权的 Cookie 字典，格式为 JSON 对象。缺少配置时脚本会在发起请求前退出。客户端标识由 CHANMAMA_CLIENT_HASH 和 CHANMAMA_CLIENT_ID 提供，未设置时不发送相应字段。仅在需要读取加密响应时才需要配置 CHANMAMA_ENCRYPTED_RESPONSE_KEY。

请使用自己的授权环境，勿在源码、提交记录、日志或示例配置中保存真实值。旧提交中的凭据应在对应服务端撤销。
