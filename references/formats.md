# 材料格式 · tracewe-forensics/1

一个目录只放一份核查范围的材料。目录名任意，文件名固定。表格用 UTF-8（可有 BOM）、半角逗号和一行表头。按下列顺序提供字段，不带额外列、空行、跨行值、首尾空格或控制字符。可直接复制 examples 下的某个目录再替换虚构数据。

## 必填文件

### case.json

```json
{
  "schema": "tracewe-forensics/1",
  "case_id": "FICT-EX",
  "seed": "T01",
  "coverage": "所给流水的时间、材料版本与缺口"
}
```

只接受以上四项。`seed` 必须已存在，`--seed` 仅覆盖当次分析起点。`coverage` 须在 360 个字符内。

### events.csv

```csv
id,network,tx_hash,event_index,kind,asset_id,symbol,decimals,amount_raw,from_address,to_address,time
T01,TRON,TR001,0,transfer,usdt-tr,USDT,6,10000000000,Start,A,2026-05-02T01:00:00Z
```

- `id` 为整理时分配的唯一事件号。`network` 仅接受 Ethereum、BSC、TRON、Bitcoin。仅输入已核对执行成功且满足核查确认范围的转移。脚本不在线验证哈希或地址，可用脱敏代号。
- `tx_hash` 与 `event_index` 分别指交易哈希和事件位置。完整 64 位十六进制哈希统一大小写，保留是否含 0x 的原始格式。EVM 代币采用日志位置，TRON 采用回执的日志序号，BTC 采用输出序号。其他事件若没有可靠唯一位置请先单独整理，禁止用 0 补缺。不同序号体系有冲突时拆开处理。
- 仅完全相同的重复事件行可合并。相同编号内容冲突、同网络同交易同序号使用不同编号、同一交易时间矛盾都会停止分析。
- `kind` 可为 transfer（普通）、swap_in / swap_out（向协议交付 / 接收兑换资产）、bridge_send / bridge_receive（两端）、deposit / withdrawal（平台充值 / 提币）、mixer_in / mixer_out（池存入 / 提取）、utxo（比特币输出）。角色由材料整理人根据原始记录核对。
- `asset_id` 用网络上的稳定标识，如代币合约或约定的原生资产 ID。`symbol` 仅用于显示。`amount_raw` 为正整数字符串，`decimals` 为 0 到 36 的整数。例中 10000000000 和 6 表示 10000 USDT。不要使用科学计数法、逗号分组或小数。所有整数不含多余前导零，最长 78 位。
- `from_address` 和 `to_address` 是本次转移的两端。仅 Ethereum 和 BSC 的完整十六进制地址在匹配时忽略大小写。Bitcoin 用 NA 作为输入占位，输出为锁定脚本或其代号，资产与符号都填 BTC，精度填 8。
- 所有时间用含时区的 ISO 8601 时间，带秒，可有 1 到 6 位小数。程序用 UTC 比较，保留原文本。字段标识除自然语言的标签、来源和位置说明外，一般采用英文字母、数字及 `._:/@+-`，首位为英文字母或数字。单字段最长 160 字符。

## 选填附件

### links.csv · 按已提供的协议材料校验

```csv
kind,source,destination,protocol,send_ref,receive_ref,out_network,out_asset,out_raw,recipient
```

`kind` 填 bridge 或 swap。`source` 和 `destination` 均为 events 表的事件编号。两端标识分别从原始材料摘录，如协议消息编号或成交编号。不可为使其相符而自行编造。接收侧需提供预期网络、资产标识、净额整数、收款地址。净额按目标事件精度表达。任一端缺失、标识不同、一个标识或端点用于多条映射时停止连接。拆单和多池路由需另行核对。

### receipts.csv · 逐行核对平台回函

```csv
direction,platform,account_ref,record_id,network,tx_hash,event_index,asset_id,decimals,amount_raw,address,booked_at
```

充值方向填 deposit，提币填 withdrawal。`account_ref` 是平台内的脱敏账户代号，`record_id` 是该平台内唯一的流水号。两种方向的 `address` 均填链上收款地址。金额填实际链上金额。平台记账时间保留在 `booked_at`。缺失字段保留空格位（连续逗号），不猜测。仅当同平台、同代号有较早的匹配充值，且链上及记账时间均满足先后关系时才列提币为独立起点。部分反馈和时间冲突可能漏列，仍需人工复核。

### labels.csv · 有来源的地址标签

```csv
network,address,category,label,source,as_of
```

`category` 为 exchange、bridge、dex、mixer、service 或 other。除 other 外均按服务节点处理。来源允许中文，标注时间。多种说法并列。由整理人筛选适用期间，程序未验证生效日期、发布方和可信程度。

### prevouts.csv · Bitcoin 前序输出

```csv
spend_tx_hash,input_index,prev_tx_hash,prev_index
```

一行一条花费输入。消费交易、输入序号、前序交易和前序输出序号必须齐全。拒绝重复花费、重复输入和循环引用。展示该交易所提供的所有输出，不做找零推断或逐输入金额归属。

### origins.csv 与 originals/ · 可选原件定位

```csv
table,row,filename,locator
receipts.csv,2,R01.txt,第2行
```

两者一起提供。`table` 为已提交的业务 CSV 文件名，`row` 为包含表头在内、从 1 起算的文件行号，数据从 2 开始。`filename` 为 originals/ 中的普通文件，`locator` 为原件页码、行号或单元格位置。程序核查整理表行和文件存在性，不代替对原件实际内容的人工检查。

## 限制与输出

- 单份 CSV 最多 10,000 行数据。每个顶层文件不超过 8 MiB。原件限 32 份且总计不超过 32 MiB，名称仅用英文字母、数字、下划线、短横线，首位为字母或数字，主文件名最多 64 字符。允许小写扩展名 pdf、xlsx、json、txt、csv、png、jpg。拒绝额外文件和符号链接。
- 单次最多返回 1,000 个事件、4,000 条关系，最多检查 100,000 项候选。触及深度或容量限制时 `scope_limited` 为 true。false 只说明算法没有触及这些上限，不能证明材料完整。
- `report.md` 是核对稿。`result.json` 中 `path` 为可达事件，`edges` 为有向连接，`stops` 为停止或歧义，`links` 为整个输入集的协议核对。调查模式另输出 `groups`、`labels`、`receipts`、`new_seeds`。`origins`、`duplicates`、`event_refs` 帮助返回原位置。
- `manifest.json` 固定所有输入（含原件）、两份输出、工具版本和参数。核验须同时持有原目录、输出目录和另存的清单摘要。不复制原件，不提供签章、可信时间戳或保管系统。
- 返回码 0 表示程序执行成功，仍可能有待核记录。拒绝的输入或完整性比对失败返回 2。若设备故障造成部分文件写出，保留异常记录并用新目录重跑。
