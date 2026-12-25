# TraceWe Forensics

[中文](README.md) · [Agent instructions](SKILL.md) · [MIT](LICENSE)

A portable agent skill and an offline Python toolkit for reviewing authorized virtual asset records. The primary workflow and reports are in Chinese. Use Python 3.10+ with its standard library. No account or key is required.

```sh
python3 scripts/tracewe.py investigate examples/exchange --out review-01
python3 scripts/tracewe.py trace examples/exchange --seed W01 --out review-02
python3 scripts/tracewe.py trace examples/protocol --out review-03
python3 scripts/tracewe.py trace examples/bitcoin --direction up --seed U03 --out review-04
python3 -m unittest discover -s tests -v
```

Read `report.md` and `result.json` in each new output directory. Save the final SHA-256 line independently. To compare original inputs and outputs with that baseline, run:

```sh
python3 scripts/tracewe.py verify examples/exchange review-01 --pin YOUR_SAVED_64_HEX_DIGEST
```

A successful comparison concerns file content only. It does not authenticate a provider or prove ownership. Review all findings independently. The exchange example separates a confirmed row match from any claim about allocation through an internal ledger. The BTC example follows explicit previous outputs without assigning individual inputs to outputs.

Use the complete folder as an Agent Skill or read `SKILL.md` in an authorized workspace. Scripts do not contact external services. Agent hosts can have their own remote processing policies. Keep private records out of public repositories and unapproved services.

Data is supplied by the operator in normalized CSV and JSON. There is no live blockchain lookup, image recognition or universal exchange-statement parser. See [formats](references/formats.md), [examples](examples/README.md) and [security](SECURITY.md).
