"""SFI response-shaped doubles: no network, real artist or institutional claims."""
import unittest
import tempfile
import uuid
from pathlib import Path
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from identity import Identity
from hub import Hub
from vault import Vault
from studio import Studio,project_features
from studio_http import Client
from test_identity_vault import wav,pdf
from unittest.mock import patch

BUDGET={"max_minor":0,"estimated_minor":0,"currency":"MXN","approval_ref":"synthetic QA, no spend"}

def uid():return str(uuid.uuid4())
def object_payload(oid,owner,sha,mode=None,source=None):
    meta={"hygiene":{"contentIdentity":{"state":"VERIFIED_HASH","algorithm":"sha256","hash":sha},"binaryRetrievable":True},
          "studioAudioEngine":{"status":"COMPLETE","idempotencyKey":"synthetic:"+sha,"engineVersion":"fixture"}}
    if mode:meta["materialProduction"]={"mode":mode,"sourceObjectId":source,"rightsTransfer":False,"canonicalPromotion":False}
    return {"ok":True,"object":{"id":oid,"owner_id":owner,"object_type":"audio","mime_type":"audio/wav","metadata":meta,"status":"ready","source_uri":"PRIVATE_FIXTURE_URL"}}
def feature_payload(oid,owner,sha,value):
    data=object_payload(oid,owner,sha)
    common={"object_id":oid,"payload":{"idempotencyKey":"synthetic:"+sha,"checksumSha256":sha}}
    data["features"]=[{**common,"id":uid(),"feature_key":"peak_dbfs","numeric_value":value,"unit":"dBFS","confidence":1},
       {**common,"id":uid(),"feature_key":"voice_transcript","text_value":"DO_NOT_STORE_PRIVATE_TRANSCRIPT"},
       {**common,"id":uid(),"feature_key":"tempo_global_bpm","numeric_value":99,"unit":"BPM","payload":{"checksumSha256":"f"*64,"idempotencyKey":"different"}}]
    return data
class Fake:
    def __init__(self,oid,sha):
        self.oid,self.sha=oid,sha;self.owner=uid();self.output=uid();self.outsha="c"*64;self.calls=[];self.fail=False;self.wrong_hash=False
    def call(self,tool,args):
        self.calls.append((tool,args))
        oid=args["objectId"]
        if tool=="studio_inspect":
            if oid==self.oid:return object_payload(oid,self.owner,("b"*64 if self.wrong_hash else self.sha))
            return object_payload(oid,self.owner,self.outsha,"VOICE_MUSICALIZE",self.oid)
        if tool=="studio_features":return feature_payload(oid,self.owner,self.sha if oid==self.oid else self.outsha,-3 if oid==self.oid else -6)
        if tool=="studio_analyze":return {"result":{"ok":True,"objectId":oid,"checksumSha256":self.sha}}
        if tool=="studio_produce":
            if self.fail:raise RuntimeError("SYNTHETIC_TOKEN_MUST_NOT_PERSIST")
            return {"result":{"sourceObjectId":self.oid,"resultObjectId":self.output,"mode":"VOICE_MUSICALIZE","authorization":{"rightsTransfer":False},"canonicalPromotion":False}}
        raise AssertionError(tool)

class StudioTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.db=Path(self.temp.name)/"test.sqlite"
        self.auth=Identity(self.db);self.auth.provision("test","producer","synthetic long password")
        self.p=self.auth.authenticate(self.auth.login("test","synthetic long password"));self.h=Hub(self.db,"test");self.v=Vault(self.h,self.p)
        self.record=self.v.record_original("synthetic",wav());self.rid=self.record["id"];self.st=Studio(self.h,self.p)
        self.fake=Fake(uid(),self.record["data"]["sha256"])
        self.doc=self.v.ingest(pdf(),"agreement")["id"]
        self.until=(datetime.now(ZoneInfo("America/Mexico_City")).date()+timedelta(days=30)).isoformat()
    def tearDown(self):self.temp.cleanup()
    def grant(self,produce=False):
        self.v.decide(self.rid,"studio_analysis","declare","synthetic permission",self.doc,self.until)
        self.v.decide(self.rid,"studio_analysis","review_analysis","synthetic review")
        if produce:
            self.v.decide(self.rid,"production","declare","synthetic permission",self.doc,self.until)
            self.v.decide(self.rid,"production","review_production","synthetic review")
    def request(self,mode):
        return self.st.create(self.rid,self.fake.oid,mode,"preserve performance","no pitch correction")["id"]
    def test_gate_readback_and_private_projection(self):
        req=self.request("OBSERVE")
        with self.assertRaises(PermissionError):self.st.run(req,self.fake)
        self.assertEqual(self.fake.calls,[])
        self.grant()
        result=self.st.run(req,self.fake)
        self.assertEqual(result["state"],"OBSERVATION_READBACK")
        self.assertEqual(len(result["events"][0]["data"]["snapshot"]["metrics"]),1)
        self.assertNotIn("DO_NOT_STORE_PRIVATE_TRANSCRIPT",str(result))
        self.assertNotIn("PRIVATE_FIXTURE_URL",str(result))
        self.assertNotIn(self.fake.owner,str(result))
        self.assertEqual([c[0] for c in self.fake.calls],["studio_inspect","studio_features"])
        self.auth.provision("other","artist","another synthetic password")
        other=self.auth.authenticate(self.auth.login("other","another synthetic password"))
        with self.assertRaises(ValueError):Studio(Hub(self.db,"other"),other).get(req)
    def test_wrong_hash_and_revocation(self):
        self.grant();req=self.request("ANALYZE");self.fake.wrong_hash=True
        with self.assertRaises(ValueError):self.st.run(req,self.fake,True,budget=BUDGET)
        self.assertEqual([c[0] for c in self.fake.calls],["studio_inspect"])
        self.assertEqual(self.st.get(req)["state"],"BLOCKED")
        self.v.decide(self.rid,"studio_analysis","withdraw","withdrawn")
        with self.assertRaises(PermissionError):self.st.run(req,self.fake,True,budget=BUDGET)
    def test_analyze_no_retry_and_production_receipt(self):
        self.grant(True);req=self.request("ANALYZE")
        with self.assertRaises(PermissionError):self.st.run(req,self.fake)
        self.assertEqual(self.st.run(req,self.fake,True,budget=BUDGET)["state"],"OBSERVATION_READBACK")
        with self.assertRaises(ValueError):self.st.run(req,self.fake,True,budget=BUDGET)
        prod=self.request("VOICE_MUSICALIZE")
        with self.assertRaises(PermissionError):self.st.run(prod,self.fake,True,budget=BUDGET)
        res=self.st.run(prod,self.fake,True,True,budget=BUDGET)
        self.assertEqual(res["state"],"TECHNICAL_READBACK")
        self.assertEqual(res["events"][-1]["data"]["comparison"][0]["delta"],-3)
        self.assertFalse(res["events"][-1]["data"]["rights_transfer"])
        self.assertFalse(res["events"][-1]["data"]["training"])
        self.assertEqual(self.st.listen(prod,"synthetic review","original",True)["state"],"HUMAN_LISTENING_DECLARED")
        self.assertTrue(self.v.status(self.rid)["original_integrity_verified"])
    def test_failure_reconciliation_and_no_secret_leak(self):
        self.grant(True);req=self.request("VOICE_MUSICALIZE");self.fake.fail=True
        with self.assertRaises(RuntimeError):self.st.run(req,self.fake,True,True,budget=BUDGET)
        self.assertEqual(self.st.get(req)["state"],"RECONCILIATION_REQUIRED")
        self.assertNotIn("SYNTHETIC_TOKEN_MUST_NOT_PERSIST",str(self.st.get(req)))
        calls=len(self.fake.calls)
        with self.assertRaises(ValueError):self.st.run(req,self.fake,True,True,budget=BUDGET)
        self.assertEqual(len(self.fake.calls),calls)
    def test_contract_transport_allowlist(self):
        with patch("studio_http.post") as send:
            client=Client("TEST_ONLY")
            with self.assertRaises(PermissionError):client.call("studio_produce",{})
            with self.assertRaises(PermissionError):client.call("studio_content",{})
            send.assert_not_called()
            send.return_value={"jsonrpc":"2.0","id":1,"result":{"isError":False,"structuredContent":{"ok":True,"operation":"inspect"}}}
            self.assertTrue(client.call("studio_inspect",{"objectId":self.fake.oid})["ok"])
            self.assertEqual(send.call_args.args[0],"https://www.systemfriction.org/api/mcp/studio")
    def test_stale_features_fail_closed(self):
        d=feature_payload(self.fake.oid,self.fake.owner,self.fake.sha,-3)
        d["features"][0]["payload"]={"checksumSha256":"e"*64,"idempotencyKey":"different"}
        with self.assertRaises(ValueError):project_features(d,self.fake.oid,self.fake.sha,self.fake.owner)
if __name__=="__main__":unittest.main()
