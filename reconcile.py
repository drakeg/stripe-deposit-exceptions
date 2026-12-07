import argparse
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

def cents(value):
    if not re.fullmatch(r"[+-]?[0-9]{1,12}(?:\.[0-9]{1,2})?", value):
        raise ValueError("expected signed decimal USD major units")
    return int(Decimal(value)*100)

def records(path, required):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        header = next(reader)
        if len(set(header)) != len(header) or not set(required) <= set(header):
            raise ValueError("missing or duplicate CSV columns")
        for i, row in enumerate(reader, 2):
            if len(row) != len(header):
                raise ValueError(f"CSV record {i}: wrong column count")
            yield i, dict(zip(header, row))

def safe(value):
    s = str(value)
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) or s.startswith(("\t","\r","\n")) else s

def reconcile(stripe, bank, config, close):
    start = close.replace(day=1)
    if close.day != calendar.monthrange(close.year, close.month)[1]:
        raise ValueError("close must be month end")
    coverage_start = date.fromisoformat(config["bank_start"])
    coverage_end = date.fromisoformat(config["bank_end"])
    before, after, tail = (config[k] for k in ("days_before","days_after","post_close_days"))
    if any(type(x) is not int or not 0 <= x <= 31 for x in (before,after,tail)):
        raise ValueError("windows must be integers 0–31")
    if not coverage_start <= coverage_end <= close + timedelta(days=tail):
        raise ValueError("invalid declared bank coverage")
    if config["currency"] != "USD" or config["stripe_timezone"] != "UTC":
        raise ValueError("only USD and UTC Stripe exports supported")
    sign = config["bank_credit_sign"]
    if sign not in (1,-1):
        raise ValueError("bank credit sign must be 1 or -1")
    mapping = config["bank_columns"]
    if len(set(mapping.values())) != len(mapping) or set(mapping) != {"date","amount","description","id"}:
        raise ValueError("bank mapping requires distinct date, amount, description and id")
    srows, brows = [], []
    seen = set()
    for i,r in records(stripe, ["automatic_payout_id","automatic_payout_effective_at","balance_transaction_id","currency","net"]):
        try:
            pid, tid = r["automatic_payout_id"], r["balance_transaction_id"]
            if not pid.startswith("po_") or not tid or tid in seen or r["currency"].upper() != "USD":
                raise ValueError()
            seen.add(tid)
            d = datetime.strptime(r["automatic_payout_effective_at"], config["stripe_date_format"]).date()
            srows.append((i,pid,d,cents(r["net"])))
        except (ValueError, KeyError):
            raise ValueError(f"Stripe record {i}: invalid value or duplicate transaction ID") from None
    seen.clear()
    for i,r in records(bank, mapping.values()):
        try:
            d = datetime.strptime(r[mapping["date"]],config["bank_date_format"]).date()
            amount = cents(r[mapping["amount"]])*sign
            ident = r[mapping["id"]]
            if not ident or ident in seen or not coverage_start <= d <= coverage_end:
                raise ValueError()
            seen.add(ident)
            brows.append((i,d,amount,r[mapping["description"]]))
        except (ValueError, KeyError):
            raise ValueError(f"Bank record {i}: invalid value, duplicate ID or outside coverage") from None
    with duckdb.connect(":memory:", config={"enable_external_access":"false"}) as db:
        db.execute("create table stripe(rownum integer, pid varchar, day date, cents bigint)")
        db.execute("create table bank(rownum integer, day date, cents bigint, description varchar)")
        if srows: db.executemany("insert into stripe values (?,?,?,?)",srows)
        if brows: db.executemany("insert into bank values (?,?,?,?)",brows)
        payouts = db.execute("select pid,min(day),max(day),sum(cents),list(rownum order by rownum) from stripe group by pid order by pid").fetchall()
        if any(a!=b or total<=0 for _,a,b,total,_ in payouts):
            raise ValueError("inconsistent payout dates or nonpositive payout total")
        summary=config.get("summary_totals")
        if summary is not None and {p:cents(v) for p,v in summary.items()} != {p:t for p,_,_,t,_ in payouts}:
            raise ValueError("supplied payout summary totals differ")
        db.execute("create table payouts as select pid,min(day) as day,sum(cents) as cents from stripe group by pid")
        edges=db.execute("""select p.pid,b.rownum,b.day,b.description from payouts p join bank b
             on p.cents=b.cents and b.cents>0 and date_diff('day',p.day,b.day) between ? and ?
             order by p.pid,b.rownum""",[-before,after]).fetchall()
    counts=Counter(e[1] for e in edges)
    results=[]
    for pid,d,_,amount,rows in payouts:
        if not start<=d<=close: continue
        candidates=[e for e in edges if e[0]==pid]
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
        evidence="; ".join(f"Bank record {n}: {day} | {desc} | {counts[n]} payout candidate(s)" for _,n,day,desc in candidates)
        results.append(dict(payout=pid,date=str(d),amount=f"{Decimal(amount)/100:.2f}",status=status,reason=reason,stripe_rows=", ".join(map(str,rows)),bank_evidence=evidence or "None"))
    return sorted(results,key=lambda r:(r["status"]=="Matched",r["date"],r["payout"]))

def main():
    p=argparse.ArgumentParser()
    for arg in ("stripe","bank","config","out"): p.add_argument("--"+arg,required=True,type=Path)
    p.add_argument("--close",required=True,type=date.fromisoformat)
    a=p.parse_args()
    try:
        config=json.loads(a.config.read_text())
        results=reconcile(a.stripe,a.bank,config,a.close)
        targets=[a.out/"report.html",a.out/"exceptions.csv"]
        for target in targets:
            if target.exists() or target.is_symlink():
                raise ValueError("output exists; choose a fresh directory")
        a.out.mkdir(parents=True,exist_ok=True)
        env=Environment(loader=FileSystemLoader(Path(__file__).parent),autoescape=select_autoescape(default=True))
        with targets[0].open("x",encoding="utf-8") as f:
            f.write(env.get_template("report.html.j2").render(results=results,close=a.close,config=config,counts=Counter(r["status"] for r in results)))
        with targets[1].open("x",encoding="utf-8",newline="") as f:
            fields=["payout","date","amount","status","reason","stripe_rows","bank_evidence"]
            writer=csv.DictWriter(f,fieldnames=fields)
            writer.writeheader()
            writer.writerows({k:safe(v) for k,v in r.items()} for r in results if r["status"]!="Matched")
        print("Report and exceptions CSV created.")
    except (ValueError,KeyError,OSError,csv.Error,StopIteration,duckdb.Error):
        p.exit(2,"Invalid input, configuration or output; check documented schema and coverage. No source values logged.\n")

if __name__=="__main__": main()

