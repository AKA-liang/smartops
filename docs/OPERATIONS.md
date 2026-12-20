# SmartOps 运维手册

## 部署准备

1. 仅运行自动测试时请直接使用[测试说明](RELEASE.md#本地复测)。`prod` 配置包含数据库、迁移、采集和数据同步，启动前请确认目标和备份。
2. Compose 从仓库根目录的 `.env` 和当前进程读取变量。子目录的 [Web 示例](../agent-app/.env.example) 和 [服务端示例](../langgraph-service/.env.example) 用于核对配置项，不会自动合并到根目录。
3. 按 [Compose 文件](../docker-compose.yml) 配置独立的 `JWT_SECRET` 和数据库连接。按需核对 `READONLY_DB_URL`、`LOCAL_PRODUCT_DB_URL`、模型服务和采集账号。不要使用示例密码、真实业务库或生产账号验证安装。
4. 执行 `docker compose --profile prod config --quiet` 检查变量替换，不输出完整配置。配置能解析不代表账号可用。检查宿主机端口占用和访问范围，尤其是数据库、缓存和管理接口。

## 启动与检查

启动或更新：

```powershell
docker compose --profile prod up -d --build
```

查看服务：

```powershell
docker compose --profile prod ps
```

查看资源：

```powershell
docker info --format "CPUs={{.NCPU}} MemTotal={{.MemTotal}}"
docker stats --no-stream
```

## 健康检查

```powershell
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:3000/login).StatusCode
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/docs).StatusCode
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8900/health).Content
```

预期：

- `3000/login` 返回 `200`
- `8000/docs` 返回 `200`
- `8900/health` 返回 `{"status":"ok"}`

## 蝉妈妈验收

```powershell
docker compose --profile prod exec -T chanmama-sync python service/acceptance_check.py
```

必须看到：

```text
ACCEPTANCE_CHECK=PASS
```

重点检查项：

- 最新热销榜日期等于北京时间昨天。
- 最新热销榜覆盖 17 个业务分组。
- 爆款视频、达人、店铺、直播计数字段无负数。
- 店铺干净榜无重复店铺，排名连续。
- session 文件存在。

## 常见问题

### Docker Desktop 显示 0 CPU 或 0GB

优先以命令行为准：

```powershell
docker info --format "CPUs={{.NCPU}} MemTotal={{.MemTotal}}"
docker stats --no-stream
```

如果 Docker Desktop UI 显示异常但命令行正常，通常是 Dashboard 采样问题。

### Docker 可用内存偏小

检查 Windows 用户目录下的 `.wslconfig`。当前建议：

```ini
[wsl2]
memory=20GB
processors=20
swap=8GB
localhostForwarding=true
```

修改后需要退出 Docker Desktop，执行：

```powershell
wsl --shutdown
```

再重新打开 Docker Desktop。

### 内网数据库不可访问

如果切换到外部网络，依赖内网库的同步服务可能暂无数据。恢复内网连接后再验证，不要误判为采集逻辑失败。

### GitHub 推送不稳定

如果 `github.com:443` 连接失败，先确认网络：

```powershell
Test-NetConnection github.com -Port 443
Invoke-WebRequest -UseBasicParsing https://github.com
```

不要把 token 写入 remote URL。
