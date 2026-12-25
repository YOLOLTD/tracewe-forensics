"""Bounded traversal of observed events. No flow apportionment."""
from collections import Counter, defaultdict, deque

from twchecks import check_links, check_receipts, group_leads, identify
from twdata import SCHEMA, addr, event_key, require, stamp, txkey

MAX_NODES, MAX_EDGES, MAX_SCANS = 1000, 4000, 100000


def outpoints(case):
    outputs, spends, inputs, by_spend = defaultdict(list), {}, set(), defaultdict(list)
    for e in case["events"].values():
        if e["kind"] == "utxo":
            outputs[txkey(e["tx_hash"])].append(e["id"])
    for r in case["prevouts"]:
        h, ph = txkey(r["spend_tx_hash"]), txkey(r["prev_tx_hash"])
        key = ("Bitcoin", ph, r["prev_index"])
        require(h != ph and (h, r["input_index"]) not in inputs and key not in spends,
                r["ref"] + " 重复输入、冲突花费或自引用")
        inputs.add((h, r["input_index"]))
        spends[key] = (h, r["ref"])
        by_spend[h].append((case["bykey"].get(key, {}).get("id"), r["ref"]))
    # Same-block spends can have equal timestamps. Validate acyclicity separately.
    incoming, children = Counter(), defaultdict(set)
    for (_, h, _), (target, _) in spends.items():
        incoming.setdefault(h, 0)
        if target not in children[h]:
            children[h].add(target)
            incoming[target] += 1
    queue = deque(h for h, count in incoming.items() if count == 0)
    while queue:
        for child in children[queue.popleft()]:
            incoming[child] -= 1
            if incoming[child] == 0:
                queue.append(child)
    require(not any(incoming.values()), "前序输出存在循环引用")
    return outputs, spends, by_spend


def walk(case, seed, direction, depth, services, links):
    ev = case["events"]
    require(seed in ev, "起始事件不存在")
    require(1 <= depth <= 12 and direction in ("down", "up"), "方向或追踪深度超出范围")
    down = direction == "down"
    arrival, departure = (("to_address", "from_address") if down
                          else ("from_address", "to_address"))
    terminal = ({"deposit": "交易所充值，需核平台账册", "mixer_in": "资金池存入，未连接提取"}
                if down else {"withdrawal": "平台提币，需核平台账册",
                              "mixer_out": "资金池提取，未连接存入"})
    protocol = {"bridge_send", "swap_in"} if down else {"bridge_receive", "swap_out"}
    entries = {"withdrawal", "swap_out", "bridge_receive", "mixer_out"} if down else {
        "deposit", "swap_in", "bridge_send", "mixer_in"}
    def key(e, side):
        ch = e["network"]
        return ch, addr(ch, e[side]), addr(ch, e["asset_id"])
    times = {k: stamp(v["time"]) for k, v in ev.items()}
    def order(i):
        return times[i], i
    adjacent = defaultdict(list)
    for i in sorted(ev, key=order):
        e = ev[i]
        if e["kind"] != "utxo" and e["kind"] not in entries:
            adjacent[key(e, departure)].append(i)
    mapped = {}
    for record in links:
        if record["status"] == "字段相符":
            mapped[record["source" if down else "destination"]] = record
    outputs, spends, bitcoin_inputs = outpoints(case)
    frontier = deque([seed])
    seen, edges, stops, scanned = {seed: 0}, [], [], 0
    truncated = False
    while frontier:
        i = frontier.popleft()
        a, hop = ev[i], seen[i]
        kind = a["kind"]
        def stop(note):
            stops.append({"event": i, "note": note})
        if hop >= depth:
            stop("已到指定深度")
            truncated = True
            continue
        if kind in terminal:
            stop(terminal[kind])
            continue
        if kind in protocol:
            r = mapped.get(i)
            if r is None:
                stop("缺少唯一且字段一致的协议映射")
                continue
            candidates = [(r["destination" if down else "source"],
                           "桥映射" if r["kind"] == "bridge" else "兑换映射", r["ref"])]
        elif kind == "utxo":
            if down:
                h, loc = spends.get(event_key(a), ("", ""))
                candidates = ((j, "前序输出引用", loc) for j in outputs[h])
            else:
                candidates = ((j, "前序输出引用", loc) for j, loc in
                              bitcoin_inputs[txkey(a["tx_hash"])])
        else:
            chain, wallet, _ = key(a, arrival)
            if (chain, wallet) in services:
                stop("到达服务节点，需核对服务记录")
                continue
            adjacent_ids = adjacent[key(a, arrival)]
            candidates = ((j, "同地址同资产时序候选", ev[j]["ref"])
                          for j in (adjacent_ids if down else reversed(adjacent_ids)))
        found, ambiguous, missing = False, False, False
        for j, basis, ref in candidates:
            scanned += 1
            if scanned > MAX_SCANS or len(edges) >= MAX_EDGES:
                stop("达到本地计算上限，仍有分支待查")
                return seen, edges, stops, True
            if j is None:
                missing = True
                continue
            if j == i:
                continue
            src, dst = (i, j) if down else (j, i)
            if kind not in protocol:
                if times[src] > times[dst]:
                    if kind == "utxo":
                        missing = True
                    continue
                if kind != "utxo" and times[src] == times[dst]:
                    ambiguous = True
                    continue
            if j not in seen:
                if len(seen) >= MAX_NODES:
                    stop("超过事件数限制，仍有分支待查")
                    return seen, edges, stops, True
                seen[j] = hop + 1
                frontier.append(j)
            found = True
            edges.append({"source": src, "destination": dst, "basis": basis, "ref": ref})
        if ambiguous:
            stop("同一时刻的其他记录顺序待核")
        if missing:
            stop("前序输出缺失或时间冲突")
        if not (found or ambiguous or missing):
            stop("所给范围内缺少可接续的记录")
    return seen, edges, stops, truncated


def analyze(case, mode="investigate", seed=None, direction="down", depth=6):
    require(mode in ("trace", "investigate"), "未知工作流")
    start = seed or case["meta"]["seed"]
    services, labels = identify(case)
    links = check_links(case)
    seen, edges, stops, truncated = walk(case, start, direction, depth, services, links)
    investigation = mode == "investigate"
    receipts, starts = check_receipts(case) if investigation else ([], [])
    return dict(schema=SCHEMA, case_id=case["meta"]["case_id"], coverage=case["meta"]["coverage"],
                mode=mode, seed=start, direction=direction, depth=depth,
                scope_limited=truncated, duplicates=case["duplicates"],
                path=[dict(case["events"][k], hop=d) for k, d in seen.items()],
                edges=edges, stops=stops, links=links,
                labels=labels if investigation else [], receipts=receipts, origins=case["origins"],
                new_seeds=starts,
                groups=group_leads(case["events"], services) if investigation else [],
                event_refs={k: v["ref"] for k, v in case["events"].items()})
