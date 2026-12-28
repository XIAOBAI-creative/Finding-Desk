# Finding Desk 验收记录

2026-12-28 · Linux x86_64 · CPython 3.13.5 · pytest 8.4.2 · Chromium 141 · Terraform 1.13.5 · AWS provider 6.20.0

## 实际结果

| 范围 | 结果 | 可复核证据 |
|---|---|---|
| 本地干净环境 | 39 项通过。另有 1 个可选模拟测试模块跳过 | [local.txt](evidence/local.txt) |
| 安装模拟依赖的完整环境 | 50 项通过，含上面 39 项和 11 项云端模拟 | [all.txt](evidence/all.txt) |
| 交接包原始输入 | 五个文件逐一比对摘要，HTTP、回执、最终现状、每个趋势点和事件顺序符合 expected.json | [reference.txt](evidence/reference.txt) |
| 浏览器与本地 Uvicorn | 空库导入、重传、状态确认、重开、晚到、错误、筛选、焦点、趋势数据、刷新和 390 px 窄屏通过 | [browser.txt](evidence/browser.txt) · [截图](demo.md) |
| 超时与故障 | 拦截回执模拟持续等待，60.1 秒内 29 次状态查询、1 次 POST。页面重载后查回原批次。双标签版本冲突提示最新版本。模拟凭证过期时保留原页面与时间 | [recovery.txt](evidence/recovery.txt) |
| 两轮模拟云端主线 | 原始字节与动态时间分别通过。实际 SigV4 签名逻辑，内存连接替代 HTTPS，Moto 模拟 S3 和 DynamoDB，进程内调用两套处理器 | [mocked.txt](evidence/mocked.txt) |
| 部署包 | 两个 Linux x86_64 文件经 ZIP 自检及独立解压。用 -I -S 禁用已安装包，导入各自的处理器并解析样例，分别验证缺鉴权事件及 S3 测试事件 | [packages.txt](evidence/packages.txt) |
| Terraform | fmt、无后端初始化、纯策略模块 validate 通过。两种开关下逐项检查四份策略和五个路由 ARN。根模块 validate 被 Unix socket 权限阻止 | [terraform.txt](evidence/terraform.txt) |
| 实际 AWS 及外部操作 | 未调用真实 AWS、部署、发送邮件、发布或清理资源。无云端验收结论 | [授权后步骤](runbook.md) |

完整状态见 [acceptance.csv](acceptance.csv)。原始固定时钟的日志每行依次为步骤、HTTP、rev、total、active、urgent、resolved。202 行的统计在拿到最终回执后读取。T09 分为 a 和 b 两条。

| 步骤 | HTTP | rev | 总数 | 未解决 | 紧急 | 已解决 |
|---|---:|---:|---:|---:|---:|---:|
| T01 空库 | 200 | 0 | 0 | 0 | 0 | 0 |
| T02 A | 202 | 1 | 4 | 4 | 2 | 0 |
| T03 重传 A | 200 | 1 | 4 | 4 | 2 | 0 |
| T04 开始处理 | 200 | 2 | 4 | 4 | 2 | 0 |
| T05 使用旧版本 | 409 | 2 | 4 | 4 | 2 | 0 |
| T06 解决 | 200 | 3 | 4 | 3 | 1 | 1 |
| T07 B | 202 | 4 | 5 | 5 | 3 | 0 |
| T08 old | 202 | 4 | 5 | 5 | 3 | 0 |
| T09a bad | 422 | 4 | 5 | 5 | 3 | 0 |
| T09b tie | 202 | 4 | 5 | 5 | 3 | 0 |
| T10 重启 | 200 | 4 | 5 | 5 | 3 | 0 |

## 执行方式和边界

先安装本地依赖并以 editable 模式安装项目，运行 `python -m pytest -q` 和 `python -m pytest -s -q tests/test_contract.py`。第一阶段在编写云端组件前有 36 项通过。后续增加命令行和接口一致性测试，形成 39 项。运行 `python -m pip install -r requirements-mock.lock` 和 `python -m pytest -q` 后为 50 项。实际测试用临时文件夹，使用交接包原始 A、B、old、bad、tie 文件和额外构造的边界输入。参考时钟由测试注入，网页无改时钟入口。

T11 包括 12 次并发本地上传和处理、相同版本竞争写入、SQLite 触发器中止后的回滚恢复、DynamoDB 的竞争事务与重算。T12 涵盖严格输入、处于解决时间边界的旧观测、整批冲突、最多五处错误、46 个事件分三页和 30 点趋势。T13 的拒绝、超时、领取、补领、发送结果以及凭证过期使用模拟对象。T14 在模拟云端整体平移样例时间并更新摘要。未向真实网关验证签名，未验证真实 IAM 拒绝、事件送达、CloudWatch 告警或通知投递。

可选网页复测需要 Playwright、Chromium 和 FFmpeg。关闭同端口服务后，使用装有 Playwright 的解释器运行 `python scripts/browser_check.py` 和 `python scripts/browser_recovery.py`。若使用独立浏览器工具环境，把 FD_PYTHON 指向已安装项目的 Python，FD_CHROME 可指向本机 Chromium。脚本只使用临时数据，证据默认写进 build/evidence。附带录屏为自动化浏览器操作实录，90 秒讲解另见演示提纲。

接口文件由 `python scripts/openapi.py` 生成，已通过 OpenAPI 3.1 结构校验。执行过 Node 语法检查、Ruff 格式和静态检查，以及 [构建与 Terraform 命令](runbook.md)。在 Linux 上对 Windows CPython 3.13 x64 的 23 个 wheel 做了离线依赖解析。没有运行 Windows、macOS 或 AWS 托管运行时。根配置验证仍需在允许 provider 本地通信的机器完成。未运行真实账户 plan 或 apply。当前无本次部署产生的资源。未来部署的费用、警报延迟和清理风险见 [估算](costs.md)。
