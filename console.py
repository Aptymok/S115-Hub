"""One loopback console, with a server-issued CSRF nonce. Not a hosted multi-user app."""
import html
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from hub import Hub, KINDS, FIELDS, OPTIONAL, PLATFORMS, TOPICS, METHODS
from radar import shortlist
from identity import permitted_kinds

LABELS = {"prospect":"Prospectos","proposal":"Propuestas","calendar":"Calendario","recording":"Grabaciones y derechos","signal":"Observaciones","projection":"Proyecciones musicales","task":"Pendientes"}
FIELD_LABELS = {
 "name":"Nombre comercial","sector":"Sector","source":"URL HTTPS de la fuente","reason":"Qué se observó en la fuente (no inferir necesidad)", "signal_type":"Tipo de oportunidad", "observed_date":"Fecha de observación (AAAA-MM-DD)", "published_date":"Fecha publicada (AAAA-MM-DD)", "deadline_date":"Fecha límite (AAAA-MM-DD)", "budget_declared":"Presupuesto anunciado (no es ingreso)", "ai_policy":"Condición de IA", "rights_constraint":"Condiciones de derechos y uso", "origin_ref":"Procedencia / ejecución de investigación",
 "prospect_id":"ID del prospecto","offer":"Oferta y alcance","price":"Importe propuesto (entero)","price_basis":"Unidad de cotización","currency":"Moneda","next_step":"Siguiente paso",
 "platform":"Plataforma","scheduled_for":"Fecha prevista (ISO 8601 con zona)","material":"Material / texto","objective":"Objetivo",
 "title":"Título","sha256":"SHA-256 declarado","studio_object_ref":"Referencia del audio en SFI Studio","agreement_ref":"Referencia a convenio de grabación","master_claim":"Titularidad declarada",
 "training_consent_ref":"Referencia a consentimiento de entrenamiento (opcional, no verificado)","voice_consent_ref":"Referencia a consentimiento de voz sintética (opcional, no verificado)","intake_sha256":"Huella de ficha original (opcional)","original_file_ref":"Referencia original local (asignada por importación)",
 "topic":"Tema de la muestra","period_start":"Inicio de ventana (ISO 8601 con zona)","period_end":"Fin de ventana (ISO 8601 con zona)",
 "count":"Numerador","denominator":"Total de la muestra (0 si desconocido)","collection_basis":"Base declarada del uso","sample_method":"Cómo se recogió la muestra",
 "recording_id":"ID de grabación","intent":"Intención artística","method":"Método SFI solicitado","hypothesis":"Hipótesis antes de producir","falsifier":"Qué resultado la refutaría","context_ref":"Contexto SFI (referencia)","due":"Fecha límite (ISO 8601 con zona)"
}
OPTIONS = {"price_basis":("fixed","hourly"),"signal_type":("paid_request","partner_channel","catalog_channel","restricted","sfi_candidate"),"ai_policy":("explicit_ai_context","human_only","review_required","unknown"),"platform":PLATFORMS,"topic":TOPICS,"currency":("MXN","USD","EUR"),"method":METHODS,"master_claim":("unresolved","s115_claimed","artist_claimed","licensed"),"collection_basis":("unknown","public_authorized","account_authorized")}
E = lambda v: html.escape(str(v),quote=True)
RADAR_LABELS={"SOLICITUD_PUBLICADA":"Solicitud remunerada publicada · comprobar vigencia","REVALIDAR":"Volver a verificar la fuente","CANAL_POTENCIAL":"Canal comercial · sin encargo confirmado","CANDIDATO_SIN_VALIDAR":"Candidato pendiente de contrastar","RESTRINGIDA":"No presentar música generada por IA","VENCIDA":"Fecha publicada vencida"}
VALUE_LABELS={"paid_request":"Solicitud remunerada","partner_channel":"Posible colaboración","catalog_channel":"Recepción de catálogo","restricted":"Restringido","sfi_candidate":"Candidato SFI provisional","explicit_ai_context":"La fuente menciona IA; confirmar permiso","human_only":"Restricción de generación IA","review_required":"Revisar términos y permiso","unknown":"Desconocida","fixed":"Importe fijo","hourly":"Importe por hora"}
def visible_value(k,v):
    if k=="source" and v:
        return f'<a href="{E(v)}" target="_blank" rel="noopener noreferrer">Abrir fuente original</a>'
    return E(VALUE_LABELS.get(v,v) if isinstance(v,str) and v else (v if v!="" else "—"))
