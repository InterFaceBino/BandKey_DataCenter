# BandKey DataCenter

生产 API 入口为 https://acetype.baixiongpang.com，Swagger 路径为 `/docs`。

在本目录使用 Python 3.10+ 安装和启动服务。

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# 编辑 .env 后运行
.venv/bin/uvicorn app.main:app
```

应用启动时读取仓库根目录的 `.env`，与启动目录无关。宝塔或进程中已设置的环境变量优先。生产环境在服务器上单独保存 BandKey 配置，部署不提交 `.env`。

BandKey 使用独立的 MySQL 数据库 `bandkey`。服务默认连接 `bandkey`，部署配置通过 `BANDKEY_DB_NAME` 显式指定，应用连接使用 UTC。支持 MySQL 5.7.40。会话创建时由应用设置有效期，MySQL 8.0.16 及以上的新库还会通过 `CHECK` 校验有效期。

首次部署时，用有建库权限的账号按顺序执行：

```sh
mysql -u migration_user -p < sql/000_database.sql
mysql -u migration_user -p bandkey < sql/001_users.sql
mysql -u migration_user -p bandkey < sql/002_bandkey.sql
mysql -u migration_user -p bandkey < sql/003_module_commerce.sql
mysql -u migration_user -p bandkey < sql/004_one_time_commerce.sql
mysql -u migration_user -p bandkey < sql/005_module_catalog_names.sql
mysql -u migration_user -p bandkey < sql/006_user_lexicons.sql
mysql -u migration_user -p bandkey < sql/007_user_color_configurations.sql
```

旧库升级时先停止应用。如果旧库仍使用原始主键，先执行自增主键迁移，再执行 UUID 迁移。已经完成自增主键迁移的旧库只执行第二条命令。全新部署使用上面的建表脚本即可。

```sh
mysql -u migration_user -p bandkey < sql/upgrades/add_bandkey_ids.sql
mysql -u migration_user -p bandkey < sql/upgrades/use_uuid_user_ids.sql
```

已有 UUID 用户表的部署也需执行 `sql/006_user_lexicons.sql` 以启用个人词库。

用户业务标识统一为 `user_id`。数据库中，用户及会话、身份、恢复密钥、错词本、订阅和模块解锁的用户关联均使用 `BINARY(16)` UUID。API 返回标准 UUID 字符串，兼容字段 `id` 返回同一个 UUID。自增 `id` 是表内记录主键。会话令牌、恢复密钥、Apple 商品和交易 ID 沿用各自格式。可以用以下查询统计每个用户的 Apple 订阅数。UUID 的文本转换兼容 MySQL 5.7.40。

```sql
SELECT LOWER(CONCAT_WS('-', SUBSTR(HEX(user_id), 1, 8),
    SUBSTR(HEX(user_id), 9, 4), SUBSTR(HEX(user_id), 13, 4),
    SUBSTR(HEX(user_id), 17, 4), SUBSTR(HEX(user_id), 21, 12))) AS user_uuid,
    COUNT(*) AS subscription_count
