# TraceWe Forensics

**智能追踪与调查取证 · 可移植 Agent Skill 与离线核查工具**

[English](README.en.md) · [智能体入口](SKILL.md) · [输入格式](references/formats.md) · [虚构练习](examples/README.md) · [回函示例](walkthrough/exchange.md) · [路径示例](walkthrough/protocol.md) · [MIT](LICENSE)

从一笔转移开始，读出资金经过哪些地址、停在哪里、下一步还要核对哪些材料。给出交易所回函后，逐行比对并把可以单独查的提币记录列出来。适合在授权环境里复核虚拟资产流水，也适合用虚构材料培训和测试。

用支持 Agent Skills 的客户端可以直接以中文提问。单独使用命令行时，只需 Python 3.10 及以上版本，无需安装第三方库、注册账号、配置模型或提供密钥。

## 三分钟跑一遍

解压后进入含有本文件的 `tracewe-forensics` 目录。以下用 Python 3，Windows 可把 `python3` 换为 `py -3`。输出目录必须是尚未使用的新目录。

```sh
python3 scripts/tracewe.py investigate examples/exchange --out review-01
python3 scripts/tracewe.py trace examples/exchange --seed W01 --out review-02
```

打开 `review-01/report.md`。虚构的 10,000 USDT 在 D01 进入平台。4 行回函有 2 行字段相符，另有 1 行金额差异和 1 行缺少事件位置。W01 是同一平台账户的另一笔提币。第二条命令可以检查其后续分支。缺少内部流水与余额，不能将这次提币直接归给先前充值。

| 命令 | 负责什么 | 看哪里 |
| --- | --- | --- |
| `trace` | 指定一笔事件向上或向下追踪。保留分支、协议映射和断点 | `path`、`edges`、`stops` |
| `investigate` | 包含追踪，另对全份材料核对回函、标签、归集及分发线索 | `receipts`、`new_seeds`、`groups`、`origins` |
| `verify` | 根据另存的清单摘要，检查输入、原件和核对稿的字节 | 终端结果和退出码 |

## 让智能体使用

将整个 `tracewe-forensics` 文件夹放进兼容客户端允许使用的技能目录。保留 `SKILL.md`、`scripts`、`agents`、`examples` 和 `references` 的相对路径。也可以把本项目作为只读工作区，让助手先阅读根目录的 `SKILL.md`。

可直接提出这些问题。

> 请按 tracewe-forensics 核对 examples/exchange。钱到哪了？回函哪一行对不上？找出能另起追踪的提币，并说明还缺什么。

> 看 examples/protocol 的 S01。兑换后收到了什么？过桥之后有多少进了池？有没有证据能对应到提取记录？

> 从 examples/bitcoin 的 U03 反查前序输出，给出原表行号和仍不确定的关系。

脚本默认只读本地材料。外部智能体宿主可能另有数据传输策略，敏感材料仅在经批准的本地或受控环境处理。

## 如何验证

运行分析时，终端最后一行给出清单的 SHA-256。将它独立保存。复核时替换下方占位值，不能从待核材料临时重算后当作原始基准。

```sh
python3 scripts/tracewe.py verify examples/exchange review-01 --pin YOUR_SAVED_64_HEX_DIGEST
python3 -m unittest discover -s tests -v
```

一个输出目录包括人读核对稿、可复算的 JSON 以及清单。清单不会自带可信时间、签名或出具机构认证。程序保留原始整数字符串，不把多跳转移累计为涉案金额。

## 数据边界

- 接受整理后的 Ethereum、BSC、TRON、Bitcoin 事件表。输入可以是脱敏代号，无需连接任何节点。字段样例见 [formats.md](references/formats.md)。
- 跨链、兑换依赖所给的两端记录和协议映射。交易所内部流水与混币池进出不自动配对。程序不抓取区块、查询实名、解密受保护材料或调用商业情报库。
- 对 PDF、电子表格和图片可登记原件、计算摘要、引用页行。须先在授权环境整理为标准 CSV。本版没有自动识别扫描件或任意平台表格的功能。
- 调查结果是复核底稿。需要另行验证数据来源、账号归属、时间、完整度和适用权限。

## 项目结构

| 文件 | 内容 |
| --- | --- |
| [SKILL.md](SKILL.md) | 中文自然语言工作流入口 |
| [tracing.md](references/tracing.md) | 智能追踪、协议核对、路径停止条件 |
| [investigation.md](references/investigation.md) | 智能调查取证、回函整理、归属与移交 |
| [review.md](references/review.md) | 可填写的人工复核底稿 |
| [scripts](scripts) | 本地核对程序和清单比对 |
| [tests](tests) | 无网络依赖的回归测试 |

## 开源与参与

这是独立编写的开源工具，版本独立于其他产品。打包形式参考 [Viprasol-Tech/onchain-forensics](https://github.com/Viprasol-Tech/onchain-forensics) 与 [Agent Skills 规范](https://agentskills.io/specification)。不含商业系统实现、生产凭据和真实案卷。

代码和自编文档按 [MIT 许可证](LICENSE) 提供。仅用虚构测试材料参与贡献。请阅读[贡献说明](CONTRIBUTING.md)与[安全说明](SECURITY.md)。
