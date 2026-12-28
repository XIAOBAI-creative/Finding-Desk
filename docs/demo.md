# 90-second walkthrough

Use a fresh local directory and the two commands in the README. Keep the second terminal open before recording. The included evidence uses synthetic data only.

| Time | Action and suggested narration |
|---|---|
| 0–15 s | “A repeated report can make a team appear to have twice as much work. I track each finding by its application and simulated rule, and each upload by its exact bytes.” |
| 15–32 s | Import A. “Four findings are active. Two are high or critical. The alert is a preview.” Import the same file again. “The batch ID and receipt stayed the same. We still have four.” |
| 32–50 s | Open Checkout → Access review. Choose Start work, then Mark resolved and confirm. “Starting work keeps it active. Resolving it leaves three active and one urgent. A stale tab cannot overwrite a newer version.” |
| 50–72 s | Run the follow-up generator and upload B. “One new record, one refresh and one reopening. This observation is later than the resolution.” Open the history and point to versions 1–4. |
| 72–90 s | Import old. “This observation arrived late and was ignored. The trend still has four revisions. The cloud implementation reserves a single notification attempt. A crash can lose a message, so uncertain sends stay visible for review.” |

## 中文速查

| 页面 | 含义 |
|---|---|
| Total findings / Active / High & critical / Resolved | 全部记录 / 未解决 / 未解决中的高危与严重 / 已解决 |
| Open / In progress / Resolved / Reopened | 待处理 / 处理中 / 已解决 / 重新打开 |
| Created / Refreshed / Reopened / Ignored | 新建 / 更新观测 / 重开 / 忽略 |
| Access review / Version review / Missing logs / Backup check | 权限复核 / 版本复核 / 日志缺项 / 备份检查 |
| Policy drift / Dependency review / Configuration review / Ownership check | 策略偏差 / 依赖复核 / 配置复核 / 归属核对 |

## Evidence

[Overview](evidence/overview.png) · [Reopening history](evidence/reopened.png) · [Duplicate receipt](evidence/duplicate.png)

A precise portfolio description is “Built a local FastAPI and SQLite findings dashboard with idempotent imports, optimistic updates and audit history. Implemented AWS adapters and Terraform, and tested the workflow with mocked AWS services.” Live cloud deployment, delivery and scale remain unverified. Keep recordings, credentials and local data private unless explicitly approved for sharing.
