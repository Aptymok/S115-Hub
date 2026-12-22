import os
import tempfile
import unittest
import asyncio
import json
from pathlib import Path
from hub import Hub
from console import page

class HubTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=Path(self.temp.name)/"hub.sqlite3"
        self.a=Hub(self.db,"artist-a"); self.b=Hub(self.db,"artist-b")
    def tearDown(self): self.temp.cleanup()
    def prospect(self, **kw):
        return self.a.add("prospect",dict(name="Demo",sector="music",source="https://example.org",reason="test",**kw))
    def signal(self, **kw):
        p=dict(platform="youtube",topic="acoustic",source="https://example.org/research",period_start="2026-12-01T00:00:00Z",period_end="2026-12-02T00:00:00Z",count=10,denominator=40,collection_basis="public_authorized",sample_method="manual test")
        p.update(kw); return self.a.add("signal",p)
    def test_persistence_and_dedup(self):
        x=self.prospect()
        self.assertEqual(x["id"],self.prospect()["id"])
        self.assertEqual(Hub(self.db,"artist-a").list()[0]["id"],x["id"])
        self.assertEqual(self.a.list(query="Demo")[0]["id"],x["id"])
    def test_private_isolation(self):
        x=self.prospect()
        self.assertEqual(self.b.list(),[])
        with self.assertRaises(ValueError): self.b.get(x["id"])
        with self.assertRaises(ValueError): self.b.add("proposal",dict(prospect_id=x["id"],offer="demo",price=100,currency="MXN",next_step="draft"))
    def test_aggregate_review(self):
        x=self.signal()
        self.assertEqual(self.b.institutional_candidates(),[])
        with self.assertRaises(ValueError): self.a.review_signal(x["id"])
        result=self.a.review_signal(x["id"],True)
        self.assertEqual(result["share_percent"],25)
        self.assertEqual(len(self.b.institutional_candidates()),1)
        self.assertNotIn("source",self.b.institutional_candidates()[0])
        self.assertNotIn("account",self.b.institutional_candidates()[0])
    def test_aggregate_blocked(self):
        for params in [dict(count=1),dict(collection_basis="unknown"),dict(denominator=0),dict(count=39)]:
            x=self.signal(**params)
            with self.assertRaises(ValueError): self.a.review_signal(x["id"],True)
    def test_no_training_even_with_claim(self):
        r=self.a.add("recording",dict(title="synthetic",sha256="0"*64,master_claim="s115_claimed",agreement_ref="reference",training_consent_ref="claimed"))
        self.assertEqual(self.a.training_check(r["id"])["status"],"BLOCKED")
        self.assertFalse(self.a.training_check(r["id"])["export_enabled"])
    def test_existing_intake(self):
        path=Path(self.temp.name)/"intake.json"
        path.write_text(json.dumps({"schema":"s115-recording-intake-draft-1","recording":{"sha256":"1"*64},"declared":{"title":"Example","master":"studio","agreement":"draft","training":True,"aiAgreement":"reference","voiceclone":True},"authority":{"trainingAuthorized":True}}))
        r=self.a.import_intake(path)
        self.assertEqual(r["data"]["master_claim"],"unresolved")
        self.assertTrue(r["data"]["intake_sha256"])
        self.assertFalse(self.a.training_check(r["id"])["export_enabled"])
        self.assertEqual(self.b.list(),[])
    def test_validation_and_escaping(self):
        with self.assertRaises(ValueError): self.signal(count=41)
        with self.assertRaises(ValueError): self.a.add("calendar",dict(platform="tiktok",scheduled_for="2026-12-22",material="m",objective="test"))
        self.a.add("prospect",dict(name="<script>",sector="music",source="https://example.org",reason="test"))
        self.assertIn("&lt;script&gt;",page(self.a,"prospect","","nonce"))
        self.assertNotIn("<script>",page(self.a,"prospect","","nonce"))

if __name__=="__main__": unittest.main()
