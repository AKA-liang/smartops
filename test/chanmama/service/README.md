# 蝉妈妈采集服务

这是独立的 Python FastAPI 服务，生产容器名为 `smartops-chanmama-sync-1`，端口为 `8900`。

## 启动

本机生产环境通过 Docker Compose 启动：

```powershell
docker compose --profile prod up -d --build chanmama-sync
```

本地开发可直接运行：

```powershell
cd test/chanmama
python -m service.server
```

## 常用接口

- `GET /health`
- `GET /sync/status`
- `POST /sync/product-rank`

## 验收

```powershell
docker exec smartops-chanmama-sync-1 python service/acceptance_check.py
```

预期输出：

```text
ACCEPTANCE_CHECK=PASS
```

## 数据库

生产默认连接：

```text
mysql+pymysql://root:root_pass@mysql-readonly:3306/chanmama
```

重要表：

- `chanmama_product_rank`
- `chanmama_product`
- `chanmama_aweme`
- `chanmama_aweme_rank`
- `chanmama_daren`
- `chanmama_shop`
- `chanmama_shop_rank`
- `chanmama_shop_clean_rank`
- `chanmama_live`
- `chanmama_sync_log`

更多口径说明见 [../../../docs/CHANMAMA.md](../../../docs/CHANMAMA.md)。
