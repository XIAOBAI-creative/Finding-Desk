# 运行与排障手册

## 本地恢复

1. 浏览器一律使用 http://127.0.0.1:8765 。端口占用时先核实原进程并正常退出。只启动一个服务。重启服务后刷新页面获取新令牌。写入遇到 403 时检查 Host、Origin 和令牌。
2. 记录批次的完整 ID、环境和最后一次成功更新时间。导入超过 60 秒会停在 Still processing。用 Refresh status 查原批次，避免再次提交。切换页面后可以在同一标签页的导入窗口找回待查 ID。浏览器禁用会话存储时请先复制 ID。
3. 本机终端按批次 ID 查找 process、COMPLETED、REJECTED 或 REPLAY_REQUIRED。先查磁盘空间、权限、数据库锁和硬链接支持。已落盘未完成的文件会在启动时补处理。使用同一个 FD_DATA_DIR，指定摘要手动重放时运行 `python -m finding_desk.cli replay --id <64位小写摘要>`，尖括号内容替换为实际摘要。已有终态直接返回。不要手工覆盖文件。
4. INVALID_FIELD 指向不合规字段。TIME_CONFLICT 表示相同时间出现两个级别。DIGEST_MISMATCH 和 SIZE_MISMATCH 应核对原始样例，错误批次不能当成功。请使用新的合规合成报告。趋势不随纯忽略或拒绝增加。
5. 控制台显示 409 时查看最新值再决定下一步。503 保留上一次数据，检查本机服务、凭证或临时故障。不要直接修改 SQLite 来纠正状态。
6. 退出后备份整个数据目录和 demo/。将旧目录移至项目外即可开始新一轮，保留备份可恢复。源码包不带任何历史数据库。

## 构建与静态验证

从仓库根目录使用 Python 3.13 虚拟环境。下列命令仅安装依赖、准备文件和验证配置。依赖下载及 provider 初始化需要访问包仓库。已随交付提供 dist/api.zip 和 dist/import.zip。需要重新构建时先准备 wheelhouse/，再运行 build.py，构建步骤通过 --no-index 禁止联网。smoke_packages.py 在 Linux x86_64 下分别加载两个解压包。

```sh
python -m pip install -r requirements-mock.lock
python -m pytest -q
python -m pip download --only-binary=:all: --platform manylinux2014_x86_64 --implementation cp --python-version 3.13 --abi cp313 --no-deps -r requirements-lambda.lock -d wheelhouse
python scripts/build.py
python scripts/smoke_packages.py
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra init -backend=false -input=false
terraform -chdir=infra/modules/policies validate
python scripts/check_policies.py
terraform -chdir=infra validate
```

根模块完整 validate 尚待在允许 Terraform 与 provider 本地通信的环境完成。仅检查语法与策略不足以认定可上线。当前交付没有执行真实 plan、apply、销毁或云端请求。

## 权限清单

