"""Tests use only fictional records. No network, model or credentials."""
import csv
import io
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from tracewe import make, verify
from twdata import addr, fmt, parse, snapshot
from twgraph import analyze
from twreport import report


def files(name="exchange"):
    return snapshot(ROOT / "examples" / name)


def change(data, name, i, **fields):
    entries = list(csv.DictReader(io.StringIO(data[name].decode())))
    entries[i].update(fields)
    buf = io.StringIO()
    wr = csv.DictWriter(buf, fieldnames=entries[0].keys())
    wr.writeheader()
    wr.writerows(entries)
    data[name] = buf.getvalue().encode()
    return data


def run_case(data=None, **kwargs):
    return analyze(parse(data if data is not None else files()), **kwargs)


def ids(r):
    return [e["id"] for e in r["path"]]


class Trace(unittest.TestCase):
    def test_stop_on_exchange(self):
        r = run_case()
        self.assertEqual(ids(r), ["T01", "D01"])
        self.assertNotIn("W01", ids(r))
        self.assertIn("平台", r["stops"][0]["note"])

    def test_restart_and_branches(self):
        r = run_case(seed="W01", mode="trace")
        self.assertEqual(ids(r), ["W01", "T02", "T03", "T04", "T05"])
        self.assertFalse(r["receipts"] or r["new_seeds"])

    def test_upstream_direction_in_edges(self):
        r = run_case(seed="T04", direction="up")
        self.assertEqual(ids(r), ["T04", "T02", "W01"])
        self.assertEqual(r["edges"][0]["source"], "T02")

    def test_swap_bridge_stop_on_mixer(self):
        r = run_case(files("protocol"))
        self.assertEqual(ids(r), ["S01", "S02", "S03", "B01", "B02", "M01", "B03"])
        self.assertNotIn("M02", ids(r))
        self.assertEqual({s["event"] for s in r["stops"]}, {"M01", "B03"})
        self.assertEqual([i["status"] for i in r["links"]], ["字段相符", "字段相符", "待核"])

    def test_bridge_reversal(self):
        self.assertEqual(ids(run_case(files("protocol"), seed="B02", direction="up")),
                         ["B02", "B01", "S03", "S02", "S01"])

    def test_bridge_mismatches(self):
        for key in ("out_asset", "recipient", "receive_ref", "out_network", "out_raw"):
            v = {"out_network": "Ethereum", "out_raw": "999"}.get(key, "wrong")
            with self.subTest(key=key):
                d = change(files("protocol"), "links.csv", 1, **{key: v})
                self.assertNotIn("B02", ids(run_case(d)))

    def test_competing_mapping_blocks_all(self):
        d = files("protocol")
        d["links.csv"] += d["links.csv"].splitlines()[2] + b"\n"
        self.assertNotIn("B02", ids(run_case(d)))

    def test_swap_unrelated_hash(self):
        d = change(files("protocol"), "events.csv", 2, tx_hash="OTHER")
        self.assertEqual(ids(run_case(d)), ["S01", "S02"])

    def test_mixer_out_never_links_in(self):
        r = run_case(files("protocol"), seed="M02", direction="up")
        self.assertEqual(ids(r), ["M02"])

    def test_depth_limit(self):
        r = run_case(files("protocol"), depth=1)
        self.assertTrue(r["scope_limited"])
        self.assertEqual(len(ids(r)), 2)

    def test_time_and_currency_gate(self):
        for field, v in (("time", "2026-05-02T01:00:00Z"), ("time", "2026-05-01T01:00:00Z"),
                         ("asset_id", "usdt-other"), ("network", "BSC")):
            with self.subTest(field=field, value=v):
                d = change(files(), "events.csv", 1, **{field: v})
                self.assertEqual(ids(run_case(d)), ["T01"])

    def test_bitcoin_no_address_guess(self):
        r = run_case(files("bitcoin"))
        self.assertEqual(ids(r), ["U01", "U03", "U04"])
        self.assertEqual(ids(run_case(files("bitcoin"), seed="U03", direction="up")), ["U03", "U01", "U02"])

    def test_double_spend_rejected(self):
        d = files("bitcoin")
        d["prevouts.csv"] += b"bt4,0,bt1,0\n"
        with self.assertRaises(ValueError):
            run_case(d)

    def test_cycle_rejected(self):
        d = files("bitcoin")
        d["prevouts.csv"] += b"bt1,0,bt3,0\n"
        with self.assertRaises(ValueError):
            run_case(d)