STYLE = """
:root{color-scheme:dark;--bg:#111211;--panel:#191b18;--line:#363832;--ink:#f0efe7;--muted:#b2b2a5;--copper:#e39b63}
*{box-sizing:border-box}body{font:15px/1.55 system-ui,sans-serif;background:var(--bg);color:var(--ink);margin:0}
header{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--line);padding:22px 5vw}
.brand{font-size:28px;font-weight:850;letter-spacing:-1.5px}.brand em{font-style:normal;color:var(--copper)}.tag{font:12px monospace;color:var(--muted)}
main{max-width:1250px;margin:auto;padding:38px 5vw}h1{font-size:clamp(35px,5vw,60px);line-height:1;letter-spacing:-3px;margin:0 0 14px}h2{font-size:22px;letter-spacing:-.5px}p{color:var(--muted)}
nav{display:flex;gap:8px;flex-wrap:wrap;margin:26px 0 32px}a{color:var(--copper);text-decoration:none}nav a{padding:8px 12px;border:1px solid var(--line);border-radius:4px;color:var(--ink)}nav a:hover,nav a.active{border-color:var(--copper);color:var(--copper)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px}.stat{background:var(--panel);border:1px solid var(--line);padding:15px}.stat strong{display:block;font-size:28px;color:var(--ink)}
.grid{display:grid;grid-template-columns:minmax(260px,360px) 1fr;gap:28px}.panel,article{border:1px solid var(--line);background:var(--panel);padding:20px;margin-bottom:12px}
label{display:block;font-size:13px;color:var(--muted);margin:12px 0 5px}input,select,textarea{width:100%;background:#10110f;color:var(--ink);border:1px solid var(--line);padding:11px;border-radius:3px;font:inherit}button{margin-top:20px;padding:12px 18px;background:var(--copper);color:#17120e;border:0;border-radius:3px;font-weight:750;cursor:pointer}
dl{display:grid;grid-template-columns: minmax(100px,35%) 1fr;gap:5px 12px;margin:12px 0}dt{color:var(--muted);font-size:12px}dd{margin:0;overflow-wrap:anywhere;white-space:pre-wrap}small{color:var(--muted);overflow-wrap:anywhere}.notice{border-left:3px solid var(--copper);padding:10px 16px;color:var(--ink);background:var(--panel)}.search{display:flex;gap:8px}.search button{margin:0}footer{padding:20px 5vw;border-top:1px solid var(--line);color:var(--muted);font-size:12px}@media(max-width:760px){.grid{grid-template-columns:1fr}dl{display:block}dd{margin-bottom:9px}}
"""
def page(h,kind,query,nonce,error="",role=""):
    info=h.overview()
    visible=permitted_kinds(role) if role else KINDS
    links="".join(f'<a class="{"active" if k==kind else ""}" href="/?kind={k}">{E(LABELS[k])}</a>' for k in KINDS if k in visible)
    stats="".join(f'<a class="stat" href="/?kind={k}"><small>{E(LABELS[k])}</small><strong>{n}</strong></a>' for k,n in info["counts"].items() if k in visible)
    fields=[]
    for k in FIELDS[kind]:
        if k=="original_file_ref":continue
        required="" if k in OPTIONAL.get(kind,set()) else "required"
        if k in OPTIONS:
            opts=('<option value="">Sin definir</option>' if not required else '')+"".join(f'<option value="{E(v)}">{E(VALUE_LABELS.get(v,v))}</option>' for v in OPTIONS[k])
            control=f'<select name="{k}" id="{k}" {required}>{opts}</select>'
        elif k in ("reason","offer","next_step","material","objective","intent","hypothesis","falsifier","sample_method"):
            control=f'<textarea name="{k}" id="{k}" rows="3" maxlength="2000" {required}></textarea>'
        else:
            typ="number" if k in ("count","denominator","price") else "text"
            control=f'<input type="{typ}" name="{k}" id="{k}" maxlength="2000" {required}>'
        fields.append(f'<label for="{k}">{E(FIELD_LABELS[k])}</label>{control}')
    records=[]
    entries=shortlist(h) if kind=="prospect" else h.list(kind,query)
    if kind=="prospect" and query: entries=[r for r in entries if query.casefold() in json.dumps(r["data"],ensure_ascii=False).casefold()]
    for r in entries:
        vals="".join(f'<dt>{E(FIELD_LABELS.get(k,k))}</dt><dd>{visible_value(k,v)}</dd>' for k,v in r["data"].items())
        records.append(f'<article><small>{E(RADAR_LABELS.get(r.get("qualification"),"Borrador"))} · {E(r["created_at"])} · {E(r["id"])}</small><dl>{vals}</dl></article>')
    empty="".join(records) or "<p>No hay registros en esta sección. Agrega el primero con una fuente o referencia verificable.</p>"
    return f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>S115 · Signal Hub</title><style>{STYLE}</style><header><div class="brand">S115<em>.</em> SIGNAL HUB</div><div class="tag">{E(role or "OPERADOR LOCAL")} · S115</div></header><main><h1>Tu estudio, en observación.</h1><p>Operación de {E(info["account"])} · Registro local. No envía mensajes, no publica y no entrena modelos.</p><div class="stats">{stats}</div><p>{("Investigación: "+str(info["institutional_candidates"])+" candidatos agregados revisados; todavía no enviados a SFI.") if role in ("","producer","researcher") else ""}</p><nav>{links}{'<a href="/vault">Originales y derechos privados</a>' if role in ("","producer","artist") else ""}</nav><form method="post" action="/logout"><input type="hidden" name="csrf" value="{nonce}"><button>Cerrar sesión</button></form><h2>{E(LABELS[kind])}</h2>{f'<p class="notice">{E(error)}</p>' if error else ""}<div class="grid"><section class="panel"><h2>Nuevo registro</h2><form method="post" action="/add"><input type="hidden" name="kind" value="{kind}"><input type="hidden" name="csrf" value="{nonce}">{''.join(fields)}<button>Guardar borrador</button></form></section><section><form class="search" method="get" action="/"><input type="hidden" name="kind" value="{kind}"><input aria-label="Buscar registros" name="q" placeholder="Buscar en esta cuenta" value="{E(query)}"><button>Buscar</button></form><h2>Registros guardados</h2>{empty}</section></div></main><footer>Signal Hub · Desarrollo local. Sesión local autenticada. OAuth remoto, ejecución externa y entrenamiento siguen desactivados.</footer></html>'''

def _shell(title,content):
    return f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>S115 · {E(title)}</title><style>{STYLE}</style><header><div class="brand">S115<em>.</em> SIGNAL HUB</div></header><main>{content}</main></html>'''

