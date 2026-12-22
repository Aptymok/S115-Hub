import hashlib
import json
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from hub import Hub
from identity import Identity
from observatory import Observatory, SUPPORT_FIELDS

T=datetime(2030,1,1,tzinfo=timezone.utc)
def at(days):return (T+timedelta(days=days)).isoformat()

def plan(**changes):
    return dict(platform="youtube",topic="acoustic",source="https://example.invalid/aggregate",basis="public_authorized",
                rights_ref="PRIVATE_LICENSE_REFERENCE",unit="video",method="Declared deduplicated frame",definition_version="v1",
                baseline_start=at(-10),baseline_end=at(0),target_start=at(1),target_end=at(11),
                min_sample=30,min_coverage_pct=80,direction="increase",threshold_pp=10,
                hypothesis="Acoustic proportion increases by >=10 pp",falsifier="Increase below 10 pp",
                limitations="Synthetic frame; no inference to world",**{}) | changes


def support(x):return json.dumps({k:x[k] for k in SUPPORT_FIELDS},sort_keys=True,separators=(",",":")).encode()

def sample(window,**changes):
    a,b=(-10,0) if window=="baseline" else (1,11)
    x=dict(window=window,source="https://example.invalid/aggregate",observed_at=at(b),
                period_start=at(a),period_end=at(b),count=20 if window=="baseline" else 32,denominator=100,frame_size=110,
                definition_version="v1",platform_change=False,evidence_sha256=hashlib.sha256(window.encode()).hexdigest(),
                evidence_ref="PRIVATE_EVIDENCE_REFERENCE",source_checked=True) | changes
    if "evidence_sha256" not in changes:x["evidence_sha256"]=hashlib.sha256(support(x)).hexdigest()
    return x


class ObservatoryQA(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/"qa.sqlite"
        self.auth=Identity(self.db);self.auth.provision("a","researcher","synthetic researcher credential")
        self.p=self.auth.authenticate(self.auth.login("a","synthetic researcher credential"))
        self.h=Hub(self.db,"a");self.o=Observatory(self.h,self.p)
    def create(self,**changes):
        with patch("observatory.utc_now",return_value=T):
            return self.o.create(plan(**changes))["id"]
    def ingest(self,ident,x,days=12):
        with patch("observatory.utc_now",return_value=T+timedelta(days=days)):
            return self.o.ingest(ident,x,support(x))

    def test_preregister_baseline_target_comparison_candidate(self):
        p=self.create()
        self.assertEqual(self.o.get(p)["comparison"]["status"],"ABSTAIN")
        self.ingest(p,sample("baseline"))
        result=self.ingest(p,sample("target"))
        self.assertEqual(result["comparison"]["status"],"THRESHOLD_MET")
        self.assertEqual(result["comparison"]["naive_forecast_percent"],20)
        self.assertEqual(result["comparison"]["difference_pp"],12)
        self.assertEqual(self.ingest(p,sample("target"))["samples"],result["samples"])
        with self.assertRaises(ValueError):self.ingest(p,sample("target",count=20))
        with self.assertRaises(PermissionError):self.o.review(p,False)
        packet=self.o.review(p,True);s=json.dumps(packet)
        self.assertEqual(packet["transfer"],"NOT_SENT")
        self.assertNotIn("PRIVATE_",s)
        self.assertNotIn("example.invalid",s)
        self.assertEqual(packet,self.o.review(p,True))

    def test_falsifier_and_boundary(self):
        p=self.create();self.ingest(p,sample("baseline"))
        r=self.ingest(p,sample("target",count=29))
        self.assertEqual(r["comparison"]["status"],"THRESHOLD_NOT_MET")
        p=self.create(direction="decrease")
        self.ingest(p,sample("baseline"));r=self.ingest(p,sample("target",count=10))
        self.assertEqual(r["comparison"]["status"],"THRESHOLD_MET")

    def test_abstain_unknown_coverage_and_definition_changed(self):
        for changes,reason in [({"denominator":0,"count":0},"UNKNOWN_DENOMINATOR"),({"frame_size":200},"LOW_OR_UNKNOWN_COVERAGE"),
                               ({"definition_version":"v2"},"DEFINITION_CHANGED"),({"platform_change":True},"PLATFORM_CHANGE"),
                               ({"source_checked":False},"SOURCE_NOT_REVIEWED"),({"count":4,"denominator":20,"frame_size":20},"SMALL_SAMPLE")]:
            with self.subTest(reason=reason):
                p=self.create();self.ingest(p,sample("baseline"))
                r=self.ingest(p,sample("target",**changes))
                self.assertEqual(r["comparison"]["status"],"ABSTAIN")
                self.assertIn("target:"+reason,r["comparison"]["reasons"])
                self.assertIsNone(r["comparison"]["target_percent"])
                with self.assertRaises(PermissionError):self.o.review(p,True)

    def test_invalid_windows_future_and_forgery(self):
        for changes in ({"target_start":at(0)},{"target_end":at(12)},{"basis":"unknown"},{"source":"https://example.invalid/?token=x"}):
            with self.assertRaises(ValueError):self.create(**changes)
        p=self.create()
        for bad in (sample("target",count=101),sample("target",source="https://other.invalid"),sample("target",observed_at=at(10)),
                    sample("target",evidence_sha256="invalid"),sample("target",count=True),sample("target",person="secret")):
            with self.assertRaises(ValueError):self.ingest(p,bad)
        with self.assertRaises(ValueError):self.ingest(p,sample("target"),days=5)

    def test_support_hash_and_exact_counts(self):
        p=self.create();x=sample("baseline")
        with patch("observatory.utc_now",return_value=T+timedelta(days=12)):
            with self.assertRaises(ValueError):self.o.ingest(p,x,b"{}")
            forged=support(sample("baseline",count=99))
            with self.assertRaises(ValueError):self.o.ingest(p,{**x,"evidence_sha256":hashlib.sha256(forged).hexdigest()},forged)
        self.ingest(p,x)
        with self.h.connect() as c:c.execute("UPDATE observatory_support SET body=? WHERE protocol_id=?",(b"{}",p))
        with self.assertRaises(ValueError):self.o.get(p)

    def test_privacy_roles_and_integrity(self):
        p=self.create(basis="account_authorized")
        self.ingest(p,sample("baseline"));self.ingest(p,sample("target"))
        with self.assertRaises(PermissionError):self.o.review(p,True)
        p=self.create();self.ingest(p,sample("baseline",count=1));self.ingest(p,sample("target"))
        with self.assertRaises(PermissionError):self.o.review(p,True)
        self.auth.provision("b","researcher","different QA credential")
        other=self.auth.authenticate(self.auth.login("b","different QA credential"))
        with self.assertRaises(ValueError):Observatory(Hub(self.db,"b"),other).get(p)
        agent=self.auth.authenticate(self.auth.login("a","synthetic researcher credential","agent"),"agent")
        self.assertEqual(len(Observatory(self.h,agent).list()),2)
        with self.assertRaises(PermissionError):Observatory(self.h,agent).create(plan())
        with self.h.connect() as c:c.execute("UPDATE observatory_protocols SET payload='{}' WHERE id=?",(p,))
        with self.assertRaises(ValueError):self.o.get(p)
        self.auth.logout(self.p)
        with self.assertRaises(PermissionError):self.o.list()
