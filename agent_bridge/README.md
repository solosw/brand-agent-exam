# agent_bridge · 运行与验证

[答卷](../answer.md) · [运行报告](report.md) · [异常日志](errors.log) · [测试数据](fixtures/fixtures.json)

在本地模拟达人筛选、邀请预览和议价草稿。**不会发信、提交报价或修改平台数据。**

## 快速运行

在仓库根目录执行。只用 Python 标准库，无需安装依赖、配置凭据或联网。

```sh
cd agent_bridge
python3 -B -m unittest test_agent_bridge.py
python3 -B agent_bridge.py
```

**实测**　Python 3.12.16 和 3.15.2 各通过 34 项测试。默认命令生成 `report.md`、`errors.log`，并打印以下摘要。

```text
cases=11 decisions=21 errors=5
```

11 个场景共产生 21 条对象决策。5 条异常来自刻意设置的缺字段、损坏的 JSON、429、401 和 403，均已隔离。

<a id="launch"></a>

## 先看一个完整例子

在 `agent_bridge/` 目录执行。单个场景只打印 JSON，不会覆盖报告。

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

## 换一个场景

把命令末尾的 `launch` 换成下表中的场景名。建议依次看 `empty`、`override` 和 `followup`，检查程序在什么情况下停止调用。

| 场景 | 预期行为 |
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

## 验证范围

**已运行**　筛选、去重、200 个邮箱与 1,000 行边界、交付项对齐、工具选择、越权拦截、回执隔离和 MCP 子进程交互。另用 Draft 2020-12 校验器检查 4 份 Schema、9 次调用和 21 条决策。

**未联调**　模型理解、生产 HTTPS、Claude Code、n8n、计费与真实投递。场景中的 `request` 是原话，`goal` 和 `params` 是预先标注的意图。仅修改原话不会改变回放路径。

<details>
<summary>自定义输入和输出路径</summary>

- `--fixtures` 指定输入文件，默认读取脚本旁的 `fixtures/fixtures.json`。
- `--report` 和 `--errors` 指定输出路径，默认写入脚本所在目录。
- 若整份 JSON 无法解析，批量模式会记录错误并以非零状态退出。此时请勿把旧报告当作新结果。

把测试数据复制一份，将 `launch` 的 `criteria` 改为 `{"region":"JP"}`。下面的命令应只把 `c_001` 交给预览工具。

```sh
python3 -B agent_bridge.py --fixtures /路径/副本.json --case launch
```

</details>

<details>
<summary>连续运行两次，逐字节核对报告和日志</summary>

在 `agent_bridge/` 下运行。第二次运行将报告写入临时目录，日志写入仓库根目录。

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
