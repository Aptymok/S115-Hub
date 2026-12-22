"""SFI Studio-only HTTPS OAuth client. Fresh per-install client, no credential persistence."""
import base64
import hashlib
import hmac
import json
import secrets
import time
import urllib.parse
import urllib.request
import urllib.error
import webbrowser
from getpass import getpass
from http.server import BaseHTTPRequestHandler,HTTPServer

ORIGIN="https://www.systemfriction.org"
ENDPOINT=ORIGIN+"/api/mcp/studio"
CALLBACK="http://127.0.0.1:8767/callback"
PROTOCOL="2026-07-28"
TOOLS={"studio_inspect","studio_features","studio_analyze","studio_produce"}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def post(url,body,headers,timeout):
    if url not in (ENDPOINT,ORIGIN+"/api/oauth/token"):raise ValueError("Destino fuera de Studio.")
    req=urllib.request.Request(url,data=body,headers=headers,method="POST")
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=timeout) as res:
            raw=res.read(12*1024*1024+1)
            if len(raw)>12*1024*1024:raise ValueError("Respuesta demasiado grande.")
            if "application/json" not in res.headers.get("Content-Type",""):raise ValueError("Respuesta no JSON.")
            data=json.loads(raw)
            if not isinstance(data,dict):raise ValueError("Respuesta inválida.")
            return data
    except urllib.error.HTTPError as exc:
        raise RuntimeError("SFI Studio rechazó la solicitud HTTP "+str(exc.code)+".") from None
    except (OSError,ValueError) as exc:raise RuntimeError("No se pudo leer SFI Studio ("+type(exc).__name__+").") from None

