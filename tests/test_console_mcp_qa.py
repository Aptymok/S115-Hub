"""Real loopback HTTP and SDK stdio integration, no other hub or network services."""
import asyncio
import http.client
import json
import os
import re
import tempfile
import threading
import unittest
from pathlib import Path
from datetime import timedelta,date
from urllib.parse import urlencode
from unittest.mock import patch
from console import create_server
from hub import Hub
from identity import Identity
from vault import Vault
from audio_lab import AudioLab
from observatory import Observatory
from test_audio_lab import tone
from test_identity_vault import pdf
import test_observatory as fixtures


class ConsoleMCPQA(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/"qa.sqlite"
        self.auth=Identity(self.db)
        self.auth.provision("qa","producer","synthetic console credential")
        self.auth.provision("other","researcher","synthetic alternate credential")
        p=self.auth.authenticate(self.auth.login("qa","synthetic console credential"))
        self.h=Hub(self.db,"qa");self.v=Vault(self.h,p)
        self.rid=self.v.record_original("QA synthetic",tone(180))["id"]
        doc=self.v.ingest(pdf(),"agreement")["id"]
        self.v.decide(self.rid,"production","declare","synthetic only",doc,(date.today()+timedelta(days=30)).isoformat())
        self.v.decide(self.rid,"production","review_production","synthetic only")
        self.lab=AudioLab(self.h,p)

    def test_actual_http_console_pilot_observatory_and_security(self):
        with patch.dict(os.environ,{"S115_DB":str(self.db)}):
            server=create_server(0)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def cleanup():
            server.shutdown();server.server_close();thread.join(timeout=3)
        self.addCleanup(cleanup)
        host="127.0.0.1:"+str(server.server_port)
        cookie=""
        def req(method,path,data=None,content_type="application/x-www-form-urlencoded"):
            headers={"Host":host,"Origin":"http://"+host}
            if cookie:headers["Cookie"]=cookie
            if data is not None:headers["Content-Type"]=content_type
            conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=10)
            conn.request(method,path,body=urlencode(data) if isinstance(data,dict) else data,headers=headers)
            r=conn.getresponse();body=r.read();headers=dict(r.getheaders());status=r.status;conn.close()
            return status,headers,body
        status,_,_=req("GET","/observatory");self.assertEqual(status,303)
        _,_,body=req("GET","/login");nonce=re.search(rb'name="csrf" value="([^"]+)"',body)[1].decode()
        status,headers,_=req("POST","/login",{"csrf":nonce,"account":"qa","password":"synthetic console credential"})
        self.assertEqual(status,303);cookie=headers["Set-Cookie"].split(";")[0]
        status,_,body=req("GET","/");self.assertEqual(status,200);self.assertIn(b"/observatory",body)
        csrf=re.search(rb'name="csrf" value="([^"]+)"',body)[1].decode()
        self.assertEqual(req("POST","/lab/create",{"csrf":"wrong"})[0],403)
        status,_,body=req("GET","/lab?id="+self.rid);self.assertEqual(status,200);self.assertIn(b"Versiones y QA",body)
        body={"csrf":csrf,"recording_id":self.rid,"intent":"test","constraints":"no cloning","budget":"100","currency":"MXN","provider":"synthetic","model":"fixture","budget_ref":"QA"}
        self.assertEqual(req("POST","/lab/create",body)[0],303)
        project=self.lab.list(self.rid)[0]["id"]
        def upload(slot,freq,parent):
            data={"csrf":csrf,"recording_id":self.rid,"project_id":project,"slot":slot,"parent_slot":parent,"prompt":"fixture","cost":"0","receipt_ref":"QA no expense"}
            boundary="S115FixtureBoundary"
            blob=b""
            for k,v in data.items():blob+=f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
            blob+=f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"fixture.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode()+tone(freq).read()+f"\r\n--{boundary}--\r\n".encode()
            return req("POST","/lab/upload",blob,"multipart/form-data; boundary="+boundary)
        for args in (("arrangement_a",300,"original"),("arrangement_b",500,"original"),("mix",600,"arrangement_a")):
            status,_,body=upload(*args);self.assertEqual(status,303,body[:500])
        status,headers,_=req("POST","/lab/start",{"csrf":csrf,"recording_id":self.rid,"project_id":project})
        self.assertEqual(status,303)
        path=headers["Location"];lid=path.split("=")[1]
        status,_,body=req("GET",path);self.assertEqual(status,200);self.assertNotIn(b"arrangement_a",body)
        status,headers,body=req("GET","/lab/audio?id="+lid+"&slot=A")
        self.assertEqual(status,200);self.assertEqual(headers["Content-Type"],"audio/wav");self.assertTrue(body.startswith(b"RIFF"))
        self.assertEqual(req("POST","/lab/review",{"csrf":csrf,"listen_id":lid,"choice":"A","assessment":"synthetic","matched":"yes"})[0],303)
        self.assertEqual(self.lab.get(project)["state"],"LOCAL_PILOT_REVIEW_DECLARED")
        # Real HTTP O04 forms exercise prereregister, two observations and review.
        with patch("observatory.utc_now",return_value=fixtures.T):
            self.assertEqual(req("POST","/observatory/create",{"csrf":csrf,**fixtures.plan()})[0],303)
        o=Observatory(self.h,self.lab.p);pid=o.list()[0]["id"]
        for window in ("baseline","target"):
            x=fixtures.sample(window); x["support"]=fixtures.support(x).decode(); x["platform_change"]="no";x["source_checked"]="yes"
            with patch("observatory.utc_now",return_value=fixtures.T+timedelta(days=12)):
                self.assertEqual(req("POST","/observatory/ingest",{"csrf":csrf,"protocol_id":pid,**x})[0],303)
        self.assertEqual(req("POST","/observatory/review",{"csrf":csrf,"protocol_id":pid,"confirm":"yes"})[0],303)
        self.assertEqual(o.get(pid)["candidate"]["transfer"],"NOT_SENT")
        self.assertEqual(req("GET","/observatory")[0],200)
        # Different account cannot access audio.
        req("POST","/logout",{"csrf":csrf});cookie=""
        _,_,body=req("GET","/login");nonce=re.search(rb'name="csrf" value="([^"]+)"',body)[1].decode()
        _,headers,_=req("POST","/login",{"csrf":nonce,"account":"other","password":"synthetic alternate credential"})
        cookie=headers["Set-Cookie"].split(";")[0]
        self.assertEqual(req("GET","/lab/audio?id="+lid+"&slot=A")[0],404)
        self.assertNotIn(pid.encode(),req("GET","/observatory")[2])

    def test_sdk_stdio_read_only_capabilities(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        project=self.lab.create(self.rid,"intent","constraint",0,"MXN","fixture","synthetic","QA")["id"]
        with patch("observatory.utc_now",return_value=fixtures.T):
            pid=Observatory(self.h,self.lab.p).create(fixtures.plan())["id"]
        sessionfile=Path(self.temp.name)/"agent.session"
        self.auth.write_agent_session("qa","synthetic console credential",sessionfile)
        async def run():
            import sys
            env={**os.environ,"S115_DB":str(self.db),"S115_AGENT_SESSION_FILE":str(sessionfile),"S115_ACCOUNT":"other"}
            params=StdioServerParameters(command=sys.executable,args=["hub.py","mcp"],cwd=str(Path(__file__).resolve().parents[1]),env=env)
            async with stdio_client(params) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    names={t.name for t in (await session.list_tools()).tools}
                    self.assertTrue({"s115_audio_pilots","s115_observatory_protocols"}<=names)
                    self.assertFalse({"s115_studio_run","s115_observatory_review","s115_lab_review"} & names)
                    a=await session.call_tool("s115_audio_pilots",{"recording_id":self.rid})
                    b=await session.call_tool("s115_observatory_protocols",{})
                    self.assertFalse(a.isError);self.assertFalse(b.isError)
                    self.assertIn(project,str(a));self.assertIn(pid,str(b))
                    self.assertNotIn("mapping",str(a))
        asyncio.run(run())
