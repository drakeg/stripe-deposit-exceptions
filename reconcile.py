import argparse
import base64
import struct
import calendar
import csv
import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from collections import Counter
import duckdb
from jinja2 import Environment, FileSystemLoader, select_autoescape

class InputError(ValueError):
    """Only messages authored by this application may be shown to operators."""

def branding(config, directory):
    name = config.get("firm_name", "")
    accent = config.get("accent_color", "#245467")
    if not isinstance(name, str) or not name.strip() or len(name) > 160:
        raise InputError("firm_name must contain 1–160 characters")
    if not isinstance(accent, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
        raise InputError("accent_color must be a six-digit hex color")
    logo = config.get("logo")
    uri = None
    if logo:
        if not isinstance(logo, str):
            raise InputError("logo must be a local PNG path")
        path = directory / logo
        with path.open("rb") as stream:
            data = stream.read(512001)
        if len(data) > 512000 or len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
            raise InputError("logo must be PNG, at most 500 KiB")
        w,h = struct.unpack(">II", data[16:24])
        if not 0 < w <= 2048 or not 0 < h <= 2048:
            raise InputError("logo dimensions must be 1–2048 pixels")
        uri = "data:image/png;base64," + base64.b64encode(data).decode("ascii")
    return {"name": name, "accent": accent, "logo": uri}

def cents(value):
    if not isinstance(value,str) or not re.fullmatch(r"[+-]?[0-9]{1,12}(?:\.[0-9]{1,2})?", value):
        raise InputError("expected signed decimal USD major units")
    return int(Decimal(value)*100)

def records(path, required, label):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        header = next(reader, [])
        if len(set(header)) != len(header) or not set(required) <= set(header):
            raise InputError(f"{label}: missing or duplicate CSV columns; check configured mapping")
        for i, row in enumerate(reader, 2):
            if len(row) != len(header):
                raise InputError(f"{label} record {i}: wrong column count")
            yield i, dict(zip(header, row))

def safe(value):
    s = str(value)
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) or s.startswith(("\t","\r","\n")) else s