| 身份 | 允许范围 | 核对项 |
|---|---|---|
| 本机演示 | 仅本机网页。浏览器没有云凭证 | 无跨域、无任意 URL、无匿名写入口 |
| 签名代理 | 临时 profile，仅对指定 API 的 dev 阶段和五条路由 execute-api:Invoke | 只签固定 URI，不跟随重定向，登录失败不会回退本地 |
| API Lambda | 指定表 DEMO 分区 GetItem、Query、PutItem、UpdateItem。S3 仅条件 PutObject 及完整键前缀 ListBucket。只写自己日志 | 无 GetObject、DeleteObject 或 Publish。表按分区隔离，应用逻辑限制可改排序键 |
| 导入 Lambda | 读取本桶 incoming/*.json，读写目标表及 ConditionCheckItem，写自己的日志。仅开启时向唯一主题 Publish | 无源桶写权限。验证账号和来源 ARN，逐个核对事件桶、键、大小和摘要 |
| 维护 | 独立临时 profile，仅 InvokeFunction 指定导入函数 | 手动复核函数名，输入只含 action=replay 与摘要。只允许补领 READY |
| 部署 | 单独的沙箱身份，权限由管理员限定为本项目的资源及所需角色传递 | 不给运行角色创建资源权限，不复用生产资源或现有状态 |

Terraform 输出两份敏感标记的最小调用策略供管理员审阅，不自动绑定个人用户或订阅邮箱。IAM 策略内容可在 infra/modules/policies 中核对。真实角色是否具有其他继承权限必须在沙箱复核。

## 未执行的云端流程

- 先核对账号、区域、预算与提醒阈值、付费范围、到期清理时间和维护人。建议月预算 5 美元，通知 50%、80%、100%。评估预算延迟，按 [费用说明](costs.md) 更新估算。单人、单环境最多 100 批属于操作约定。
- 仅在明确授权后选择临时部署身份，准备独立状态和私有变量文件。example.tfvars 中的占位符必须替换，suffix 为 8 个小写字母或数字，ExpiresAt 为 RFC 3339 时间。确认身份与目标账号一致，审阅差异、IAM、全部新增及删除项，单独取得 apply 授权。标签不会自动销毁资源。
- 预期为 1 桶、1 张按需表、2 个 256 MB Python 3.13 函数、2 个日志组、1 个导入错误告警、HTTP API 的 1 个 dev 阶段和 5 条签名路由。SNS 默认关闭，无订阅。HTTP API 有公网端点。匿名调用必须拒绝。S3 四项公共访问阻止、TLS、AES256、禁止覆盖、7 天对象生命周期以及角色拒绝项都需实际检查。
- 部署完成后记录 API URL、函数名、表名与桶名。仅在获准测试的机器上安装 requirements-aws.lock，设置 AWS_PROFILE、AWS_REGION 和 FD_API_URL，后者必须是 `https://<10位API标识>.execute-api.<区域>.amazonaws.com/dev`。显式运行 `python -m finding_desk.cli serve --mode aws`。检查 Local 标签变为 AWS。浏览器仍仅访问本机。同一标签页应刷新后再用。若登录过期，通过本人负责的临时 profile 重新登录。
- 从空沙箱按 demo 两阶段时间重跑验收。验证匿名 403、签名成功、同一报告两次只有一条回执、S3 事件入库、人工版本冲突与历史一致。抽查按批次搜索两组 Lambda 日志，记录实际耗时、错误和重试。预览模式验证不能发送。只有另外同意实际发送并确认订阅后才能测试 SNS。
- CloudWatch 使用 AWS/Lambda 命名空间，分别按 FunctionName 查看 Errors 和 Throttles 的 Sum、Duration 的 Maximum 或 p95。导入函数 5 分钟内错误数达到 1 即告警，告警只改变状态，无外发动作。持续重试或预算预警时停止演示。异步最大年龄 3600 秒、错误重试 2 次。等待超过 60 秒记录超时和 ID，查回执、对象生命周期及日志。仅维护者另获授权后设置 FD_IMPORT_FUNCTION 为本项目导入函数名，切换维护 profile，运行 `python -m finding_desk.cli replay --mode aws --id <摘要>` 并核对提示。已过期且无回执的源对象不能凭空恢复。
- PREVIEW 不会发送。SENT 只表示 SNS 接受。FAILED 或 UNKNOWN 不自动重发。SENDING 超过五分钟在读取时显示 UNKNOWN。账单、通知、接口鉴权和云资源清理均需独立证据。
- 结束时先展示销毁范围，确认未涉及其他环境。取得明确清理授权后停止写入并核对桶归属，只清空本项目桶。按审阅过的销毁计划执行，检查桶、表、日志、告警、函数、API、主题、订阅与权限绑定，记录残留。次日复查账单，保留必要的审计记录。

## AWS 官方核对链接

[S3 事件](https://docs.aws.amazon.com/AmazonS3/latest/userguide/EventNotifications.html) · [条件创建](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) · [桶策略](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html) · [公共访问阻止](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html) · [Lambda 异步重试](https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-error-handling.html) · [DynamoDB 事务](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html) · [HTTP API IAM](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-access-control-iam.html) · [IAM 实践](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html) · [SNS 确认](https://docs.aws.amazon.com/sns/latest/dg/sns-email-notifications.html)
