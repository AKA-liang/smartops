# A.1 抓包分析结论

## 关键发现

### 1. 认证机制
- **没有 sign/collect 签名参数**（那是移动端 App 的机制）
- Web 版使用 JWT token（Cookie 中的 `token` 字段）
- 请求头：`x-client-hash`, `x-client-id`, `x-client-version: 1`, `x-encrypt-version: 2`, `x-platform-id: 10000`
- 登录接口：`POST /v1/access/token`

### 2. 响应加密分类

| 模式 | API 示例 | 说明 |
|------|----------|------|
| 明文 JSON | `/v1/user/info`, `/v1/search/condition/list`, `/v2/product/associate` | 无加密 |
| Base64 编码 | **`/v5/home/author/search`** (达人搜索) | 直接 base64 decode 即得明文 JSON |
| AES 加密 | `/v6/product/search`, `/v1/product/day30VolumeTrend` | `is_encrypt:true`，需 AES 解密 |

### 3. 业务 API 端点

#### 达人模块
- `GET /v5/home/author/search` — 达人搜索（Base64 编码）
- `GET /v5/home/author/hand/write/list` — 达人榜单
- `GET /v1/home/author/associate` — 达人关联搜索

#### 商品模块
- `GET /v6/product/search` — 商品搜索（AES 加密）
- `GET /v5/product/fuzzyCategory` — 商品分类
- `GET /v2/product/associate` — 商品关联
- `GET /v1/product/categoryV7` — 商品品类
- `GET /v1/pallets/product/day30Chart` — 30天销量图表
- `GET /v1/product/day30VolumeTrend` — 30天销量趋势（AES加密）

#### 店铺模块
- `GET /v1/sell/config/list` — 店铺配置列表

#### 直播/视频
- `GET /v1/home/live/room/one` — 直播推荐
- `GET /v1/home/live/room/info` — 直播间详情
- `GET /v1/home/live/room/status` — 直播间状态
- `GET /v1/product/new/aweme/list` — 短视频列表

#### 达人详情
- `GET /v1/product/new/author/analysis` — 达人带货分析
- `GET /v1/product/new/author/chart` — 达人带货图表
- `GET /v1/product/new/author/volumeTop3` — 达人销量Top3
- `GET /v1/product/new/author/distributed` — 达人分销数据

### 4. 结论：路线调整

**Web 版不需要逆向 sign/collect！** 只需要：
1. 用 Cookie（JWT token）认证
2. v5 达人 API 只需 base64 decode
3. v6 商品 API 需 AES 解密（`x-encrypt-version: 2`）
4. 部分 API 完全明文

下一步应直接尝试用 Python+requests 携带登录后的 Cookie 请求达人搜索 API。
