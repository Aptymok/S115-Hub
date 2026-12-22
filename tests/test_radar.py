import tempfile
import unittest
from datetime import date
from pathlib import Path
from hub import Hub
from radar import import_batch, import_sfi_report, shortlist, qualification, load_json

class RadarTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); db=Path(self.tmp.name)/"hub.sqlite3"
        self.a=Hub(db,"a"); self.b=Hub(db,"b")
    def tearDown(self): self.tmp.cleanup()
    def test_real_manifest_and_idempotence(self):
        pack=load_json(Path(__file__).resolve().parents[1]/"research/O01-2026-12-21.json")
        x=import_batch(self.a,pack,today=date(2026,12,21))
        self.assertEqual(x["state"],"REGISTERED_LOCAL_DRAFTS")
        self.assertEqual(len(x["prospect_ids"]),12)
        self.assertEqual(len(x["proposal_ids"]),3)
        self.assertEqual(x,import_batch(self.a,pack,today=date(2026,12,21)))
        self.assertEqual(len(shortlist(self.b)),0)
        self.assertEqual(sum(r["qualification"]=="SOLICITUD_PUBLICADA" for r in shortlist(self.a,date(2026,12,21))),4)
        self.assertEqual(sum(r["qualification"]=="RESTRINGIDA" for r in shortlist(self.a,date(2026,12,21))),2)
        self.assertEqual(sum(r["qualification"]=="CANAL_POTENCIAL" for r in shortlist(self.a,date(2026,12,21))),6)
        self.assertTrue(any(r["data"].get("price_basis")=="hourly" for r in self.a.list("proposal")))
    def test_date_block(self):
        self.assertEqual(qualification({"signal_type":"paid_request","observed_date":"2026-12-21"},date(2026,12,25)),"REVALIDAR")
        self.assertEqual(qualification({"signal_type":"paid_request","observed_date":"2026-12-21","deadline_date":"2026-12-22"},date(2026,12,23)),"VENCIDA")
        self.assertEqual(qualification({"signal_type":"paid_request","observed_date":"2026-12-22"},date(2026,12,21)),"REVALIDAR")
    def test_sfi_import_uses_allowlisted_source_and_never_claims_execution(self):
        report={"researchProvider":"public_rss_no_key","epistemicStatus":"projected_not_validated","runId":"synthetic-test","generatedAt":"2026-12-21T16:00:00Z","sources":[{"url":"https://example.org/story"}],
          "candidates":[{"company":"Demo","sector":"audio","reason":"one reference","sourceUrls":["https://example.org/story","https://example.org/not-in-report"]},{"company":"Unbacked","sourceUrls":["https://example.org/unknown"]}]}
        r=import_sfi_report(self.a,{"ok":True,"report":report})
        self.assertEqual(r["sfi_persistence"],"NOT_VERIFIED_BY_IMPORT")
        self.assertEqual(len(r["prospect_ids"]),1)
        self.assertEqual(r["omitted"],[1])
        self.assertEqual(shortlist(self.a)[0]["qualification"],"CANDIDATO_SIN_VALIDAR")
        self.assertFalse(shortlist(self.a)[0]["contact_authorized"])
        with self.assertRaises(ValueError): import_sfi_report(self.b,{"ok":False,"report":report})
    def test_restriction_no_proposal(self):
        pack={"schema":"s115-radar-intake-v1","prospects":[{"key":"x","data":{"name":"X","sector":"music","source":"https://example.org/terms","reason":"No AI","signal_type":"restricted","observed_date":"2026-12-21","ai_policy":"human_only","next_step":"Do not submit"}}],"proposals":[{"prospect_key":"x","offer":"draft","price":50,"currency":"USD","next_step":"pending"}]}
        r=import_batch(self.a,pack)
        self.assertEqual(r["state"],"PARTIAL")
        self.assertEqual(self.a.list("proposal"),[])
    def test_latest_source_snapshot_retains_all_history(self):
        d={"name":"Company","sector":"music","source":"https://example.org/p","reason":"old","signal_type":"paid_request","observed_date":"2026-12-18","next_step":"check"}
        self.a.add("prospect",d); self.a.add("prospect",{**d,"observed_date":"2026-12-21","reason":"new"})
        self.assertEqual(len(self.a.list("prospect")),2)
        self.assertEqual(len(shortlist(self.a)),1)
        self.assertEqual(shortlist(self.a)[0]["data"]["reason"],"new")

if __name__=="__main__": unittest.main()
