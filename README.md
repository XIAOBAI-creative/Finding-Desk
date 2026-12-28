# Finding Desk

在浏览器管理合成报告。演示按字节去重、乱序处理、人工解决、重新发现与历史审计。仅允许目录中的 6 个虚构应用和 8 条模拟规则。没有扫描、抓取或执行上传内容的功能。

![Local overview](docs/evidence/overview.png)

## Windows 快速启动

安装标准版 **Python 3.13 x64** 和 Python Launcher 后，先解压整个项目，再双击 **Start_Local.cmd**。脚本仅使用 offline/windows-x64 的依赖，创建项目内的 .venv、运行本地测试并启动服务。看到服务启动提示后打开 http://127.0.0.1:8765 。首次导入 demo/A.json，处理并解决 Checkout 的 Access review。保持服务运行，双击 **Generate_Followup.cmd** 并按键确认，然后导入 demo/B.json。演示结束后在服务窗口按 Ctrl+C 退出。

离线脚本针对标准 Windows x64 CPython 3.13。已检查 wheel 解析，尚未在原生 Windows 上运行。其他平台按下方命令安装。两种启动方式任选一种。

## Windows PowerShell

解压到可写文件夹，在包含 pyproject.toml 的项目根目录打开终端。需安装 64 位 Python 3.13，以下通用 pip 安装命令首次运行需要网络。无需激活虚拟环境。使用本机支持硬链接的文件系统，例如 NTFS。

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-dev.lock
& $py -m pip install -e . --no-deps --no-build-isolation
& $py -m pytest -q
& $py -m finding_desk.cli demo --phase start
& $py -m finding_desk.cli serve --mode local
```

打开 http://127.0.0.1:8765 。选 **Import report**，导入 demo/A.json，看到 4 条记录。重传同一份会显示 Already processed。点击 Checkout 的 Access review，选 **Start work**，再选 **Mark resolved** 并确认。看到 Resolved 变为 1 后，在同目录第二个终端运行以下命令。

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m finding_desk.cli demo --phase followup
```

导入 demo/B.json，检查第一个问题重新打开。再导入 old.json，检查 Ignored 为 1。bad.json 应报第 2 行错误，tie.json 应被异步拒绝。不要用 tests/fixtures 里的固定日期文件做实时重开演示。

## macOS / Linux

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.lock
.venv/bin/python -m pip install -e . --no-deps --no-build-isolation
.venv/bin/python -m pytest -q
.venv/bin/python -m finding_desk.cli demo --phase start
.venv/bin/python -m finding_desk.cli serve --mode local
```

After resolving the first finding, use a second terminal in this folder.

```sh
.venv/bin/python -m finding_desk.cli demo --phase followup
```

## 数据与退出

- 本地模式只监听 127.0.0.1:8765。退出用 Ctrl+C。再次启动只运行 serve 命令，刷新浏览器以更新令牌。本机数据供同一安装的操作者共享。
- 默认数据库位于 .local/records.sqlite3，原始字节位于 .local/incoming/。可在启动前通过 FD_DATA_DIR 指定新的空目录，维护命令须指向同一目录。不要用网络盘。测试使用独立临时目录。
- 开始新一轮前先停止进程，将原数据目录和 demo/ 整个移到项目外备份，再运行 start 和 serve。工具不会清空或覆盖现有样例。demo 命令在项目根目录运行，使用 tests/fixtures 作为模板。
- 仅用合成数据。不要上传真实报告、URL、主机名、账户、令牌或公司资料。不要提交本机数据或 Terraform 计划、状态和凭证。

## 验收与交接

本地与模拟服务共 **50 项通过**。只安装 requirements-dev.lock 时运行 39 项，pytest 会跳过云端模拟模块。安装 requirements-mock.lock 后再运行 pytest 可覆盖完整测试。P1 只做代码、模拟与静态检查，未部署。Terraform 根配置验证在当前环境受 provider 套接字权限限制。详见测试报告。

| 想了解什么 | 入口 |
|---|---|
| 实际结果与遗留项 | [测试报告](docs/testing.md) · [验收表](docs/acceptance.csv) |
| 演示步骤与英文讲稿 | [Demo](docs/demo.md) · [重开历史](docs/evidence/reopened.png) · [重复导入](docs/evidence/duplicate.png) |
| 系统设计 | [Architecture](docs/architecture.md) · [英文架构图](docs/architecture.svg) |
| 对接与字段 | [API](docs/api.md) · [OpenAPI](docs/openapi.json) · [五条示例](docs/examples.json) |
| 权限、构建、故障与成本 | [操作手册](docs/runbook.md) · [费用假设](docs/costs.md) |
| 云端交付 | infra/、dist/api.zip、dist/import.zip、scripts/build.py |

第三方依赖通过锁文件固定。offline/windows-x64/ 内 wheel 保留各包原始元数据和许可，dist/ 内含 Lambda 所需依赖。Inter 字体许可随网页静态资源分发。Git 忽略构建产物、离线缓存、个人配置与本机数据，完整交付压缩包保留经校验的构建产物。不要对外发布未经确认的内容。