def login_page(nonce,error=""):
    message=f'<p class="notice">{E(error)}</p>' if error else ""
    return _shell("Acceso",f'''<section class="panel" style="max-width:420px;margin:8vh auto"><h1>Acceso privado.</h1><p>Cuenta local de S115. No introduce credenciales de SFI.</p>{message}<form method="post" action="/login"><input type="hidden" name="csrf" value="{nonce}"><label for="account">Cuenta</label><input id="account" name="account" autocomplete="username" maxlength="100" required><label for="password">Contraseña</label><input id="password" type="password" name="password" autocomplete="current-password" maxlength="256" required><button>Entrar</button></form></section>''')

def vault_page(h,p,nonce,error=""):
    from vault import Vault
    v=Vault(h,p)
    if p.role not in ("producer","artist"):
        return _shell("Acceso restringido",'<a href="/">Volver a la consola</a><h1>Expedientes reservados.</h1><p>Tu rol no incluye acceso a grabaciones privadas.</p>')
    files=v.list()
    docs="".join(f'<article><strong>{"Original WAV" if f["kind"]=="original" else "Documento PDF"}</strong><p>{E(f["sha256"])} · {f["bytes"]} bytes</p><a href="/download?id={E(f["id"])}">Descargar archivo privado</a></article>' for f in files)
    recs="".join(f'<article><strong>{E(r["data"]["title"])}</strong><p>{E(r["data"]["sha256"])}</p><a href="/rights?id={E(r["id"])}">Consultar expediente y permisos</a></article>' for r in h.list("recording"))
    err=f'<p class="notice">{E(error)}</p>' if error else ""
    return _shell("Originales",f'''<a href="/">Volver a la consola</a><h1>Originales y derechos.</h1><p>Cuenta {E(p.account)} · {E(p.role)}. Archivos separados por cuenta; no se publican ni se entrenan modelos.</p>{err}<div class="grid"><section class="panel"><h2>Original WAV PCM</h2><form method="post" action="/upload" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{nonce}"><input type="hidden" name="kind" value="original"><label>Título</label><input name="title" maxlength="2000" required><label>Archivo original (máx. 150 MB)</label><input type="file" name="file" accept=".wav" required><button>Registrar original privado</button></form><h2>Documento de derechos</h2><form method="post" action="/upload" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{nonce}"><input type="hidden" name="kind" value="agreement"><label>PDF (máx. 10 MB)</label><input type="file" name="file" accept=".pdf" required><button>Guardar evidencia privada</button></form></section><section><h2>Grabaciones</h2>{recs or "<p>Sin originales registrados.</p>"}<h2>Archivos privados</h2>{docs or "<p>Sin archivos.</p>"}</section></div>''')

