# Changelog

## 2026-12-20

- 公开源码从清理后的快照开始，后续推送和拉取请求自动运行 Python 与前端检查。
- 修复切换会话后保存新消息时混入上一会话内容的问题。本次未修改已存储的消息。
- 更新日期范围测试，修复搜索维护脚本的语法错误和重复插入问题。

## 2026-06-18 蝉妈妈数据治理

### Added

- 新增蝉妈妈爆款视频、达人、店铺、直播 API 和前端 tab。
- 新增 `chanmama_aweme_rank` 每日爆款视频快照。
- 新增 `chanmama_shop_clean_rank` 店铺干净榜，避免同一店铺因多个采集入口重复展示。
- 新增采集验收脚本 `test/chanmama/service/acceptance_check.py`。
- 新增自动登录和 token 刷新能力。

### Changed

- 将 17 个分类统一命名为业务分组，不再称为官方二级分类。
- 达人页改为达人画像库，不再按日期筛选。
- 达人顶部指标改为达人总数、有效 GMV 达人数、GMV 中位数、直播活跃达人。
- 店铺页改用官方类目展示，业务分组仅作为采集来源追溯。
- Next.js Docker 构建改用本地 Prisma CLI 和 Prisma 镜像源，降低构建失败率。
- 蝉妈妈生产容器增加 Chromium、Playwright、session volume 和 cooldown 配置。

### Fixed

- 修复店铺金额字段映射，优先读取 `total_amount_30_text_cmm_ind`。
- 修复达人 GMV、销量负数哨兵值参与统计的问题。
- 修复爆款视频 tab 顶部统计复用热销商品口径的问题。

### Verified

- `docker exec smartops-chanmama-sync-1 python service/acceptance_check.py` 通过。
- `3000/login`、`8000/docs`、`8900/health` 均返回正常。
- 热销榜最新日期 `2026-06-17`，覆盖 17 个业务分组。
- 店铺干净榜 `2026-06-17` 为 10 个唯一店铺，销售额不再全为 0。
