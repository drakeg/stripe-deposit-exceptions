import unittest, json, tempfile
from pathlib import Path
from datetime import date
from reconcile import reconcile, cents, safe, branding, InputError

class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.s=Path("demo/stripe.csv")
        self.b=Path("demo/bank.csv")
        self.c=json.loads(Path("demo/config.json").read_text())
    def run_demo(self):
        return reconcile(self.s,self.b,self.c,date(2026,11,30))
    def test_demo(self):
        before=(self.s.read_bytes(),self.b.read_bytes())
        result=self.run_demo()
        self.assertEqual({r["payout"]:r["status"] for r in result},{"po_normal":"Matched","po_ambiguous":"Ambiguous","po_late":"Late match"})
        self.assertEqual(result,self.run_demo())
        self.assertEqual(before,(self.s.read_bytes(),self.b.read_bytes()))
    def test_incomplete(self):
        self.c["days_after"]=6
        self.assertEqual(next(r for r in self.run_demo() if r["payout"]=="po_late")["status"],"Pending")
    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"s.csv"
            p.write_text(self.s.read_text()+self.s.read_text().splitlines()[1]+"\n")
            self.s=p
            with self.assertRaises(ValueError): self.run_demo()
    def test_reuse(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"s.csv"
            p.write_text(self.s.read_text()+"po_other,2026-11-10 00:00:00,txn_5,usd,100.00\n")
            self.s=p
            del self.c["summary_totals"]
            result=self.run_demo()
            self.assertEqual([r["status"] for r in result if r["payout"] in ("po_normal","po_other")],["Ambiguous","Ambiguous"])
    def test_malformed(self):
        for value in ("NaN","1.001","1,000","1e3"):
            with self.assertRaises(ValueError): cents(value)
        self.assertEqual(safe("  =1+1"),"'  =1+1")
    def test_expired(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"b.csv"
            p.write_text(self.b.read_text().replace("2026-12-01,300.00,Stripe settlement,b4\n",""))
            self.b=p
            self.assertEqual(next(r for r in self.run_demo() if r["payout"]=="po_late")["status"],"Review")


    def test_branding(self):
        brand=branding(self.c,Path("demo"))
        self.assertTrue(brand["logo"].startswith("data:image/png;base64,"))
        self.c["accent_color"]="red; background:url(https://example.com)"
        with self.assertRaises(InputError): branding(self.c,Path("demo"))

    def test_duplicate_bank(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bank.csv"
            p.write_text(self.b.read_text()+self.b.read_text().splitlines()[1]+"\n")
            self.b=p
            with self.assertRaisesRegex(InputError,"duplicate bank transaction identifier"): self.run_demo()

    def test_competitor_evidence(self):
        result=self.run_demo()
        self.assertIn("po_ambiguous", next(r for r in result if r["payout"]=="po_ambiguous")["bank_evidence"])
        self.assertEqual(result[0]["status"],"Ambiguous")
        self.assertIn("2026-11-20",result[0]["window"])

    def test_bank_without_ids(self):
        import csv
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bank.csv"
            with self.b.open() as source, p.open("w",newline="") as dest:
                reader=csv.DictReader(source)
                writer=csv.DictWriter(dest,fieldnames=["Date","Amount","Description"])
                writer.writeheader()
                for row in reader:
                    del row["ID"]
                    writer.writerow(row)
            self.b=p
            del self.c["bank_columns"]["id"]
            self.assertEqual(next(r for r in self.run_demo() if r["payout"]=="po_normal")["status"],"Matched")
            with p.open("a") as f:
                f.write("2026-11-11,100.00,Stripe settlement\n")
            result=next(r for r in self.run_demo() if r["payout"]=="po_normal")
            self.assertEqual(result["status"],"Ambiguous")
            self.assertIn("Bank record 2",result["bank_evidence"])
            self.assertIn("Bank record 6",result["bank_evidence"])

    def test_invalid_summary(self):
        self.c["summary_totals"]=[]
        with self.assertRaisesRegex(InputError,"summary_totals"): self.run_demo()

    def test_neighboring_payout_competes(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"stripe.csv"
            p.write_text(self.s.read_text()+"po_next,2026-12-01 00:00:00,txn_9,usd,300.00\n")
            self.s=p
            del self.c["summary_totals"]
            result=self.run_demo()
            self.assertEqual(len(result),3)
            late=next(r for r in result if r["payout"]=="po_late")
            self.assertEqual(late["status"],"Ambiguous")
            self.assertIn("po_next",late["bank_evidence"])