def reconcile(stripe, bank, config, close):
    start = close.replace(day=1)
    if close.day != calendar.monthrange(close.year, close.month)[1]:
        raise InputError("close must be month end")
    coverage_start = date.fromisoformat(config["bank_start"])
    coverage_end = date.fromisoformat(config["bank_end"])
    before, after, tail = (config[k] for k in ("days_before","days_after","post_close_days"))
    if any(type(x) is not int or not 0 <= x <= 31 for x in (before,after,tail)):
        raise InputError("windows must be integers 0–31")
    if not coverage_start <= coverage_end <= close + timedelta(days=tail):
        raise InputError("invalid declared bank coverage")
    if config["currency"] != "USD" or config["stripe_timezone"] != "UTC":
        raise InputError("only USD and UTC Stripe exports supported")
    sign = config["bank_credit_sign"]
    if type(sign) is not int or sign not in (1,-1):
        raise InputError("bank credit sign must be 1 or -1")
    mapping = config["bank_columns"]
    if not isinstance(mapping, dict) or set(mapping) not in ({"date","amount","description","id"},{"date","amount","description"}) or not all(isinstance(v,str) and v for v in mapping.values()) or len(set(mapping.values())) != len(mapping):
        raise InputError("bank mapping requires distinct date, amount and description; id is optional")
    srows, brows = [], []
    seen = set()
    for i,r in records(stripe, ["automatic_payout_id","automatic_payout_effective_at","balance_transaction_id","currency","net"], "Stripe"):
        try:
            pid, tid = r["automatic_payout_id"].strip(), r["balance_transaction_id"].strip()
            if not pid.startswith("po_") or not tid:
                raise InputError("missing payout or transaction identifier")
            if tid in seen:
                raise InputError("duplicate transaction identifier")
            if r["currency"].upper() != "USD":
                raise InputError("non-USD transaction")
            seen.add(tid)
            d = datetime.strptime(r["automatic_payout_effective_at"], config["stripe_date_format"]).date()
            srows.append((i,pid,d,cents(r["net"])))
        except InputError as exc:
            raise InputError(f"Stripe record {i}: {exc}") from None
        except (ValueError, KeyError):
            raise InputError(f"Stripe record {i}: invalid date or required field") from None
    seen.clear()
    for i,r in records(bank, mapping.values(), "Bank"):
        try:
            d = datetime.strptime(r[mapping["date"]],config["bank_date_format"]).date()
            amount = cents(r[mapping["amount"]])*sign
            ident = r[mapping["id"]].strip() if "id" in mapping else None
            if "id" in mapping:
                if not ident:
                    raise InputError("missing bank transaction identifier")
                if ident in seen:
                    raise InputError("duplicate bank transaction identifier")
                seen.add(ident)
            if not coverage_start <= d <= coverage_end:
                raise InputError("date outside declared coverage")
            brows.append((i,d,amount,r[mapping["description"]]))
        except InputError as exc:
            raise InputError(f"Bank record {i}: {exc}") from None
        except (ValueError, KeyError):
            raise InputError(f"Bank record {i}: invalid date or required field") from None
    with duckdb.connect(":memory:", config={"enable_external_access":"false"}) as db:
        db.execute("create table stripe(rownum integer, pid varchar, day date, cents bigint)")
        db.execute("create table bank(rownum integer, day date, cents bigint, description varchar)")
        if srows: db.executemany("insert into stripe values (?,?,?,?)",srows)
        if brows: db.executemany("insert into bank values (?,?,?,?)",brows)
        payouts = db.execute("select pid,min(day),max(day),sum(cents),list(rownum order by rownum) from stripe group by pid order by pid").fetchall()
        if any(a!=b or total<=0 for _,a,b,total,_ in payouts):
            raise InputError("inconsistent payout dates or nonpositive payout total")
        summary=config.get("summary_totals")
        if summary is not None and not isinstance(summary, dict):
            raise InputError("summary_totals must be an object keyed by payout ID")
        if summary is not None and {p:cents(v) for p,v in summary.items()} != {p:t for p,_,_,t,_ in payouts}:
            raise InputError("supplied payout summary totals differ")
        db.execute("create table payouts as select pid,min(day) as day,sum(cents) as cents from stripe group by pid")
        edges=db.execute("""select p.pid,b.rownum,b.day,b.description from payouts p join bank b
             on p.cents=b.cents and b.cents>0 and date_diff('day',p.day,b.day) between ? and ?
             order by p.pid,b.rownum""",[-before,after]).fetchall()
    counts=Counter(e[1] for e in edges)
    competing = {}
    by_payout = {}
    for edge in edges:
        competing.setdefault(edge[1], []).append(edge[0])
        by_payout.setdefault(edge[0], []).append(edge)
    results=[]
    for pid,d,_,amount,rows in payouts:
        if not start<=d<=close: continue
        candidates=by_payout.get(pid, [])
        complete=coverage_start<=d-timedelta(days=before) and coverage_end>=d+timedelta(days=after)
        if len(candidates)>1 or any(counts[e[1]]>1 for e in candidates):
            status,reason="Ambiguous","Competing payout or deposit candidates"
        elif not complete:
            status,reason="Pending","Declared bank coverage does not span matching window"
        elif candidates:
            status="Late match" if candidates[0][2]>close else "Matched"
            reason="Unique exact amount candidate on both sides"
        else:
            status,reason="Review","No exact candidate in fully covered window"
        evidence="; ".join(f"Bank record {n}: {day} | {desc} | {counts[n]} payout candidate(s): {', '.join(competing[n])}" for _,n,day,desc in candidates)
        results.append(dict(payout=pid,date=str(d),amount=f"{Decimal(amount)/100:.2f}",status=status,reason=reason,window=f"{d-timedelta(days=before)} to {d+timedelta(days=after)}",stripe_rows=", ".join(map(str,rows)),bank_evidence=evidence or "None"))
    return sorted(results,key=lambda r:({"Ambiguous":0,"Review":1,"Pending":2,"Late match":3,"Matched":4}[r["status"]],r["date"],r["payout"]))

def main():
    p=argparse.ArgumentParser()
    for arg in ("stripe","bank","config","out"): p.add_argument("--"+arg,required=True,type=Path)
    p.add_argument("--close",required=True,type=date.fromisoformat)
    a=p.parse_args()
    try:
        config=json.loads(a.config.read_text())
        brand=branding(config,a.config.parent)
        results=reconcile(a.stripe,a.bank,config,a.close)
        targets=[a.out/"report.html",a.out/"exceptions.csv"]
        for target in targets:
            if target.exists() or target.is_symlink():
                raise InputError("output exists; choose a fresh directory")
        a.out.mkdir(parents=True,exist_ok=True)
        env=Environment(loader=FileSystemLoader(Path(__file__).parent),autoescape=select_autoescape(default=True))
        with targets[0].open("x",encoding="utf-8") as f:
            f.write(env.get_template("report.html.j2").render(results=results,close=a.close,config=config,brand=brand,counts=Counter(r["status"] for r in results)))
        with targets[1].open("x",encoding="utf-8",newline="") as f:
            fields=["payout","date","amount","status","reason","window","stripe_rows","bank_evidence"]
            writer=csv.DictWriter(f,fieldnames=fields)
            writer.writeheader()
            writer.writerows({k:safe(v) for k,v in r.items()} for r in results if r["status"]!="Matched")
        print("Report and exceptions CSV created.")
    except InputError as exc:
        p.exit(2,f"{exc}. No source values logged.\n")
    except (ValueError,TypeError,KeyError,OSError,csv.Error,StopIteration,duckdb.Error):
        p.exit(2,"Invalid input, configuration or output; check documented schema and coverage. No source values logged.\n")

if __name__=="__main__": main()