def rights_page(h,p,nonce,ident,error=""):
    from vault import Vault,PURPOSES
    v=Vault(h,p)
    rec=v.recording(ident);s=v.status(ident);hist=v.history(ident)
    labels={"production":"Producción","distribution":"Distribución","institutional_research":"Investigación SFI","training":"Entrenamiento de IA","voice_synthesis":"Síntesis de voz","master_ownership":"Titularidad del máster"}
    status_labels={"PENDING":"Pendiente","BLOCKED":"Bloqueado/retirado","EXPIRED":"Vigencia vencida","EVIDENCE_UNVERIFIED":"Evidencia no comprobada","LOCAL_PRODUCTION_REVIEWED":"Revisión humana local registrada","DECLARED_DOCUMENT_REVIEW_REQUIRED":"Declaración documentada · revisión requerida"}
    states="".join(f'<dt>{labels[k]}</dt><dd>{E(status_labels.get(value,value))}</dd>' for k,value in s["purpose_status"].items())
    options="".join(f'<option value="{k}">{labels[k]}</option>' for k in PURPOSES)
    evidence="".join(f'<option value="{E(d["id"])}">{E(d["sha256"][:16])}… · PDF privado</option>' for d in v.list() if d["kind"]=="agreement")
    actions='<option value="declare">Declarar permiso con evidencia</option><option value="deny">Denegar</option><option value="withdraw">Retirar permiso</option>'
    if p.role=="producer":actions+='<option value="review_production">Registrar revisión humana de producción</option>'
    event_names={"declare":"Declaración","deny":"Denegación","withdraw":"Retiro","review_production":"Revisión humana declarada"}
    history="".join(f'<article><small>{E(e["created_at"])}</small><p>{E(labels[e["purpose"]])} · {E(event_names[e["action"]])}</p><p>{E(e["scope"])}</p></article>' for e in hist)
    err=f'<p class="notice">{E(error)}</p>' if error else ""
    return _shell("Derechos",f'''<a href="/vault">Volver a originales</a><h1>{E(rec["title"])}</h1><p>Integridad del original: {"comprobada" if s["original_integrity_verified"] else "no comprobada"}. Ninguna acción externa habilitada.</p>{err}<div class="grid"><section class="panel"><h2>Registrar decisión</h2><form method="post" action="/rights/decision"><input type="hidden" name="csrf" value="{nonce}"><input type="hidden" name="recording_id" value="{E(ident)}"><label>Finalidad</label><select name="purpose">{options}</select><label>Acción</label><select name="action">{actions}</select><label>Alcance, territorio y condiciones revisadas</label><textarea name="scope" maxlength="2000" required></textarea><label>Documento privado (para declarar permiso)</label><select name="evidence_id"><option value="">Seleccionar PDF</option>{evidence}</select><label>Vigencia (requerida al declarar)</label><input type="date" name="until_date"><button>Registrar en expediente</button></form><p>Una revisión es una declaración humana, no una firma electrónica ni transferencia de propiedad.</p></section><section><h2>Permisos por finalidad</h2><dl>{states}</dl><h2>Historial</h2>{history or "<p>Sin decisiones registradas.</p>"}</section></div>''')

