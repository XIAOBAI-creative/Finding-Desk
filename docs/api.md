# API 与字段字典

[OpenAPI 3.1](openapi.json) 包含完整的请求约束与响应结构。[五条请求与实际返回示例](examples.json) 使用交接包 A 的原始字节。示例中的 request 对象用于阅读，复现固定摘要请直接读取 tests/fixtures/A.json。修改空格或换行会改变摘要。

浏览器访问 http://127.0.0.1:8765 下的同源接口。每次启动先读取首页的 csrf-token 元数据。写入携带同源 Origin 和 X-CSRF-Token。只使用 application/json，POST 直接传文件字节，PATCH 传两个字段。无跨域访问。两种模式都通过这五条本机路由。

| 方法和路径 | 输入 | 成功返回 |
|---|---|---|
| POST /api/v1/imports | 单个 UTF-8 报告 | 首次 202 和待处理 ID，重传已有终态 200 和原回执 |
| GET /api/v1/imports/{id} | 64 位小写十六进制摘要 | 200，PENDING 或终态。原文件过期仍可查历史回执 |
| GET /api/v1/dashboard | 无参数 | 200，rev、summary、items、trend |
| PATCH /api/v1/findings/{fid} | `{"status":"IN_PROGRESS","expected_version":1}` | 200，已更新的完整记录 |
| GET /api/v1/findings/{fid}/events | 可选 `?before=21` | 200，id、events、next_before。按版本降序最多 20 项，游标指向上一页最后版本，下一页排除该版本 |

## 字段

| 对象 | 字段 | 含义 |
|---|---|---|
| 输入 | schema_version、observed_at、findings | 整数 1，真实 UTC 秒且不晚于服务端，1–25 个组合。最多 65,536 字节，无 BOM 或重复 JSON 键 |
| 输入行 | asset_id、rule_id、severity | app-01 至 app-06，SIM-01 至 SIM-08，CRITICAL、HIGH、MEDIUM 或 LOW。组合不可重复 |
| 记录 | id、asset_id、asset_name、owner、rule_id、rule_name | id 形如 app-01.SIM-01。名称和团队来自 [固定目录](../src/finding_desk/domain/catalog.json)。服务端保留中文规则名，界面提供英文翻译 |
| 记录 | severity、status、version | 当前级别，OPEN → IN_PROGRESS → RESOLVED，首次创建版本 1。按版本再按流转顺序校验。只有更晚观测能重开 |
| 记录 | first_seen、last_seen、resolved_at、last_import_id | 首次和最近有效观测，解决提交时刻或 null，最后生效批次。重开清空当前解决时间 |
| 事件 | version、kind、at、actor、before、after、import_id | 类型为 CREATED、REFRESHED、REOPENED、STARTED、RESOLVED。at 取服务端时间。执行者为 importer 或 operator。前后只保留 status、severity，创建前为 null，人工操作批次为 null |
| 回执 | id、state、finished_at、counts、errors、alert | PENDING 只有前两项。COMPLETED 的四项计数之和等于行数。REJECTED 的 counts 为 null，最多五个错误，提醒为 NONE |
| 计数 | created、refreshed、reopened、ignored | 新建，较新观测刷新，解决后重开，旧值或相同观测忽略 |
| 提醒 | state、count、ids | NONE、PREVIEW、READY、SENDING、SENT、FAILED、UNKNOWN。命中 ID 升序。等级快照和领取时间是内部字段 |
| 总览 | rev、summary、items、trend | 业务修订号，四项统计，最多 48 条现状，最近 30 个点升序。记录按级别降序、最近观测降序、ID 升序 |
| 统计 | total、active、urgent、resolved | 总数、未解决、未解决中 HIGH 加 CRITICAL、已解决。趋势另含 rev 和 at，纯忽略与拒绝不会增加点 |

## 错误

统一示例如下。只返回预先定义的消息和字段，不回显非法内容。row 从 1 起。拒绝回执的 errors 数组复用内层对象。

```json
{"error":{"code":"VERSION_CONFLICT","message":"Record updated. Refresh before editing.","field":"expected_version","row":null},"request_id":"example"}
```

| HTTP | 处理 |
|---|---|
| 400、413、415、422 | 检查 JSON 与参数、字节数、媒体类型及字段。校验失败不落盘 |
| 403、429 | 检查本机令牌、临时权限或限流。代理保留网关状态码 |
| 404 | 当前环境中没有该记录或批次 |
| 409 | VERSION_CONFLICT 时读取最新版本。INVALID_TRANSITION 时检查下一步操作 |
| 502、503 | 上游重定向或异常、临时不可用、凭证失效、并发冲突重试耗尽。先查询现状 |

相同观测时刻出现不同严重度会在处理阶段得到 HTTP 200 的 REJECTED 回执，错误码 TIME_CONFLICT。它与接收时的 422 以及人工写冲突 409 分开处理。
