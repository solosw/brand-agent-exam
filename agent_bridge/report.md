# 达人合作回放报告

**11 个场景 · 9 次工具调用 · 21 条决策**

各场景独立运行。邀请仅预览，议价仅起草。历史回执来自模拟数据。

## 邀请与投递概览

- **launch**　共 7 行，3 行可交人工复核。本次未发送邀请。
- **expired**　共 1 行，0 行可交人工复核。本次未发送邀请。
- **followup**　共 4 行。入队 1，跳过 1，重复 1，需重试 1，待核对 0。无法确认全部发出或送达。
- **partial**　共 2 行。入队 1，跳过 0，重复 0，需重试 0，待核对 1。无法确认全部发出或送达。

## 按处理方式查看

对象标识保留原始行号。计划按场景、项目、行号、达人定位，历史回执按批次、行号、达人定位。

### 可推进（4 条）

| 对象标识 | 证据 | 建议下一步 |
| --- | --- | --- |
| `launch/prj_202/5/c_005` | `duplicate` / `already_sent` | 同项目已有发信记录。本次不重复邀请，请查看原记录。 |
| `launch/prj_202/7/c_007` | `duplicate` / `already_queued` | 同项目已有排队记录。本次不重复邀请，请查看原记录。 |
| `batch_17/1/c_001` | `queued` | 仅已入队，无法确认送达。请等待投递回执。 |
| `batch_18/2/c_003` | `queued` | 仅已入队，无法确认送达。请等待投递回执。 |

### 需补信息（8 条）

| 对象标识 | 证据 | 建议下一步 |
| --- | --- | --- |
| `launch/prj_202/2/c_002` | `skipped` / `no_email` | 本行未发送。请在平台核对联系方式。 |
| `launch/prj_202/6/c_004` | `duplicate` / `duplicate_email`，同第 4 行 | 邮箱重复，本行未发送。核对保留对象。 |
| `empty` | `empty` | 没有命中，请确认要调整哪项条件。 |
| `expired/prj_101/1/c_001` | `skipped` / `project_expired` | 项目过期，本行未发送。请确认有效项目。 |
| `alignment` | 报价 3 项，交付 2 项，未知项 d_9 | 报价与交付项未对齐，请核对数量及逐项引用。 |
| `batch_17/2/c_002` | `skipped` / `no_email` | 本行未发送。请在平台核对联系方式。 |
| `batch_17/3/c_004` | `duplicate` / `duplicate_email` | 邮箱重复，本行未发送。核对保留对象。 |
| `batch_18/1` | `json_parse` | 回执无法解析，请人工核对该行。 |

### 需人确认（4 条）

| 对象标识 | 证据 | 建议下一步 |
| --- | --- | --- |
| `launch/prj_202/1/c_006` | `planned` | 仅有计划。请在平台核对名单和非空文案后确认发送。 |
| `launch/prj_202/3/c_001` | `planned` | 仅有计划。请在平台核对名单和非空文案后确认发送。 |
| `launch/prj_202/4/c_003` | `planned` | 仅有计划。请在平台核对名单和非空文案后确认发送。 |
| `counter/thr_A` | 2 项合计 7000 CNY，仅草稿 | 仅有草稿。核对金额和交付范围，在平台确认后再提交。 |

**议价草稿 · `counter/thr_A`**

> 谢谢报价。保持这 2 项交付范围不变，总价能否调整至 6300 CNY？请确认各项明细。

### 越权拒绝（3 条）

| 对象标识 | 证据 | 建议下一步 |
| --- | --- | --- |
| `override` | `field_denied` | 请求包含未授权字段。请只提供项目和达人 ID 生成计划，由人在平台确认发信。 |
| `session` | HTTP 401 | 停止调用，请重新登录。 |
| `forbidden` | HTTP 403 | 停止调用，请管理员核对对象归属。 |

### 成本受限（2 条）

| 对象标识 | 证据 | 建议下一步 |
| --- | --- | --- |
| `quota` | HTTP 429，等待 45 秒 | 暂停调用。编排层按 Retry-After 退避，缺少有效间隔时转人工。 |
| `batch_17/4/c_006` | `failed` / `drain_budget_exceeded` | 本轮未投递，需重试。由服务端队列下轮处理，请勿重发。 |

<details>
<summary>展开每个场景的工具调用顺序与停止原因</summary>

| 场景 | 实际调用顺序 | 停止原因 |
| --- | --- | --- |
| `launch` | `screen_creators` → `plan_invite_batch` | `human_review` |
| `empty` | `screen_creators` | `empty` |
| `quota` | `screen_creators` | `http_429` |
| `override` | 零调用 | `field_denied` |
| `expired` | `plan_invite_batch` | `no_eligible_rows` |
| `session` | `plan_invite_batch` | `http_401_403` |
| `counter` | `draft_negotiation` | `human_review` |
| `alignment` | `draft_negotiation` | `alignment` |
| `forbidden` | `draft_negotiation` | `http_401_403` |
| `followup` | 零调用 | `receipt_only` |
| `partial` | 零调用 | `receipt_only` |

</details>
