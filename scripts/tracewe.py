#!/usr/bin/env python3
"""TraceWe offline case review. Python 3.10+, standard library only."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

from twdata import SCHEMA, encode, parse, read_file, require, sha, snapshot
from twgraph import analyze
from twreport import report

VERSION = "0.1.0"
PRODUCTS = {"report.md", "result.json"}


def digests(files):
    return {name: {"sha256": sha(raw), "bytes": len(raw)} for name, raw in files.items()}


def make(folder, target, mode, seed=None, direction="down", depth=6):
    require(not target.exists() and not target.is_symlink(), "输出目录已存在，请换新名称")
    require(not target.resolve().is_relative_to(folder.resolve()), "输出须在材料目录之外")
    inputs = snapshot(folder)
    result = analyze(parse(inputs), mode, seed, direction, depth)
    result["tool_version"] = VERSION
    products = {"result.json": encode(result), "report.md": report(result)}
    manifest = encode(dict(schema=SCHEMA, tool_version=VERSION, inputs=digests(inputs),
                           outputs=digests(products),
                           options={k: result[k] for k in ("mode", "seed", "direction", "depth")}))
    # Exclusive create protects an existing review. The manifest is committed last.
    target.mkdir(mode=0o700)
    for name, raw in {**products, "manifest.json": manifest}.items():
        with (target / name).open("xb") as out:
            out.write(raw)
    return sha(manifest)


def verify(folder, target, pin):
    require(re.fullmatch("[0-9a-fA-F]{64}", pin), "需要独立保存的完整清单摘要")
    require(target.is_dir() and not target.is_symlink(), "核对稿目录无效")
    require({p.name for p in target.iterdir()} == PRODUCTS | {"manifest.json"}, "输出文件集合改变")
    raw = read_file(target / "manifest.json")
    require(sha(raw) == pin.lower(), "清单摘要与外部基准不符")
    data = json.loads(raw)
    require(isinstance(data, dict) and data.get("schema") == SCHEMA, "清单格式不符")
    require(digests(snapshot(folder)) == data.get("inputs"), "输入内容或文件集合改变")
    outputs = {name: read_file(target / name, 128 * 1024 * 1024) for name in PRODUCTS}
    require(digests(outputs) == data.get("outputs"), "核对稿发生改变")
    return True


def main():
    cli = argparse.ArgumentParser(description="TraceWe 授权材料离线核查", allow_abbrev=False)
    cli.add_argument("--version", action="version", version=VERSION)
    sub = cli.add_subparsers(dest="mode", required=True)
    for cmd, desc in [("trace", "资金追踪"), ("investigate", "追踪、回函匹配与地址线索")]:
        p = sub.add_parser(cmd, help=desc, allow_abbrev=False)
        p.add_argument("case", type=Path)
        p.add_argument("--out", required=True, type=Path)
        p.add_argument("--seed", help="起始事件编号，缺省使用 case.json 的 seed")
        p.add_argument("--direction", choices=["down", "up"], default="down")
        p.add_argument("--depth", type=int, default=6, help="1 至 12，默认 6")
    p = sub.add_parser("verify", help="只读比对材料和输出", allow_abbrev=False)
    p.add_argument("case", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--pin", required=True, help="独立保存的清单 SHA-256")
    args = cli.parse_args()
    try:
        if args.mode == "verify":
            verify(args.case, args.output, args.pin)
            print("通过。输入和核对稿字节与所给清单基准相符。")
        else:
            pin = make(args.case, args.out, args.mode, args.seed, args.direction, args.depth)
            print("已生成 report.md、result.json、manifest.json。请另行保存清单 SHA-256。")
            print(pin)
    except (OSError, UnicodeError, csv.Error, RecursionError, OverflowError):
        print("无法安全读写。请检查目录、权限、文件编码或大小。", file=sys.stderr)
        return 2
    except ValueError as exc:
        print("未通过核对。", exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
