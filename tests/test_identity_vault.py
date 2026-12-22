import io
import tempfile
import unittest
import wave
from datetime import date,timedelta,datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from identity import Identity
from hub import Hub
from vault import Vault

def wav():
    f=io.BytesIO()
    with wave.open(f,"wb") as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b"\0\0"*100)
    f.seek(0);return f
def pdf():
    # Signature-only synthetic bytes; test does not claim a real signed document.
    return io.BytesIO(b"%PDF-1.4\nsynthetic test evidence\n%%EOF")

class IdentityVaultTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.db=Path(self.temp.name)/"test.sqlite"
        self.auth=Identity(self.db)
        self.auth.provision("a","producer","a valid synthetic password")
        self.auth.provision("b","artist","a different synthetic passphrase")
        self.a_token=self.auth.login("a","a valid synthetic password")
        self.b_token=self.auth.login("b","a different synthetic passphrase")
        self.a=self.auth.authenticate(self.a_token);self.b=self.auth.authenticate(self.b_token)
        self.ha=Hub(self.db,"a");self.hb=Hub(self.db,"b")
        self.va=Vault(self.ha,self.a);self.vb=Vault(self.hb,self.b)
    def tearDown(self):self.temp.cleanup()
    def test_identity_token_scope_login_revocation(self):
        self.assertIsNone(self.auth.authenticate("untrusted"))
        self.assertIsNone(self.auth.authenticate(self.a_token,"agent"))
        with self.assertRaises(PermissionError):self.auth.login("a","wrong")
        with self.assertRaises(ValueError):self.auth.provision("a","artist","another long password")
        self.auth.suspend("b")
        self.assertIsNone(self.auth.authenticate(self.b_token))
        self.auth.logout(self.a);self.assertIsNone(self.auth.authenticate(self.a_token))
    def test_original_hash_dedup_account_separation(self):
        rec=self.va.record_original("synthetic WAV",wav())
        ref=rec["data"]["original_file_ref"]
        obj,path=self.va.verified_path(ref)
        self.assertEqual(obj["sha256"],rec["data"]["sha256"])
        self.assertEqual(self.va.record_original("synthetic WAV",wav())["id"],rec["id"])
        self.assertEqual(self.vb.list(),[])
        with self.assertRaises(ValueError):self.vb.verified_path(ref)
        with self.assertRaises(ValueError):self.vb.status(rec["id"])
        # Same content uploaded by B does not share A's object.
        other=self.vb.record_original("synthetic WAV",wav())
        self.assertNotEqual(other["data"]["original_file_ref"],ref)
        path.chmod(0o600);path.write_bytes(b"altered")
        self.assertFalse(self.va.status(rec["id"])["original_integrity_verified"])
        with self.assertRaises(ValueError):self.va.verified_path(ref)
    def test_rights_per_purpose_review_withdraw_and_training_block(self):
        r=self.va.record_original("synthetic",wav())["id"]
        doc=self.va.ingest(pdf(),"agreement")["id"]
        until=(datetime.now(ZoneInfo("America/Mexico_City")).date()+timedelta(days=30)).isoformat()
        with self.assertRaises(ValueError):self.va.decide(r,"production","review_production","not declared")
        self.va.decide(r,"production","declare","Synthetic limited production",doc,until)
        self.assertEqual(self.va.status(r)["purpose_status"]["production"],"DECLARED_DOCUMENT_REVIEW_REQUIRED")
        s=self.va.decide(r,"production","review_production","Synthetic human review attestation")
        self.assertEqual(s["purpose_status"]["production"],"LOCAL_PRODUCTION_REVIEWED")
        self.assertFalse(s["production_execution_allowed"])
        self.va.decide(r,"training","declare","Synthetic training claim",doc,until)
        s=self.va.status(r)
        self.assertFalse(s["training_allowed"]);self.assertFalse(s["voice_synthesis_allowed"])
        self.assertEqual(s["purpose_status"]["distribution"],"PENDING")
        s=self.va.decide(r,"production","withdraw","Synthetic withdrawal")
        self.assertEqual(s["purpose_status"]["production"],"BLOCKED")
        self.assertEqual(len(self.va.history(r)),4)
        with self.assertRaises(ValueError):self.va.decide(r,"production","review_production","Cannot reuse withdrawn grant")
        with self.assertRaises(ValueError):self.vb.decide(r,"production","declare","foreign record",doc,until)
    def test_unsupported_content_and_role(self):
        with self.assertRaises(ValueError):self.va.ingest(io.BytesIO(b"not audio"),"original")
        with self.assertRaises(ValueError):self.va.ingest(io.BytesIO(b"not pdf"),"agreement")
        self.auth.provision("researcher","researcher","a synthetic researcher password")
        t=self.auth.login("researcher","a synthetic researcher password")
        p=self.auth.authenticate(t)
        with self.assertRaises(PermissionError):Vault(Hub(self.db,"researcher"),p).ingest(wav(),"original")
        with self.assertRaises(PermissionError):Vault(self.ha,p)
if __name__=="__main__":unittest.main()