FROM apple_subscriptions
GROUP BY user_id;
```

将应用账号的权限限定在 `bandkey` 数据库。

## 当前数据库结构

当前部署的 `bandkey` 有 6 张表，共 34 个字段。新库的表结构和中文字段注释以 [001_users.sql](sql/001_users.sql) 和 [002_bandkey.sql](sql/002_bandkey.sql) 为准。

| 表 | 字段数 | 用途 |
| --- | ---: | --- |
| `users` | 6 | 账户 UUID、显示名称和软删除时间 |
| `user_identities` | 5 | 外部身份提供方和用户标识 |
| `user_sessions` | 6 | 刷新令牌哈希、会话有效期和撤销时间 |
| `wrong_word_books` | 4 | 每个用户的错词本版本和 JSON 词条列表 |
| `apple_subscriptions` | 10 | 按交易环境和原始交易 ID 保存 Apple 订阅状态，时间戳为 Unix 毫秒 |
| `user_recovery_keys` | 3 | 每个用户的账户恢复密钥哈希 |

已有这 6 张表且关联字段已使用 `BINARY(16)` UUID 的环境可以直接使用当前 DataCenter。中文注释可以通过下列查询单独核对。

```sql
SELECT TABLE_NAME, COUNT(*) AS total_columns,
       SUM(COLUMN_COMMENT <> '') AS commented_columns
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = 'bandkey'
GROUP BY TABLE_NAME
ORDER BY TABLE_NAME;
```

## 客户端验签

除 Apple 回调外，业务 API 要求配置 `BANDKEY_CLIENT_APP_SECRET`。将 query 和 URL 编码表单参数合并（表单覆盖同名 query），移除 `sign`，按键名排序并用 `&` 连接 `key=value`，末尾追加 `app_secret=<密钥>`，计算 UTF-8 字符串的 MD5 十六进制摘要作为 `sign`。配置了 `BANDKEY_CLIENT_APP_ID` 时，请求需要匹配的 `app_id`。

公共查询参数 `platform` 标识客户端平台，取值为小写 `ios` 或 `android`。传入时须和 `app_id` 等字段一起参与签名计算，旧客户端可省略。

请求携带 `nonce` 和公共参数 `token`。现有 iOS 词库 GET 只需 `nonce`、`sign` 和已配置的 `app_id`。写请求带请求体时，把原始请求体的 SHA-256 小写十六进制摘要作为 query 参数 `body_sha256` 一同签名。客户端应发送计算摘要时的同一份序列化字节。

私有接口还需要 `Authorization: Bearer <session_token>`。创建用户时，客户端生成 UUID 并作为查询参数 `token` 传入，服务端将它保存并返回为 `user_id`。已有账户继续使用原有 UUID。公共参数 `token` 也参与应用验签，`nonce` 当前只校验非空，会话凭据和恢复密钥通过 HTTPS 传输。业务和健康检查成功时，响应体统一返回 `{"code":200,"data":...,"message":""}`。创建账户的 HTTP 状态仍为 201。

访问 `/docs` 时浏览器会要求输入 Swagger 账号和密码，默认均为 `bandkey`。
`/openapi.json` 使用同一认证。部署可用 `BANDKEY_SWAGGER_USERNAME` 和 `BANDKEY_SWAGGER_PASSWORD` 覆盖默认值。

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

### 账户词库同步

- `GET /api/bandkey/lexicon/sync` 返回 `data.base` 和 `data.personal`。基础库包含公共版本、HTTPS 文件地址和词条数，使用基础词库发布配置。个人库包含当前账户的 `user_id`、`revision`、`upserts` 和 `deleted_words`。首次读取的个人库修订号为 0。
- `PUT /api/bandkey/lexicon/personal` 接收同样的个人库字段，上传个人变更的完整快照。`user_id` 是登录账户的 UUID，`revision` 是上次读取的修订号。`upserts` 每项是一行无表头 TSV，第一列是词条。`deleted_words` 每项是要屏蔽的词条。成功返回保存后的个人库。修订冲突返回 409，客户端需重新拉取并合并自己的修改。
- 两个同步接口均需要应用签名和 Bearer 会话。上传时服务端校验请求的 `user_id` 和会话所属账户一致。
- 客户端按基础版本替换公共快照，然后覆盖个人新增或修改的词条，最后应用个人删除标记。基础库升级后仍应用同一账户的删除标记。切换账户时，加载新账户的个人快照。

### 词库和错词同步

通过 `BANDKEY_LEXICON_VERSION`、`BANDKEY_LEXICON_URL` 和可选 `BANDKEY_LEXICON_COUNT` 发布补充词库。外部文件使用现有 iOS 支持的 TSV 或 QINGJIAN 格式，发布新内容时更换版本和文件 URL。客户端比较版本，同版跳过下载。

基础词库通过 `GET /api/bandkey/lexicon/base` 下发版本、HTTPS 下载地址和可选词条数。分别配置 `BANDKEY_BASE_LEXICON_VERSION`、`BANDKEY_BASE_LEXICON_URL` 和 `BANDKEY_BASE_LEXICON_COUNT`。基础库和补充库独立发布。现版客户端仍使用随包基础库，补充更新继续请求 `/api/bandkey/lexicon`。

每个词库维护独立的历史目录。目录下按 `1.0`、`2.0`、`3.0` 等版本存放变更，每个版本至少提供以下一个 UTF-8 文件。

- `upsert.tsv` 存放新增或更新的完整 TSV 行，无表头，第一列是词条。同一词条以去掉首尾空白后的第一列精确匹配。
- `delete.txt` 每行填写一个待删除词条。删除在本版本的新增和更新之后生效，后续版本可显式重新加入该词。

首次迁移时，将现有完整词库保存为起始版本的 `upsert.tsv`。如果源文件是 QINGJIAN，先转换为客户端支持的 TSV。发布前执行：

```sh
python3 scripts/build_lexicon.py path/to/lexicon-history dist/lexicon.tsv
```

脚本按数字版本顺序累计变更。若 `1.0` 收录某词而 `3.0` 删除该词，`3.0` 的完整 TSV 就会移除它。上传生成的 TSV 到新版本的 HTTPS 地址，并用脚本输出的 `version` 和 `count` 更新对应词库的环境变量。基础库和补充库分别构建。需要从两份已发布的词库中都移除的词，应在各自的版本历史中标记删除。客户端应用更新时需替换对应词库的旧下载内容，使本地结果与新快照一致。


错词读取与上传均使用 `revision` 和 `items`。初始版本是 0。词条沿用 Swift 的 `text`、`hint`、`exams`、`added_at`、`last_typed`、`review_count`，时间为 Unix 秒。PUT 提交上次读取的版本和完整列表，删词时从列表移除该项。服务端对旧版本的不同内容返回 409，客户端重新读取后合并重传。同一份列表重复提交会返回当前版本。

### Apple 订阅

配置 Bundle ID、环境（Production 或 Sandbox）、生产环境 App Apple ID、逗号分隔的 Apple 根证书 DER 路径和订阅商品 ID 白名单。StoreKit 购买时把账户 UUID 作为 `appAccountToken`。服务端校验 Apple 签名和交易归属，按环境和原始交易 ID 更新订阅，以过期及撤销时间计算当前权益。当前支持自动续期订阅的交易状态，续订意向和宽限期状态尚未接入。

账户当前使用恢复密钥登录，会话有效期为 30 天。iOS 的账户、StoreKit 和错词同步接入需在客户端完成，补充词库接口已匹配现有客户端协议。

### 模块商品和解锁

已有 UUID 表结构的数据库依次执行 003 至 005。已完成 004 的环境先执行 `sql/005_module_catalog_names.sql` 再启动新版应用。

六个键盘自定义模块、错词复习（`learning`）、一周重点（`stats`）和五个付费考试词包均为 ¥3 一次性解锁。全量买断包 `full_bundle` 为 ¥28，一次授予上述 13 项。托福和雅思基础词表免费。

在 App Store Connect 创建对应的非消耗型商品后，把实际商品 ID 和 `module_key` 写入 `commerce_products`。全量买断商品只登记为 `full_bundle`，包含项由 `commerce_bundle_modules` 定义。实际支付价格由 App Store 决定。若先前给 `stats` 登记过订阅商品 ID，切换时使用新建的非消耗型商品 ID。

- `GET /api/bandkey/modules` 返回当前账户的模块、商品 ID、参考价和解锁状态。
- `POST /api/bandkey/subscriptions/apple/unlocks/verify` 接收 `signed_transaction_info`。客户端购买时使用账户 UUID 作为 `appAccountToken`。
- Apple 通知沿用 `POST /api/bandkey/subscriptions/apple/notifications`。一次性解锁取决于有效购买记录，订阅解锁取决于未撤销且未过期的订阅。

#### Android 接入

Android 使用相同的账号会话和客户端签名规则，调用 `GET /api/bandkey/modules?platform=android`，将 `platform` 一并参与签名。接口返回同一份模块目录和该账号的解锁状态，包括通过 Apple 验单获得的有效模块和套餐权益。Android 暂无购买入口，各模块返回 `purchase_available: false` 和空的 `product_ids`。客户端使用 `unlocked` 决定能否进入功能，使用 `purchase_available` 决定是否显示购买按钮。

原有请求省略 `platform` 时，响应格式保持兼容。显式传 `platform=ios` 时返回 Apple 商品 ID 和购买可用状态。基础词库、补充词库和错词本接口共用现有跨平台签名协议。


模块目录统一使用 `module_code`，商品使用 `sku_code`，全量买断包使用 `bundle_code`。模块 API 返回 `module_code` 和 `sku_codes`，同时保留已有的 `module_key` 和 `product_ids` 字段。Apple 交易数据仍使用其原有的 `product_id`。SQL 视图 `module_catalog`、`module_skus` 和 `module_bundle_members` 提供统一的查询名称，业务标识值和现有交易关联保持兼容。

### 账户颜色配置

`PUT /api/bandkey/users/me/color-configuration` 上传完整配置，提交 `preset_id` 和按模块标识、颜色角色分组的 `modules`。每个颜色包含范围为 0 到 1 的 `red`、`green`、`blue` 和 `alpha`。空模块清除其颜色覆盖，缺失的角色使用客户端默认色。

`GET /api/bandkey/users/me/color-configuration` 读取当前账户已保存的配置，无记录时 `data` 为 `null`。两种请求均使用客户端签名和 Bearer 会话。已有部署需执行 `sql/007_user_color_configurations.sql`。

### 数据库基础词库

新客户端可通过已签名的 `GET /api/bandkey/lexicon/base/content` 直接读取 JSON，响应包含 `version`、`count` 和完整 `items`。每项为一个包含词条及其附加字段的字符串，字段之间以制表符分隔。

执行 `sql/008_base_lexicon.sql` 并在服务端设置 `BANDKEY_LEXICON_PUBLISHER_TOKEN` 后，发布人员可使用 `POST /api/bandkey/lexicon/base/releases` 上传 JSON。请求需带应用签名和 `Publisher-Token` 请求头。上传 `version`、`previous_version`、`upserts` 和 `deleted_words`，首次发布时 `previous_version` 为 `null`。每次发布从上一个快照累积变更，同一版本内删除最后应用。个人词库继续使用现有按账户隔离的 JSON 接口。旧版客户端的基础词库下载接口仍按原协议提供。
