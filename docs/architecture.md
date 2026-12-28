# Architecture

![Execution paths](architecture.svg)

The same five operations run against two isolated environments. Only the selected backend is initialized. Use one Uvicorn process per local dataset. Neither mode copies or clears the other store.

## Write path

1. Validate the JSON bytes and compute their full lowercase SHA-256 digest. A completed or rejected import returns its original receipt. The raw name never enters storage.
2. Publish a new object conditionally. In local mode a fully flushed temporary file is hard-linked into incoming/ on the same filesystem. In AWS mode S3 receives If-None-Match with a wildcard. An accepted upload can still be pending.
3. The worker verifies the digest and validates the report again. One batch produces a plan of current findings and immutable events. One time conflict discards that plan and writes only a rejection. Missing rows never close a finding.
4. SQLite reads after BEGIN IMMEDIATE. DynamoDB reads META and the F# prefix with strong consistency and conditionally commits against the observed revision. A changing import writes at most 53 different items. Ignored and rejected batches check the revision and add a single receipt. The cloud adapter retries contention for at most three rounds and recomputes from scratch. Two requests with the same operator version cannot both advance the finding.
5. A successful business change creates one trend point. Receipt-only writes and notification updates leave META unchanged. Cloud reads compare META before and after each view. A continuously changing view returns 503 after three attempts.

## Data boundaries

The logical partition is DEMO. The local table stores JSON in body. DynamoDB stores native attributes. Event and trend suffixes are left-padded to 12 digits. Each event retains only status and severity in its snapshots. Catalog labels are joined when reading. The browser renders text nodes, never uploaded HTML. Browser access is deliberately local and single-user. Team labels have no authorization effect.

| Key | Purpose |
| --- | --- |
| META | Global revision for consistent views and optimistic cloud commits |
| F#id | Current finding and latest effective source batch |
| E#id#version | Immutable event per finding version |
| I#digest | Terminal receipt, alert and private delivery metadata |
| T#revision | Full-dataset counts at one business revision |

## Delivery semantics

New or reopened urgent findings and upward changes into HIGH or CRITICAL qualify. The sorted ID list forms a single summary. Stored severity counts are derived from the original commit, even during a later maintenance replay. Local processing always previews. In AWS a conditional READY → SENDING transition reserves a single publish attempt. The SDK has one total attempt. Only explicit maintenance can claim a leftover READY receipt. SENT means the topic accepted the call. An interrupted call can lose a notification, and downstream delivery may duplicate it. SENDING older than five minutes displays UNKNOWN without resending. A failed notification does not roll back the committed business state.

## Limits

The design intentionally caps the catalog at 48 keys and reports at 25 rows. Each write reads the current set. One partition and one revision serialize competing changes. The approach suits this sandbox. The local recovery scan checks all prior files on startup. Multi-tenant isolation, high-volume processing, external scanners and automatic remediation are outside this project.
