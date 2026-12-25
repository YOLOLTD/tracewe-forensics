"""Independent joins for protocol and platform records. Input assertions stay attributed."""
from collections import Counter, defaultdict
from twdata import addr, event_key, fmt, stamp


NAMES = {"out_raw": "目标净额", "out_asset": "目标资产", "recipient": "接收地址",
         "source": "来源事件", "destination": "对端事件", "receive_ref": "目标端标识",
         "send_ref": "源端标识", "asset_id": "资产标识", "amount_raw": "原始金额",
         "network": "网络", "tx_hash": "交易哈希", "direction": "方向",
         "decimals": "精度", "address": "收款地址", "event_index": "事件位置",
         "platform": "平台", "account_ref": "账户标识", "record_id": "流水号",
         "booked_at": "入账时间", "kind": "类型", "protocol": "协议", "out_network": "目标网络"}


def names(fields):
    return "、".join(NAMES.get(k, k) for k in fields)


def missing(r):
    return [k for k, v in r.items() if not v]


def link_reason(r, a, b):
    if missing(r):
        return "缺字段 " + names(missing(r))
    if not a or not b:
        return "未提供两端事件"
    src, dst = a["network"], b["network"]
    if (dst, addr(dst, b["asset_id"]), b["amount_raw"], addr(dst, b["to_address"])) != (
           r["out_network"], addr(dst, r["out_asset"]), r["out_raw"], addr(dst, r["recipient"])):
        return "目标网络、资产、净数量或接收地址不符"
    if r["send_ref"] != r["receive_ref"]:
        return "两端业务标识不符"
    kinds = a["kind"], b["kind"]
    if r["kind"] == "bridge":
        if src == dst or kinds != ("bridge_send", "bridge_receive"):
            return "桥接方向或链不符"
        if stamp(b["time"]) < stamp(a["time"]):
            return "目标时间早于源端，需核对时间基准"
    elif r["kind"] == "swap":
        if kinds != ("swap_in", "swap_out") or event_key(a)[:2] != event_key(b)[:2]:
            return "兑换缺少同链同交易的输入与输出"
        if addr(src, a["asset_id"]) == addr(dst, b["asset_id"]):
            return "兑换缺少不同资产"
        if stamp(b["time"]) != stamp(a["time"]):
            return "同笔交易的时间不一致"
    else:
        return "不支持此种对应关系"
    return ""


def check_links(case):
    links, events = case["links"], case["events"]
    used = Counter(r[k] for r in links for k in ("source", "destination") if r[k])
    # A shared identifier on either side must not silently choose a winner.
    identifiers = Counter((r["protocol"], key) for r in links for key in
                          {r["send_ref"], r["receive_ref"]} if key)
    results = []
    for r in links:
        a, b = events.get(r["source"]), events.get(r["destination"])
        reason = link_reason(r, a, b)
        if any(used[r[k]] > 1 for k in ("source", "destination")) or any(
                identifiers[r["protocol"], r[k]] > 1 for k in ("send_ref", "receive_ref")):
            reason = "事件或协议标识对应多项，暂停连接"
        results.append({**r, "status": "待核" if reason else "字段相符",
                        "note": reason or "仅核对所给映射，协议原件仍需复核"})
    return results


