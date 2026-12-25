# FICT-BRIDGE · 资金追踪核对稿

**范围**　虚构练习。只含一组兑换、一组有两端回执的跨链记录、一项未能核对的桥接与两笔资金池记录。映射由输入声明。

从 **S01** 向下游查到 7 条记录（含起点），记录 2 项停止或待查原因。相同资金可能多次转移，未合计沿途金额。

## 追到哪里

| 距离 | 事件 | 网络 | 转出 → 收款 | 数量 | 原表行 |
| --- | --- | --- | --- | --- | --- |
| 0 | S01 | Ethereum | Origin → A1 | 1000 USDT | events.csv#L2 |
| 1 | S02 | Ethereum | A1 → Router | 1000 USDT | events.csv#L3 |
| 2 | S03 | Ethereum | DexPool → A1 | 998 USDC | events.csv#L4 |
| 3 | B01 | Ethereum | A1 → BridgeA | 998 USDC | events.csv#L5 |
| 4 | B02 | BSC | BridgeB → B2 | 996 USDC | events.csv#L6 |
| 5 | M01 | BSC | B2 → MixPool | 500 USDC | events.csv#L7 |
| 5 | B03 | BSC | B2 → BridgeB | 496 USDC | events.csv#L9 |

距离按从起点经过的关系条数计算。下表箭头始终沿记录的资金方向。

| 前项 | 后项 | 连接依据 | 定位 |
| --- | --- | --- | --- |
| S01 | S02 | 同地址同资产时序候选 | events.csv#L3 |
| S02 | S03 | 兑换映射 | links.csv#L2 |
| S03 | B01 | 同地址同资产时序候选 | events.csv#L5 |
| B01 | B02 | 桥映射 | links.csv#L3 |
| B02 | M01 | 同地址同资产时序候选 | events.csv#L7 |
| B02 | B03 | 同地址同资产时序候选 | events.csv#L9 |

## 哪些地方需要继续核查

- **M01**　资金池存入，未连接提取
- **B03**　缺少唯一且字段一致的协议映射

## 协议映射 · 全部所给记录

| 协议 | 两端事件 | 状态 | 说明 | 原表行 |
| --- | --- | --- | --- | --- |
| DexExample | S02 → S03 | 字段相符 | 仅核对所给映射，协议原件仍需复核 | links.csv#L2 |
| BridgeExample | B01 → B02 | 字段相符 | 仅核对所给映射，协议原件仍需复核 | links.csv#L3 |
| BridgeExample | B03 →  | 待核 | 缺字段 对端事件、目标端标识、目标净额 | links.csv#L4 |

## 复核说明

- 仅核对所给材料。完全相同的重复事件行已合并 0 条。
- 以 result.json 的 path、event_refs 和各表行号复核原始整数、资产标识、时间和事件位置。
- 时间先后、共同往来和前序输出引用只提供核查方向。未分摊资金，未认定地址控制人。
- 未独立访问链节点、核验平台签章或验证标签真伪。定稿前由另一名获授权人员复核。
