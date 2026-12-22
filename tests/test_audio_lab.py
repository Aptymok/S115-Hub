import io
import math
import tempfile
import unittest
import wave
from datetime import date,timedelta
from pathlib import Path
from array import array
from unittest.mock import patch
from identity import Identity
from hub import Hub
from vault import Vault
from audio_lab import AudioLab, wav_qc
from test_identity_vault import pdf


def tone(freq=440, amplitude=4000, frames=800, rate=8000):
    stream=io.BytesIO()
    with wave.open(stream,"wb") as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate)
        samples=array("h",(round(amplitude*math.sin(2*math.pi*freq*i/rate)) for i in range(frames)))
        import sys
        if sys.byteorder!="little":samples.byteswap()
        w.writeframes(samples.tobytes())
    stream.seek(0)
    return stream


class AudioLabQA(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/"test.sqlite"
        self.auth=Identity(self.db);self.auth.provision("a","producer","synthetic QA password")
        self.p=self.auth.authenticate(self.auth.login("a","synthetic QA password"))
        self.h=Hub(self.db,"a");self.v=Vault(self.h,self.p)
        self.record=self.v.record_original("synthetic source",tone(180))
        self.rid=self.record["id"];self.lab=AudioLab(self.h,self.p)
        self.doc=self.v.ingest(pdf(),"agreement")["id"]
        self.until=(date.today()+timedelta(days=30)).isoformat()
    def grant(self):
        self.v.decide(self.rid,"production","declare","synthetic",self.doc,self.until)
        self.v.decide(self.rid,"production","review_production","synthetic QA")
    def project(self,budget=300):
        return self.lab.create(self.rid,"preserve", "no clone",budget,"MXN","synthetic offline","fixture v1","QA budget")["id"]
    def register(self,project,slot,freq,parent="original",cost=50,**kwargs):
        f=self.v.ingest(tone(freq,**kwargs),"original")
        return self.lab.register(project,slot,f["id"],parent,"synthetic parameters",cost,"QA receipt")
    def complete(self,project):
        self.register(project,"arrangement_a",300)
        self.register(project,"arrangement_b",500)
        self.register(project,"mix",600,"arrangement_a")
    def test_full_synthetic_pilot_two_actual_wavs_mix_stem_blind_and_receipts(self):
        self.grant();project=self.project()
        self.complete(project)
        self.register(project,"stem_voice",700,"arrangement_a",0)
        info=self.lab.get(project)
        self.assertEqual(info["state"],"READY_FOR_BLIND_REVIEW")
        self.assertEqual(info["cost_declared"],150)
        self.assertEqual(len(set(a["sha256"] for a in info["artifacts"])),4)
        self.assertTrue(all(a["integrity_verified"] for a in info["artifacts"]))
        self.assertTrue(self.v.status(self.rid)["original_integrity_verified"])
        lid=self.lab.start_listening(project)
        self.assertEqual(self.lab.start_listening(project),lid)
        self.assertIsNone(self.lab.listening(lid)["result"])
        self.assertNotIn("mapping",self.lab.listening(lid))
        a,path=self.lab.listening_file(lid,"A")
        b,_=self.lab.listening_file(lid,"B")
        self.assertNotEqual(a["sha256"],b["sha256"])
        self.assertFalse(wav_qc(path)["silent"])
        self.lab.submit_listening(lid,"A","Synthetic declared preference",True)
        result=self.lab.get(project)
        self.assertEqual(result["state"],"LOCAL_PILOT_REVIEW_DECLARED")
        self.assertFalse(result["external_execution"])
        self.assertFalse(result["production_closure"])
        self.assertEqual(set(result["listening_result"]["revealed"].values()),{"arrangement_a","arrangement_b"})
        with self.assertRaises(ValueError):self.lab.submit_listening(lid,"B","change",True)
        with self.assertRaises(ValueError):self.register(project,"stem_extra",900,"mix",0)

    def test_budget_rights_revocation_and_duplication(self):
        with self.assertRaises(PermissionError):self.project()
        self.grant();project=self.project(50)
        self.register(project,"arrangement_a",300,cost=50)
        with self.assertRaises(PermissionError):self.register(project,"arrangement_b",500,cost=1)
        with self.assertRaises(ValueError):self.register(project,"arrangement_b",300,cost=0)
        self.assertEqual(self.lab.get(project)["cost_declared"],50)
        self.v.decide(self.rid,"production","withdraw","withdrawn")
        with self.assertRaises(PermissionError):self.register(project,"arrangement_b",500,cost=0)
        self.assertFalse(self.lab.get(project)["authorized"])

    def test_technical_rejection_and_alignment(self):
        self.grant();project=self.project()
        with self.assertRaises(ValueError):self.register(project,"arrangement_a",300,amplitude=0)
        with self.assertRaises(ValueError):self.register(project,"arrangement_a",300,amplitude=32767)
        self.register(project,"arrangement_a",300)
        with self.assertRaises(ValueError):self.register(project,"mix",600,"arrangement_a",frames=100)
        self.register(project,"arrangement_b",500,amplitude=2000)
        self.register(project,"mix",600,"arrangement_a")
        with self.assertRaises(ValueError):self.lab.start_listening(project)

    def test_isolation_tamper_revoked_session_and_agent(self):
        self.grant();project=self.project();self.complete(project)
        lid=self.lab.start_listening(project)
        self.auth.provision("b","producer","synthetic second password")
        other=self.auth.authenticate(self.auth.login("b","synthetic second password"))
        otherlab=AudioLab(Hub(self.db,"b"),other)
        with self.assertRaises(ValueError):otherlab.get(project)
        with self.assertRaises(ValueError):otherlab.listening_file(lid,"A")
        agent=self.auth.authenticate(self.auth.login("a","synthetic QA password","agent"),"agent")
        with self.assertRaises(PermissionError):AudioLab(self.h,agent).start_listening(project)
        artifact=self.lab.get(project)["artifacts"][0]
        _,path=self.v.verified_path(artifact["file_id"])
        path.chmod(0o600);path.write_bytes(b"tampered")
        self.assertEqual(self.lab.get(project)["state"],"DRAFT_OR_BLOCKED")
        self.auth.logout(self.p)
        with self.assertRaises(PermissionError):self.lab.get(project)