def check_receipts(case):
    rows = case["receipts"]
    counts = Counter(event_key(r) for r in rows)
    ids = Counter((r["platform"], r["record_id"]) for r in rows if r["record_id"])
    results, accounts = [], defaultdict(lambda: {"deposit": [], "withdrawal": []})
    for r in rows:
        e = case["bykey"].get(event_key(r))
        kind = r["direction"]
        status = "待补"
        if missing(r):
            note = "缺字段 " + names(missing(r))
        elif kind not in ("deposit", "withdrawal"):
            note = "平台内部记录需单独核对"
        elif ids[r["platform"], r["record_id"]] > 1 or counts[event_key(r)] > 1:
            status, note = "冲突", "平台流水号或事件位置重复"
        elif not e:
            note = "材料中找不到对应网络、交易及事件位置"
        else:
            chain = e["network"]
            diffs = [k for k in ("decimals", "amount_raw") if r[k] != e[k]]
            if addr(chain, e["asset_id"]) != addr(chain, r["asset_id"]):
                diffs.append("asset_id")
            if kind != e["kind"]:
                diffs.append("direction")
            if addr(chain, r["address"]) != addr(chain, e["to_address"]):
                diffs.append("address")
            if diffs:
                status, note = "冲突", "不符字段 " + names(diffs)
                if "amount_raw" in diffs and not {"decimals", "asset_id"}.intersection(diffs):
                    delta = int(r["amount_raw"]) - int(e["amount_raw"])
                    unit = " " + e["symbol"]
                    gap = ("+" if delta > 0 else "-") + fmt(abs(delta), e["decimals"])
                    note += ("。回函 " + fmt(r["amount_raw"], r["decimals"]) + unit
                             + "，链上记录 " + fmt(e["amount_raw"], e["decimals"]) + unit
                             + "，差额 " + gap + unit)
            else:
                status, note = "字段相符", "所列字段一致，平台记账时间单列"
                accounts[r["platform"], r["account_ref"]][kind].append((e, r))
        results.append({**r, "event": e["id"] if e else None, "status": status, "note": note})
    starts = []
    for (platform, account), legs in sorted(accounts.items()):
        if not legs["deposit"]:
            continue
        # A separate search pivot, never an edge in the transfer graph.
        # Existence of an earlier credit is enough to flag a review point.
        # Do not assign a particular deposit to a withdrawal or build a cartesian product.
        chronological = lambda leg: (stamp(leg[0]["time"]), leg[0]["id"])
        credits = sorted(legs["deposit"], key=chronological)
        index, earliest = 0, None
        for e, r in sorted(legs["withdrawal"], key=chronological):
            while index < len(credits) and stamp(credits[index][0]["time"]) < stamp(e["time"]):
                booking = stamp(credits[index][1]["booked_at"])
                earliest = min(earliest, booking) if earliest else booking
                index += 1
            if earliest and earliest < stamp(r["booked_at"]):
                starts.append({"id": e["id"], "platform": platform, "account": account,
                               "ref": r["ref"], "basis": "同平台同账号存在更早的匹配充值"})
    return results, starts


def identify(case):
    labels = defaultdict(list)
    for r in case["labels"]:
        labels[r["network"], addr(r["network"], r["address"])].append(r)
    services, claims = set(), []
    for key, rows in sorted(labels.items()):
        if any(r["category"] != "other" for r in rows):
            services.add(key)
        names = {(r["category"], r["label"]) for r in rows}
        state = "多种说法，需核对" if len(names) > 1 else "来源声明"
        claims.extend({**r, "status": state} for r in rows)
    for e in case["events"].values():
        # Exclude known intermediaries even when labels.csv is absent.
        side = None
        if e["kind"] in ("deposit", "swap_in", "bridge_send", "mixer_in"):
            side = "to_address"
        if e["kind"] in ("withdrawal", "swap_out", "bridge_receive", "mixer_out"):
            side = "from_address"
        if side:
            services.add((e["network"], addr(e["network"], e[side])))
    return services, claims


def group_leads(events, services):
    buckets = defaultdict(lambda: defaultdict(list))
    for e in events.values():
        if e["kind"] != "transfer":
            continue
        net = e["network"]
        a, b = (addr(net, e[k]) for k in ("from_address", "to_address"))
        if a == b or (net, a) in services or (net, b) in services:
            continue
        asset = addr(net, e["asset_id"])
        buckets[net, asset, "共同来源", a][b].append(e["id"])
        buckets[net, asset, "共同去向", b][a].append(e["id"])
    return [dict(network=n, asset_id=asset, kind=kind, via=via,
                 peers=sorted(entries), events=sorted(i for v in entries.values() for i in v))
            for (n, asset, kind, via), entries in sorted(buckets.items()) if len(entries) >= 2]
