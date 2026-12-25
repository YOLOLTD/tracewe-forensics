"""Read a bounded local case directory. No network or package dependencies."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import stat
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "tracewe-forensics/1"
HEADERS = {
    "events.csv": "id,network,tx_hash,event_index,kind,asset_id,symbol,decimals,amount_raw,from_address,to_address,time",
    "links.csv": "kind,source,destination,protocol,send_ref,receive_ref,out_network,out_asset,out_raw,recipient",
    "receipts.csv": "direction,platform,account_ref,record_id,network,tx_hash,event_index,asset_id,decimals,amount_raw,address,booked_at",
    "labels.csv": "network,address,category,label,source,as_of",
    "origins.csv": "table,row,filename,locator",
    "prevouts.csv": "spend_tx_hash,input_index,prev_tx_hash,prev_index",
}
REQUIRED = {"case.json", "events.csv"}
ALLOWED = set(HEADERS) | REQUIRED
KINDS = {"transfer", "swap_in", "swap_out", "bridge_send", "bridge_receive",
         "deposit", "withdrawal", "mixer_in", "mixer_out", "utxo"}
CATEGORIES = {"exchange", "bridge", "dex", "mixer", "service", "other"}
NETWORKS = {"Ethereum", "BSC", "TRON", "Bitcoin"}
LIMIT = 8 * 1024 * 1024
MAX_ROWS = 10000
TOKEN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:/@+\-]{0,159}")
COUNTER = re.compile(r"0|[1-9][0-9]{0,77}")


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
            + "\n").encode("utf-8")


def parse_json(raw):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, "JSON 字段重复")
            result[k] = v
        return result
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)


def read_file(path: Path, maximum=LIMIT):
    require(stat.S_ISREG(path.lstat().st_mode), "仅接受普通文件，不能使用符号链接")
    with path.open("rb") as handle:
        data = handle.read(maximum + 1)
    require(len(data) <= maximum, "文件超出大小限制")
    return data


def snapshot(path: Path):
    require(path.is_dir() and not path.is_symlink(), "请选择独立材料目录")
    names = {p.name for p in path.iterdir()}
    require(REQUIRED <= names <= ALLOWED | {"originals"}, "材料目录须有 case.json、events.csv，仅允许约定的附件")
    files = {n: read_file(path / n) for n in sorted(names - {"originals"})}
    require(("originals" in names) == ("origins.csv" in names),
            "原件目录与 origins.csv 必须成对提供")
    if "originals" in names:
        directory = path / "originals"
        require(not directory.is_symlink() and directory.is_dir(), "原件目录无效")
        size, found = 0, set()
        for p in directory.iterdir():
            require(len(found) < 32 and p.name.lower() not in found
                    and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\.(pdf|xlsx|json|txt|csv|png|jpg)", p.name),
                    "原件名称、类型或数量不符合约定")
            raw = read_file(p, 32 * 1024 * 1024 - size)
            require(raw, "原件为空")
            found.add(p.name.lower())
            files["originals/" + p.name] = raw
            size += len(raw)
        require(found, "原件目录为空")
    return files


def text_ok(v, length=160):
    return isinstance(v, str) and 0 < len(v) <= length and v.isprintable() and v == v.strip()


def stamp(s):
    require(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)", s),
            "时间必须含秒和时区")
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def addr(chain, raw):
    # Never fold case for TRON or Bitcoin. Keep opaque aliases literal.
    if chain in ("Ethereum", "BSC") and re.fullmatch("0[xX][0-9a-fA-F]{40}", raw):
        return raw.lower()
    return raw


def txkey(raw):
    return raw.lower() if re.fullmatch("(?:0[xX])?[0-9A-Fa-f]{64}", raw) else raw


def event_key(r):
    return r["network"], txkey(r["tx_hash"]), r["event_index"]


def fmt(raw, scale):
    value = str(raw).zfill(int(scale) + 1)
    if not int(scale):
        return value
    return (value[:-int(scale)] + "." + value[-int(scale):]).rstrip("0").rstrip(".")


def rows(name, files):
    if name not in files:
        return []
    data = io.StringIO(files[name].decode("utf-8-sig"), newline="")
    table = csv.reader(data, strict=True)
    header = HEADERS[name].split(",")
    require(next(table, None) == header, name + " 表头不符，请对照 references/formats.md")
    result = []
    for idx, items in enumerate(table, 2):
        ref = f"{name}#L{idx}"
        require(idx <= MAX_ROWS + 1 and table.line_num == idx,
                ref + " 超过行数限制或有跨行字段")
        require(len(items) == len(header), ref + " 列数不符")
        r = dict(zip(header, items))
        for k, v in r.items():
            # Empty secondary fields are unresolved, never wildcard identifiers.
            if not v and name in ("receipts.csv", "links.csv"):
                continue
            require(text_ok(v), ref + " 空值或控制字符")
            if k not in {"time", "booked_at", "as_of", "label", "source", "locator"}:
                require(TOKEN.fullmatch(v), ref + " 标识不符合格式")
            if k in ("network", "out_network"):
                require(v in NETWORKS, ref + " 不支持的网络")
            if k in ("event_index", "input_index", "prev_index", "decimals",
                     "amount_raw", "out_raw"):
                require(COUNTER.fullmatch(v), ref + " 数量及序号须为规范非负整数字符串")
                if k == "decimals":
                    require(int(v) <= 36, ref + " 精度超限")
                if k in ("amount_raw", "out_raw"):
                    require(int(v) > 0, ref + " 数量必须为正数")
            if k in ("time", "as_of", "booked_at"):
                try:
                    stamp(v)
                except (ValueError, OverflowError) as error:
                    raise ValueError(ref + " 时间或时区无效") from error
        r["ref"] = ref
        result.append(r)
    return result


def parse(files):
    meta = parse_json(files["case.json"])
    require(type(meta) is dict and set(meta) == {"schema", "case_id", "seed", "coverage"}
            and meta["schema"] == SCHEMA, "case.json 字段或版本不符")
    require(all(isinstance(meta[k], str) and TOKEN.fullmatch(meta[k])
                for k in ("case_id", "seed")) and text_ok(meta["coverage"], 360),
            "case.json 标识或范围不符")
    events, bykey, assets, tx_times = {}, {}, {}, {}
    duplicates = []
    for row in rows("events.csv", files):
        loc = row["ref"]
        require(row["kind"] in KINDS, loc + " 未知事件类型")
        btc = row["network"] == "Bitcoin"
        require((row["kind"] == "utxo") == btc, loc + " 链与事件类型不符")
        if btc:
            require((row["asset_id"], row["symbol"], row["decimals"], row["from_address"])
                    == ("BTC", "BTC", "8", "NA"), loc + " 请按 Bitcoin 输出格式填写")
        asset = row["network"], addr(row["network"], row["asset_id"])
        info = row["decimals"], row["symbol"]
        require(assets.setdefault(asset, info) == info, loc + " 同一资产精度或名称冲突")
        key = event_key(row)
        instant = stamp(row["time"])
        require(tx_times.setdefault(key[:2], instant) == instant, loc + " 同笔交易的时间冲突")
        if row["id"] in events:
            old = events[row["id"]]
            require(all(row[k] == old[k] for k in row if k != "ref"),
                    loc + " 同一编号内容冲突")
            duplicates.append([old["ref"], loc])
            continue
        require(key not in bykey, loc + " 同一事件位置使用了不同编号")
        events[row["id"]] = row
        bykey[key] = row
    require(meta["seed"] in events, "case.json 起始事件不存在")
    labels = rows("labels.csv", files)
    require(all(r["category"] in CATEGORIES for r in labels), "标签类别无效")
    origins = rows("origins.csv", files)
    attached = {n for n in files if n.startswith("originals/")}
    line_counts = {n: len(files[n].splitlines()) for n in HEADERS if n in files}
    for r in origins:
        require(r["table"] in line_counts and r["table"] != "origins.csv"
                and re.fullmatch(r"[1-9][0-9]{0,5}", r["row"])
                and 2 <= int(r["row"]) <= line_counts[r["table"]]
                and "originals/" + r["filename"] in attached,
                r["ref"] + " 原件或材料行不存在")
    require(attached == {"originals/" + r["filename"] for r in origins}, "存在未登记的原件")
    return dict(origins=origins, meta=meta, events=events, bykey=bykey, duplicates=duplicates,
                labels=labels, links=rows("links.csv", files),
                receipts=rows("receipts.csv", files), prevouts=rows("prevouts.csv", files))
