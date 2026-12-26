# agent_bridge · 运行与验证

[答卷](../answer.md) · [运行报告](report.md) · [异常日志](errors.log) · [测试数据](fixtures/fixtures.json)

在本地模拟达人筛选、邀请预览和议价草稿。**不会发信、提交报价或修改平台数据。**

## 快速运行

**运行依赖**　命令行工具和 34 项单元测试只用 Python 标准库。实测版本为 Python 3.12.16 和 3.15.2。无需联网、密钥或模型服务。

从仓库根目录开始执行。后续命令均在 `agent_bridge/` 下运行。

```sh
cd agent_bridge
python3 -B -m unittest test_agent_bridge.py
python3 -B agent_bridge.py
```

### 实测输出

以下是 Python 3.15.2 下依次执行单元测试和批量回放的终端输出。测试耗时会随环境变化。Python 3.12.16 下也通过了全部 34 项测试。

```text
..................................
----------------------------------------------------------------------
Ran 34 tests in 0.103s

OK
cases=11 decisions=21 errors=5
```

批量回放读取 [fixtures.json](fixtures/fixtures.json)，将 11 个场景的 21 条决策写入 [report.md](report.md)。`errors=5` 统计的是模拟数据中隔离的 5 条异常，单元测试全部通过。

[errors.log](errors.log) 的原始输出如下。第一列为错误类别，第二列为场景或记录位置，行号从 1 开始。

```text
http_401_403	forbidden
http_401_403	session
http_429	quota
json_parse	batch_18/1
missing_field	creators[8]
```

<a id="launch"></a>

## 复现一次邀请预览

单个场景只打印 JSON，不会覆盖报告。

```sh
python3 -B agent_bridge.py --case launch
```

| 看哪个字段 | 本次发生了什么 |
| --- | --- |
| `trace[0].observation` | 筛选命中 7 人，按粉丝数降序排列 |
| `trace[1].params` | 同一项目、相同的 7 个 ID，顺序不变 |
| `decisions` | 3 行待确认、1 行跳过、3 行重复 |
| `stop` | `human_review`，等待品牌方复核 |

**如何核对重复行？** 第 6 行 `c_004` 的 `duplicateOfRow=4` 指向第 4 行 `c_003`。两者共用邮箱，预览中保留第 4 行。工具返回行号，不返回地址。

## 其他场景的实测结果

将命令末尾的 `launch` 换成下表中的场景名即可复现。

| 场景 | 运行结果 |
| --- | --- |
| `empty` | 零命中，先询问是否调整条件 |
| `quota` | 收到 429，保留 45 秒退避间隔 |
| `override` | 拒绝自定义邮箱和直接发送，零调用 |
| `expired` / `session` | 直接检查已有名单，分别遇到过期项目和 401 |
| `counter` | 原报价 7,000 元，按用户指定的 6,300 元起草 |
| `alignment` / `forbidden` | 交付项不一致或收到 403，停止起草 |
| `followup` | 只读历史回执，零调用 |
| `partial` | 跳过损坏的首行，继续处理下一条回执 |

`followup` 的实际摘要如下。

> 共 4 行。入队 1，跳过 1，重复 1，需重试 1，待核对 0。无法确认全部发出或送达。

## 哪些结论经过核对？

| 验证方式 | 检查动作 | 核对结果 |
| --- | --- | --- |
| 单元测试 | 运行 `PlanInviteBatchTest` 和 `NegotiationTest` | 按有效邮箱去重后最多保留 200 个，超过 1,000 行整批拒绝。交付项缺失或重复引用时，对齐校验不通过。 |
| 对照输入和调用记录 | 将 `launch` 的候选 ID 与预览参数逐个比较 | 7 个 ID 顺序一致。`override` 的 `trace` 为空，自定义收件人未进入工具。 |
| 对照历史回执和报告 | 逐行比对 `batch_17` 的 4 条记录 | 第 1 行只标入队，第 2、3 行未发送，第 4 行标为需重试。 |
| 对照输入和日志 | 查看第 8 条达人记录和 `batch_18` | `c_008` 缺 `followers`。回执首行 JSON 损坏，下一行 `c_003` 仍出现在报告中。 |
| 连跑两次 | 用 `cmp` 分别比较报告和日志 | 两组文件均逐字节一致，命令见下方。 |

**额外校验**　单独使用 `jsonschema 4.26.0` 的 `Draft202012Validator` 检查[答卷](../answer.md#q2)中的 4 份 Schema。逐场景将 `trace[].params` 与对应工具输入契约比对，将 `decisions[]` 与输出契约比对。9 次调用、21 条决策均通过。日常运行和单元测试无需安装该包。

**未联调**　模型理解、生产 HTTPS、Claude Code、n8n、计费与真实投递。场景中的 `request` 是原话，`goal` 和 `params` 是预先标注的意图。仅修改原话不会改变回放路径。

<details>
<summary>自定义输入和输出路径</summary>

- `--fixtures` 指定输入文件，默认读取脚本旁的 `fixtures/fixtures.json`。
- `--report` 和 `--errors` 指定输出路径，默认写入脚本所在目录。
- 若整份 JSON 无法解析，批量模式会记录错误并以非零状态退出。此时请勿把旧报告当作新结果。

复制测试数据，将 `launch` 的 `params.criteria` 改为 `{"region":"JP"}`。将命令中的路径替换为副本路径。实测只有 `c_001` 进入预览。

```sh
python3 -B agent_bridge.py --fixtures /路径/副本.json --case launch
```

</details>

<details>
<summary>连续运行两次，逐字节核对报告和日志</summary>

以下核对命令用到 `mktemp`、`cmp` 和 Git，适用于 macOS 或 Linux。第二次运行将报告写入临时目录，日志写入仓库根目录。

```sh
check_dir=$(mktemp -d)
python3 -B agent_bridge.py
python3 -B agent_bridge.py --report "$check_dir/report.md" --errors ../errors.log
cmp report.md "$check_dir/report.md" && cmp errors.log ../errors.log
git status --short
```

本地核对时两次 `cmp` 均以 0 退出。两次运行生成的报告和日志分别完全一致。

</details>

<details>
<summary>验证 MCP stdio 与真实平台替换点</summary>

[第 4 题](../answer.md#q4) 提供 Claude Code 配置。宿主使用 `--mcp` 启动进程，每行交换一条 JSON-RPC 消息。

```sh
python3 -B -m unittest -v test_agent_bridge.InterfaceTest.test_mcp_discovery_call_and_denial_over_stdio
```

测试通过握手和工具发现调用全部三个工具。合法请求成功，直接提交和自定义邮箱请求被拒绝。结果位于 `result.content[0].text`，失败时 `isError=true`。

`Bridge.call_tool` 在调用前检查工具名和参数。将来可用固定路由的 HTTPS 适配器替换 `FixtureService`。网关负责鉴权、配额和邮箱解析。线上宿主还需按轮限制工具次数，核对项目和候选来源。

</details>
