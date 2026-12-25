"""Compact Markdown for human review. JSON keeps all fields and decisions."""
from html import escape

from twdata import fmt


def md(value):
    s = escape(str(value), quote=False)
    for c in "\\|`*_[]!~":
        s = s.replace(c, "\\" + c)
    return s


def table(header, rows):
    def line(fields):
        return "| " + " | ".join(md(x) for x in fields) + " |"
    return [line(header), line(["---"] * len(header)), *map(line, rows)]


def report(r):
    inv = r["mode"] == "investigate"
    case = md(r["case_id"])
    direct = "向下游" if r["direction"] == "down" else "向上游"
    title = "调查取证核对稿" if inv else "资金追踪核对稿"
    out = [f"# {case} · {title}", "", "**范围**　" + md(r["coverage"]), "",
           f"从 **{md(r['seed'])}** {direct}查到 {len(r['path'])} 条记录（含起点），"
           f"记录 {len(r['stops'])} 项停止或待查原因。相同资金可能多次转移，未合计沿途金额。", ""]
    if r["scope_limited"]:
        out += ["> 已达到查询上限，部分分支未展开。", ""]
    if inv and r["receipts"]:
        matched = sum(x["status"] == "字段相符" for x in r["receipts"])
        out += [f"所给回函共 {len(r['receipts'])} 行，字段相符 {matched} 行，"
                f"其余待补或冲突 {len(r['receipts'])-matched} 行。"
                f"可另起追踪的提币记录 {len(r['new_seeds'])} 条。", ""]
    out += ["## 追到哪里", ""]
    out += table(["距离", "事件", "网络", "转出 → 收款", "数量", "原表行"],
                 [(e["hop"], e["id"], e["network"],
                   ("前序输出" if e["kind"] == "utxo" else e["from_address"]) + " → " + e["to_address"],
                   fmt(e["amount_raw"], e["decimals"]) + " " + e["symbol"], e["ref"]) for e in r["path"]])
    out += ["", "距离按从起点经过的关系条数计算。下表箭头始终沿记录的资金方向。", ""]
    if r["edges"]:
        out += table(["前项", "后项", "连接依据", "定位"],
                     [(e["source"], e["destination"], e["basis"], e["ref"]) for e in r["edges"]])
        out += [""]
    out += ["## 哪些地方需要继续核查", ""]
    out += [f"- **{md(x['event'])}**　{md(x['note'])}" for x in r["stops"]]
    if not r["stops"]:
        out += ["当前范围内无额外停止提示，请核实取数范围。"]
    if r["links"]:
        out += ["", "## 协议映射 · 全部所给记录", ""]
        out += table(["协议", "两端事件", "状态", "说明", "原表行"],
                     [(x["protocol"], x["source"] + " → " + x["destination"], x["status"],
                       x["note"], x["ref"]) for x in r["links"]])
    if inv:
        out += ["", "## 平台回函 · 全部所给记录", ""]
        if r["receipts"]:
            out += table(["流水号", "链上事件", "状态", "核查点", "原表行"],
                         [(x["record_id"], (x["event"] + " · " + r["event_refs"][x["event"]]) if x["event"] else "未定位", x["status"], x["note"], x["ref"])
                          for x in r["receipts"]])
        else:
            out += ["没有提供结构化回函。涉及平台内部流转时，请补充账户明细及对应充提币流水。"]
        if r["new_seeds"]:
            out += ["", "### 可另起追踪的提币", "",
                    "仅表明同平台、同账户有较早充值。需补查期初余额、内部划转、成交记录及手续费。", ""]
            for x in r["new_seeds"]:
                out += [f"- {md(x['platform'])} / {md(x['account'])}　**{md(x['id'])}**　{md(x['ref'])}"]
        out += ["", "## 地址线索 · 全部所给记录", ""]
        if r["labels"]:
            out += table(["网络", "地址", "标签", "来源 / 时间", "状态", "原表行"],
                         [(x["network"], x["address"], x["label"], x["source"] + " / " + x["as_of"],
                           x["status"], x["ref"]) for x in r["labels"]])
            out += [""]
        if not r["groups"]:
            out += ["所给普通转移中没有满足分组条件的记录。"]
        for g in r["groups"]:
            ids = g["events"]
            short = "、".join(map(md, ids[:8])) + (" 等" if len(ids) > 8 else "")
            out += [f"- {g['kind']}　{g['network']} / {md(g['asset_id'])}　**{md(g['via'])}**　"
                    f"{len(g['peers'])} 个对手地址，见 {short}。"]
        if r["groups"]:
            out += ["", "优先排查代收、批量付款和公共服务。完整事件和对手地址见 result.json 的 groups。"]
    if r["origins"]:
        out += ["", "## 原件定位 · 据材料登记表", ""]
        out += table(["整理表行号", "原件代号", "页码或单元格", "登记行"],
                     [(x["table"] + "#L" + x["row"], x["filename"], x["locator"], x["ref"])
                      for x in r["origins"]])
    out += ["", "## 复核说明", "",
            f"- 仅核对所给材料。完全相同的重复事件行已合并 {len(r['duplicates'])} 条。",
            "- 以 result.json 的 path、event_refs 和各表行号复核原始整数、资产标识、时间和事件位置。",
            "- 时间先后、共同往来和前序输出引用只提供核查方向。未分摊资金，未认定地址控制人。",
            "- 未独立访问链节点、核验平台签章或验证标签真伪。定稿前由另一名获授权人员复核。", ""]
    return "\n".join(out).encode("utf-8")