def authorize(allow_run=False):
    # Dedicated OAuth registration is created by the SFI account owner, not from another integration.
    cid=input("ID del cliente OAuth creado específicamente para S115 Studio: ").strip()
    if not cid.startswith("sfi_ext_") or len(cid)>128:raise ValueError("Se requiere cliente institucional S115 registrado, no credencial ROOT/ChatGPT/Claude.")
    secret=getpass("Secreto de ese cliente S115 (no se guarda): ").strip()
    if not secret.startswith("sfi_sec_") or len(secret)>256:raise ValueError("Secreto de cliente inválido.")
    scopes="studio:read studio:run" if allow_run else "studio:read"
    state=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    outcome={}
    class Callback(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def setup(self):
            super().setup();self.connection.settimeout(10)
        def do_GET(self):
            p=urllib.parse.urlsplit(self.path);q=urllib.parse.parse_qs(p.query)
            valid=(self.headers.get("Host")=="127.0.0.1:8767" and p.path=="/callback" and
               len(q.get("state",[]))==1 and hmac.compare_digest(q["state"][0],state))
            if valid and q.get("iss")==[ORIGIN] and len(q.get("code",[]))==1 and not q.get("error"):
                outcome["code"]=q["code"][0]
            elif valid and q.get("error"):outcome["denied"]=True
            self.send_response(200 if valid else 400);self.send_header("Content-Type","text/plain; charset=utf-8")
            self.send_header("Cache-Control","no-store");self.send_header("Referrer-Policy","no-referrer");self.end_headers()
            self.wfile.write("Vuelve a la terminal S115. No compartas esta URL.".encode() if valid else b"Invalid callback")
    query=urllib.parse.urlencode({"client_id":cid,"redirect_uri":CALLBACK,"response_type":"code","scope":scopes,"state":state,
         "code_challenge":challenge,"code_challenge_method":"S256","resource":ENDPOINT})
    url=ORIGIN+"/api/oauth/authorize?"+query
    with HTTPServer(("127.0.0.1",8767),Callback) as server:
        server.timeout=1
        print("Autoriza solo Studio en tu navegador, con la cuenta propia que controla el audio.")
        if not webbrowser.open(url):print(url)
        deadline=time.monotonic()+180
        while not outcome and time.monotonic()<deadline:server.handle_request()
    if "code" not in outcome:raise PermissionError("OAuth no fue autorizado o expiró.")
    data=post(ORIGIN+"/api/oauth/token",urllib.parse.urlencode({"grant_type":"authorization_code","client_id":cid,"client_secret":secret,
          "code":outcome["code"],"redirect_uri":CALLBACK,"code_verifier":verifier,"resource":ENDPOINT}).encode(),
          {"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"},30)
    token=data.get("access_token"); actual=set(str(data.get("scope","")).split())
    if (not isinstance(token,str) or not token or len(token)>16000 or str(data.get("token_type","")).lower()!="bearer"
         or actual!=set(scopes.split())):raise PermissionError("OAuth no entregó exactamente los permisos de Studio solicitados.")
    return Client(token,allow_run)

class Client:
    def __init__(self,token,allow_run=False):
        self.__token=token; self.allow_run=allow_run; self.seq=0
    def call(self,name,args):
        if name not in TOOLS or (name in ("studio_analyze","studio_produce") and not self.allow_run):
            raise PermissionError("Herramienta fuera de la autorización del cliente.")
        self.seq+=1
        data=post(ENDPOINT,json.dumps({"jsonrpc":"2.0","id":self.seq,"method":"tools/call","params":{"name":name,"arguments":args}}).encode(),
             {"Authorization":"Bearer "+self.__token,"Content-Type":"application/json","Accept":"application/json","MCP-Protocol-Version":PROTOCOL},310)
        result=data.get("result")
        if data.get("jsonrpc")!="2.0" or data.get("id")!=self.seq or data.get("error") or not isinstance(result,dict) or result.get("isError"):
            raise RuntimeError("Studio no devolvió un resultado exitoso.")
        payload=result.get("structuredContent")
        operations={"studio_inspect":"inspect","studio_features":"features","studio_analyze":"analyze","studio_produce":"produce"}
        if not isinstance(payload,dict) or payload.get("ok") is not True or payload.get("operation")!=operations[name]:
            raise RuntimeError("Respuesta de Studio fuera del contrato.")
        return payload

def cli(account,request_id):
    from identity import Identity
    from hub import Hub
    from studio import Studio
    auth=Identity()
    local=auth.login(account,getpass("Contraseña local S115: "))
    p=auth.authenticate(local)
    try:
        studio=Studio(Hub(auth.hub.path,p.account),p);r=studio.get(request_id);s=r["spec"]
        producing=s["mode"] in ("VOICE_MUSICALIZE","MASTER_ADJUST")
        studio._gate(r,producing)
        print("Solicitud:",request_id,"\nModo:",s["mode"],"\nObjeto:",s["object_id"],"\nHuella:",s["original_sha256"],
              "\nIntención:",s["intent"],"\nRestricciones humanas (no son parámetros DSP):",s["constraints"],
              "\nBPM:",s["bpm"]," Tonalidad:",s["key"])
        run=s["mode"]!="OBSERVE"
        budget=None
        if run:
            print("No hay estimador ni límite de coste remoto en el contrato. No se autoriza gasto adicional por defecto.")
            print("Antes de continuar confirma que la ejecución cabe en los recursos autorizados, el derecho de usar Studio y que los parámetros son suficientes. No se envían audio local ni términos del convenio.")
            if input("Escribe AUTORIZO ESTA EJECUCION para realizar un solo intento: ")!="AUTORIZO ESTA EJECUCION":raise PermissionError("No autorizado.")
            if input("¿Ya verificaste con el responsable de Studio los recursos y costes para este intento? Escribe RECURSOS VERIFICADOS: ")!="RECURSOS VERIFICADOS":raise PermissionError("Recursos y coste no confirmados.")
            from studio import budget_approval
            budget={"max_minor":int(input("Máximo aprobado (centavos/unidades menores): ")),
                    "estimated_minor":int(input("Estimación verificada por responsable (unidades menores): ")),
                    "currency":input("Divisa MXN/USD/EUR: ").strip().upper(),
                    "approval_ref":input("Referencia privada de aprobación: ")}
            budget_approval(budget)
        client=authorize(run)
        try:r=studio.run(request_id,client,allow_run=run,allow_production=producing and run,budget=budget)
        except Exception as exc:
            raise SystemExit("No se verificó la operación ("+type(exc).__name__+"). Revisa la solicitud en la consola; no repitas una mutación pendiente.") from None
        print("Estado:",r["state"],"— constancia local guardada; consulta la consola.")
    finally:
        if p:auth.logout(p)