class Evidence(unittest.TestCase):
    def test_feedback(self):
        r = run_case()
        self.assertEqual([i["status"] for i in r["receipts"]], ["字段相符", "字段相符", "冲突", "待补"])
        self.assertEqual([i["id"] for i in r["new_seeds"]], ["W01"])
        self.assertEqual(r["origins"][0]["locator"], "第2行")
        self.assertIn("差额 +1 USDT", r["receipts"][2]["note"])

    def test_distinct_platform_or_time(self):
        for k, v in (("platform", "Z"), ("account_ref", "ACC2"),
                     ("booked_at", "2025-05-01T00:00:00Z")):
            d = change(files(), "receipts.csv", 1, **{k: v})
            self.assertFalse(run_case(d)["new_seeds"])

    def test_tampered_reply(self):
        for field, val in (("address", "a"), ("amount_raw", "2"), ("decimals", "18"),
                           ("asset_id", "unknown"), ("direction", "deposit"), ("record_id", "IN01")):
            d = change(files(), "receipts.csv", 1, **{field: val})
            r = run_case(d)
            self.assertFalse(r["new_seeds"])
            self.assertEqual(r["receipts"][1]["status"], "冲突")

    def test_duplicate_receipts(self):
        d = files()
        d["receipts.csv"] += d["receipts.csv"].splitlines()[1] + b"\n"
        r = run_case(d)
        self.assertFalse(r["new_seeds"])
        self.assertEqual(r["receipts"][0]["status"], "冲突")

    def test_label_conflict_and_grouping(self):
        r = run_case()
        self.assertEqual(len(r["groups"]), 2)
        self.assertTrue(all("多种" in x["status"] for x in r["labels"]))
        self.assertEqual({x["via"] for x in r["groups"]}, {"B1", "Hub"})

    def test_service_exclusion(self):
        d = files()
        d["labels.csv"] += b"Ethereum,B1,exchange,Service,src,2026-05-02T00:00:00Z\n"
        r = run_case(d, seed="W01")
        self.assertEqual(ids(r), ["W01"])
        self.assertNotIn("B1", [g["via"] for g in r["groups"]])

    def test_origin_reference(self):
        for k, v in (("row", "99"), ("filename", "wrong.txt"), ("filename", "../outside"),
                     ("table", "absent.csv")):
            with self.assertRaises(ValueError):
                run_case(change(files(), "origins.csv", 0, **{k: v}))

    def test_amount_no_float(self):
        self.assertEqual(fmt("100000000000000000001", "18"), "100.000000000000000001")
        self.assertEqual(fmt("1", 8), "0.00000001")
        self.assertEqual(fmt("100", 0), "100")
        for value in ("1e12", "1.5", "0", "-4", "001"):
            with self.assertRaises(ValueError):
                run_case(change(files(), "events.csv", 0, amount_raw=value))

    def test_chain_specific_case(self):
        a = "0x" + "A" * 40
        self.assertEqual(addr("BSC", a), a.lower())
        self.assertNotEqual(addr("TRON", "Ta"), addr("TRON", "TA"))

    def test_duplicates(self):
        d = files()
        d["events.csv"] += d["events.csv"].splitlines()[1] + b"\n"
        r = run_case(d)
        self.assertEqual(len(r["duplicates"]), 1)
        self.assertEqual(len(ids(r)), 2)
        with self.assertRaises(ValueError):
            run_case(change(d, "events.csv", -1, amount_raw="44"))

    def test_bad_data_rejected(self):
        for update in (dict(time="2026-05-02"), dict(decimals="30"), dict(network="unknown"),
                       dict(time="2026-05-02T10:20:30"), dict(symbol="X"), dict(kind="unknown")):
            with self.assertRaises(ValueError):
                run_case(change(files(), "events.csv", 1, **update))
        d = files()
        d["case.json"] = b'{"seed":"a","seed":"b"}'
        with self.assertRaises(ValueError):
            run_case(d)

    def test_markdown_escape(self):
        r = run_case(change(files(), "labels.csv", 0, label="<script>alert(1)</script>"))
        self.assertNotIn("<script>", report(r).decode())


class Integrity(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home = Path(self.temp.name)
        self.src, self.out = home / "case", home / "review"
        self.src.mkdir()
        for name, data in files().items():
            f = self.src / name
            f.parent.mkdir(exist_ok=True)
            f.write_bytes(data)
        self.pin = make(self.src, self.out, "investigate")

    def test_round_trip(self):
        self.assertTrue(verify(self.src, self.out, self.pin))

    def test_deterministic(self):
        self.assertEqual(self.pin, make(self.src, self.out.parent / "next", "investigate"))

    def test_modified_input(self):
        for name in ("events.csv", "receipts.csv", "originals/R01.txt"):
            f = self.src / name
            raw = f.read_bytes()
            f.write_bytes(raw + b" ")
            with self.assertRaises(ValueError):
                verify(self.src, self.out, self.pin)
            f.write_bytes(raw)

    def test_modified_outputs(self):
        for name in ("manifest.json", "report.md", "result.json"):
            p = self.out / name
            raw = p.read_bytes()
            p.write_bytes(raw + b" ")
            with self.assertRaises(ValueError):
                verify(self.src, self.out, self.pin)
            p.write_bytes(raw)

    def test_invalid_pin(self):
        with self.assertRaises(ValueError):
            verify(self.src, self.out, "0"*64)

    def test_unexpected_file(self):
        (self.src / "extra").touch()
        with self.assertRaises(ValueError):
            verify(self.src, self.out, self.pin)

    def test_refuse_overwrite(self):
        for p in (self.out, self.src / "sub"):
            with self.assertRaises(ValueError):
                make(self.src, p, "trace")

    def test_reject_symlink(self):
        target = self.src / "labels.csv"
        target.unlink()
        try:
            target.symlink_to(self.src / "events.csv")
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ValueError):
            snapshot(self.src)

    def test_cli_verification(self):
        cmd = [sys.executable, str(SCRIPTS / "tracewe.py"), "verify", str(self.src), str(self.out), "--pin"]
        for pin, code in ((self.pin, 0), ("0"*64, 2)):
            proc = subprocess.run(cmd + [pin], capture_output=True, check=False)
            self.assertEqual(proc.returncode, code)


if __name__ == "__main__":
    unittest.main()
