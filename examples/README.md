# 三组虚构复核练习

目录中所有地址、交易、账号和合约都是虚构代号。从项目根目录执行，不使用公网服务。每次使用新的输出目录。

## 1　充值和提币分开查

```sh
python3 scripts/tracewe.py investigate examples/exchange --out review-01
python3 scripts/tracewe.py trace examples/exchange --seed W01 --out review-02
```

**问题**　这笔 10,000 USDT 是否可以直接接到 9,400 USDT 提币？

T01 到 D01 后停在 GateX。IN01 和 OUT01 分别找到链上记录。二者涉及同一脱敏账户，只能把 W01 作为单独核查的起点。缺少期初余额、完整成交与内部划转，不能把 600 USDT 的差额归为手续费或某笔损失。

IN02 的回函写 501 USDT，D02 记 500 USDT。回看 `receipts.csv` 第 4 行、`events.csv` 第 4 行和 `originals/R01.txt` 第 4 行。OUT02 缺事件序号，还需原交易及日志。GateX 存在两种标签，应核实对应时段的地址角色。

第二次运行可见 W01 后经 B1 分往 C1 与 C2，并各有后续到 Hub 的记录。以上为先后往来，尚未核算资金归属。

## 2　兑换、跨链与资金池

```sh
python3 scripts/tracewe.py trace examples/protocol --out review-03
```

S01 起查。按材料映射，S02 与 S03 为同笔兑换，B01 与 B02 可核对到 BSC 侧的 996 USDC。两条后续记录为 500 USDC 存入和 496 USDC 再次发起跨链。M02 虽与存入金额相同，也不能自动归到这条路径。B03 没有目标端事件，标为待核。

## 3　Bitcoin 输出反查

```sh
python3 scripts/tracewe.py trace examples/bitcoin --direction up --seed U03 --out review-04
```

U03 所在交易引用 U01 与 U02。不能分配每一个输入对 U03 的具体贡献。U05 使用与 U01 相同的脚本，但没有前序输出引用关系，因此不接入。

## 如何做反例

复制虚构的 protocol 目录，在副本内把 `links.csv` 第 3 行的 receive_ref 从 msg71 改为 msg99。使用新的输出目录重跑。路径应停在 B01。原始输出保持不变。
