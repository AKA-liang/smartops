# 蝉妈妈模块说明

## 当前目标

蝉妈妈模块用于每天低频、低速、稳定采集前一日数据，并沉淀到本地 MySQL `chanmama` 库，供前端页面和后续趋势分析使用。

第一版目标是可用、透明、可追溯，不假装拿到了官方完整分类树。

## 每日任务顺序

默认从北京时间凌晨 1 点开始，按模块串行执行，避免多个模块同时打接口。

推荐顺序：

1. 热销商品榜
2. 爆款视频
3. 达人
4. 店铺
5. 直播

采集原则：

- 先小批量验证，再扩到 3、6、17 个业务分组。
- 遇到限流或登录失效进入 cooldown，不继续扩量。
- 每个模块之间保留 10 到 20 分钟随机等待。
- token 低于阈值时自动登录或刷新；失败只重试一次。

## 分类口径

当前 17 个分类统一称为业务分组，不称为官方二级分类。

业务分组用于采集入口和粗粒度分析。字段含义：

- `category_group`：业务分组。
- `category_source`：分类来源，可为 `keyword`、`product_rank`、`manual_map`。
- `category_confidence`：分类置信度。
- `category_version`：分类版本。

默认置信度：

- 来自热榜商品继承分类：`0.90`
- 来自关键词采集分类：`0.70`
- 人工映射修正：`1.00`

如果后续逆向拿到官方类目树，再新增官方类目字段，并用映射表校正历史业务分组。

## 数据模型口径

### 热销商品

- 主表：`chanmama_product_rank`
- 口径：`rank_date + category_group` 每组最多 Top100。
- 验收：17 个业务分组完整，排名连续。

### 爆款视频

- 原始表：`chanmama_aweme`
- 快照表：`chanmama_aweme_rank`
- 口径：按 `rank_date + category_group` 生成每日榜。
- v1 排名：`like_count DESC`，再用评论、分享、收藏兜底。

### 达人

- 主表：`chanmama_daren`
- 口径：达人画像库，只保留最新状态。
- 不按日期做榜单，通过 `updated_at` 表示更新时间。
- 负数或 `-2147483648` 等哨兵值视为无效值，不参与统计。

### 店铺

- 原始命中表：`chanmama_shop_rank`
- 干净榜表：`chanmama_shop_clean_rank`
- 口径：同一 `rank_date + shop_id` 只保留一条干净榜记录。
- 主展示分类使用官方类目字段，业务分组只作为采集来源追溯。
- 金额优先读取 `total_amount_30_text_cmm_ind`，销量优先读取 `total_volume_30_text_cmm_ind`。

### 直播

- 第一版只采集稳定返回的榜单、房间详情和状态字段。
- 按业务分组和日期保留快照，并保留原始 JSON 供后续修正。

## 服务和接口

服务地址：

- FastAPI：http://127.0.0.1:8900
- 健康检查：`GET /health`
- 状态：`GET /sync/status`

前端入口：

- http://127.0.0.1:3000/chanmama

页面 tab：

- 热销商品
- 爆款视频
- 达人
- 店铺
- 直播

## 安全注意

- 不要把蝉妈妈账号密码、cookie、session、GitHub token 写入仓库。
- `test/chanmama/capture/` 是运行时目录，必须保持 ignored。
- 登录失败和限流时不要无限重试。
- 把账号自动化当成低频生产任务，不当成高速爬取工具。
