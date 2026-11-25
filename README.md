# BandKey DataCenter

在本目录使用 Python 3.10+ 安装和启动服务。

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# 编辑 .env 后运行
set -a
source .env
set +a
.venv/bin/uvicorn app.main:app
```

BandKey 使用独立的 MySQL 数据库 `bandkey`。服务默认连接 `bandkey`，部署配置通过 `BANDKEY_DB_NAME` 显式指定，应用连接使用 UTC。MySQL 版本需为 8.0.16 或以上。

首次部署时，用有建库权限的账号按顺序执行：

```sh
mysql -u migration_user -p < sql/000_database.sql
mysql -u migration_user -p bandkey < sql/001_users.sql
mysql -u migration_user -p bandkey < sql/002_bandkey.sql
```

已有 `bandkey` 数据库时，只执行尚未应用的迁移。将应用账号的权限限定在 `bandkey` 数据库。

## 客户端验签

除 Apple 回调外，业务 API 要求配置 `BANDKEY_CLIENT_APP_SECRET`。将 query 和 URL 编码表单参数合并（表单覆盖同名 query），移除 `sign`，按键名排序并用 `&` 连接 `key=value`，末尾追加 `app_secret=<密钥>`，计算 UTF-8 字符串的 MD5 十六进制摘要作为 `sign`。配置了 `BANDKEY_CLIENT_APP_ID` 时，请求需要匹配的 `app_id`。

请求携带 `nonce` 和公共参数 `token`。现有 iOS 词库 GET 只需 `nonce`、`sign` 和已配置的 `app_id`。写请求带请求体时，把原始请求体的 SHA-256 小写十六进制摘要作为 query 参数 `body_sha256` 一同签名。客户端应发送计算摘要时的同一份序列化字节。

私有接口还需要 `Authorization: Bearer <session_token>`。公共参数 `token` 只参与应用验签，`nonce` 当前只校验非空，会话凭据和恢复密钥通过 HTTPS 传输。业务和健康检查成功时，响应体统一返回 `{"code":200,"data":...,"message":""}`。创建账户的 HTTP 状态仍为 201。

## 接口

下列路径均以 `/api/bandkey` 开头。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| POST | `/users` | 创建账户，JSON 可传 `display_name`，返回 UUID、会话令牌和一次性展示的恢复密钥 |
| POST | `/users/session` | 提交 `recovery_key` 登录原账户，可用于换设备或会话过期后恢复 |
| GET / PATCH / DELETE | `/users/me` | 查看、更新昵称或软删除账户。删除时撤销该用户的全部会话 |
| POST | `/users/me/session/rotate` | 轮换当前会话令牌 |
| DELETE | `/users/me/session` | 注销当前会话 |
| GET | `/lexicon?version=...` | 返回补充词库的 `version`、HTTPS `url` 和可选 `count` |
| GET / PUT | `/wrong-words` | 读取或上传账户错词本 |
| GET | `/subscriptions` | 查询订阅及当前有效状态 |
| POST | `/subscriptions/apple/verify` | 提交 `signed_transaction_info`，用于购买或恢复 |
| POST | `/subscriptions/apple/notifications` | 接收 Apple Server Notifications V2 的 `signedPayload` |

### 词库和错词同步

通过 `BANDKEY_LEXICON_VERSION`、`BANDKEY_LEXICON_URL` 和可选 `BANDKEY_LEXICON_COUNT` 发布补充词库。外部文件使用现有 iOS 支持的 TSV 或 QINGJIAN 格式，发布新内容时更换版本和文件 URL。客户端比较版本，同版跳过下载。

错词读取与上传均使用 `revision` 和 `items`。初始版本是 0。词条沿用 Swift 的 `text`、`hint`、`exams`、`added_at`、`last_typed`、`review_count`，时间为 Unix 秒。PUT 提交上次读取的版本和完整列表，删词时从列表移除该项。服务端对旧版本的不同内容返回 409，客户端重新读取后合并重传。同一份列表重复提交会返回当前版本。

### Apple 订阅

配置 Bundle ID、环境（Production 或 Sandbox）、生产环境 App Apple ID、逗号分隔的 Apple 根证书 DER 路径和订阅商品 ID 白名单。StoreKit 购买时把账户 UUID 作为 `appAccountToken`。服务端校验 Apple 签名和交易归属，按环境和原始交易 ID 更新订阅，以过期及撤销时间计算当前权益。当前支持自动续期订阅的交易状态，续订意向和宽限期状态尚未接入。

账户当前使用恢复密钥登录，会话有效期为 30 天。iOS 的账户、StoreKit 和错词同步接入需在客户端完成，补充词库接口已匹配现有客户端协议。