def serve():
    import cgi, hmac, hashlib, shutil
    from http.cookies import SimpleCookie
    from identity import Identity,SESSION_SECONDS
    from vault import Vault,AUDIO_LIMIT
    identity=Identity(); login_nonce=secrets.token_urlsafe(32); csrf_key=secrets.token_bytes(32)
    bound="127.0.0.1:8766"
    class H(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(45)
        def _principal(self):
            try:
                cookies=SimpleCookie();cookies.load(self.headers.get("Cookie",""))
                return identity.authenticate(cookies["s115_session"].value if "s115_session" in cookies else "", "browser")
            except (ValueError,KeyError):return None
        def _csrf(self,p):
            return hmac.new(csrf_key,p.session_hash.encode(),hashlib.sha256).hexdigest()
        def html(self,body,status=200):
            self.send_response(status);self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer");self.end_headers();self.wfile.write(body.encode())
        def redirect(self,path,cookie=None):
            self.send_response(303);self.send_header("Location",path);self.send_header("Cache-Control","no-store")
            if cookie:self.send_header("Set-Cookie",cookie)
            self.end_headers()
        def form(self,max_bytes=24000):
            if self.headers.get("Content-Type","").split(";")[0]!="application/x-www-form-urlencoded":raise ValueError("Formulario inválido.")
            length=int(self.headers.get("Content-Length","0"))
            if not 0<length<=max_bytes:raise ValueError("Tamaño de formulario inválido.")
            raw=self.rfile.read(length)
            return {k:v[0] for k,v in parse_qs(raw.decode(),keep_blank_values=True,max_num_fields=40).items()}
        def do_GET(self):
            if self.headers.get("Host")!=bound:self.send_error(404);return
            route=urlsplit(self.path);params=parse_qs(route.query);p=self._principal()
            if route.path=="/login":
                self.redirect("/") if p else self.html(login_page(login_nonce));return
            if not p:self.redirect("/login");return
            h=Hub(identity.hub.path,p.account);csrf=self._csrf(p)
            try:
                if route.path=="/":
                    kind=params.get("kind",[next(k for k in KINDS if k in permitted_kinds(p.role))])[0]
                    if kind not in permitted_kinds(p.role):self.send_error(403);return
                    self.html(page(h,kind,params.get("q",[""])[0][:500],csrf,role=p.role))
                elif route.path=="/vault":self.html(vault_page(h,p,csrf))
                elif route.path=="/rights":self.html(rights_page(h,p,csrf,params.get("id",[""])[0]))
                elif route.path=="/download":
                    row,path=Vault(h,p).verified_path(params.get("id",[""])[0])
                    suffix="wav" if row["kind"]=="original" else "pdf"
                    self.send_response(200);self.send_header("Content-Type","application/octet-stream")
                    self.send_header("Content-Disposition",f'attachment; filename="{row["id"]}.{suffix}"')
                    self.send_header("Content-Length",str(row["bytes"]));self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.end_headers()
                    with path.open("rb") as f:shutil.copyfileobj(f,self.wfile)
                else:self.send_error(404)
            except (ValueError,PermissionError,OSError):self.send_error(404)
        def do_POST(self):
            if self.headers.get("Host")!=bound or self.headers.get("Origin")!="http://"+bound:self.send_error(403);return
            if self.path=="/login":
                try:
                    data=self.form()
                    if not secrets.compare_digest(data.get("csrf",""),login_nonce):self.send_error(403);return
                    token=identity.login(data.get("account",""),data.get("password",""))
                    self.redirect("/",f"s115_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_SECONDS}")
                except (ValueError,PermissionError):self.html(login_page(login_nonce,"Acceso no concedido. Comprueba credenciales o espera un minuto."),403)
                return
            p=self._principal()
            if not p:self.send_error(403);return
            h=Hub(identity.hub.path,p.account);csrf=self._csrf(p)
            if self.path=="/upload":
                if p.role not in ("producer","artist"):self.send_error(403);return
                try:
                    length=int(self.headers.get("Content-Length","0"))
                    if not 0<length<=AUDIO_LIMIT+65536 or not self.headers.get("Content-Type","").startswith("multipart/form-data;"):raise ValueError("Carga inválida.")
                    form=cgi.FieldStorage(fp=self.rfile,headers=self.headers,environ={"REQUEST_METHOD":"POST","CONTENT_TYPE":self.headers["Content-Type"],"CONTENT_LENGTH":str(length)},limit=length,keep_blank_values=True,max_num_fields=8)
                    if not secrets.compare_digest(str(form.getfirst("csrf","")),csrf):self.send_error(403);return
                    field=form["file"]
                    if isinstance(field,list) or field.file is None or not field.filename:raise ValueError("Archivo requerido.")
                    v=Vault(h,p);kind=form.getfirst("kind","")
                    if kind=="original":v.record_original(form.getfirst("title",""),field.file)
                    elif kind=="agreement":v.ingest(field.file,"agreement")
                    else:raise ValueError("Clase de archivo inválida.")
                    self.redirect("/vault")
                except (ValueError,KeyError,PermissionError,OSError,TypeError) as exc:self.html(vault_page(h,p,csrf,str(exc)),400)
                return
            try:data=self.form()
            except (ValueError,UnicodeError):self.send_error(400);return
            if not secrets.compare_digest(data.pop("csrf",""),csrf):self.send_error(403);return
            if self.path=="/logout":
                identity.logout(p);self.redirect("/login","s115_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0");return
            if self.path=="/add":
                kind=data.pop("kind","")
                if kind not in permitted_kinds(p.role):self.send_error(403);return
                if kind=="recording" and p.role not in ("producer","artist"):self.send_error(403);return
                try:h.add(kind,data)
                except ValueError as exc:self.html(page(h,kind,"",csrf,str(exc),role=p.role),400);return
                self.redirect("/?kind="+kind);return
            if self.path=="/rights/decision":
                ident=data.get("recording_id","")
                try:
                    Vault(h,p).decide(ident,data.get("purpose",""),data.get("action",""),data.get("scope",""),data.get("evidence_id",""),data.get("until_date",""))
                    self.redirect("/rights?id="+ident)
                except (ValueError,PermissionError):
                    try:self.html(rights_page(h,p,csrf,ident,"No se registró la decisión: verifica rol, evidencia y vigencia."),400)
                    except (ValueError,PermissionError):self.send_error(404)
                return
            self.send_error(404)
    print("S115 local: http://"+bound,flush=True)
    ThreadingHTTPServer(("127.0.0.1",8766),H).serve_forever()
