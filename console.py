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
    if role in ("producer","researcher"):links+='<a href="/observatory">Observatorio O04</a>'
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
    return f'''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>S115 · Signal Hub</title><style>{STYLE}</style><header><div class="brand">S115<em>.</em> SIGNAL HUB</div><div class="tag">{E(role or "OPERADOR LOCAL")} · S115</div></header><main><h1>Tu estudio, en observación.</h1><p>Operación de {E(info["account"])} · Registro local. No envía mensajes, no publica y no entrena modelos.</p><div class="stats">{stats}</div><p>{("Investigación: "+str(info["institutional_candidates"])+" candidatos agregados revisados; todavía no enviados a SFI.") if role in ("","producer","researcher") else ""}</p><nav>{links}{'<a href="/vault">Originales y derechos privados</a>' if role in ("","producer","artist") else ""}</nav><form method="post" action="/logout"><input type="hidden" name="csrf" value="{nonce}"><button>Cerrar sesión</button></form><h2>{E(LABELS[kind])}</h2>{f'<p class="notice">{E(error)}</p>' if error else ""}<div class="grid"><section class="panel"><h2>Nuevo registro</h2><form method="post" action="/add"><input type="hidden" name="kind" value="{kind}"><input type="hidden" name="csrf" value="{nonce}">{''.join(fields)}<button>Guardar borrador</button></form></section><section><form class="search" method="get" action="/"><input type="hidden" name="kind" value="{kind}"><input aria-label="Buscar registros" name="q" placeholder="Buscar en esta cuenta" value="{E(query)}"><button>Buscar</button></form><h2>Registros guardados</h2>{empty}</section></div></main><footer>Signal Hub · Desarrollo local. Sesión local autenticada. OAuth remoto de Studio se autoriza por separado en la terminal del operador. Sin publicación ni entrenamiento.</footer></html>'''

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
    docs="".join(f'<article><strong>{"WAV custodiado" if f["kind"]=="original" else "Documento PDF"}</strong><p>{E(f["sha256"])} · {f["bytes"]} bytes</p><a href="/download?id={E(f["id"])}">Descargar archivo privado</a></article>' for f in files)
    recs="".join(f'<article><strong>{E(r["data"]["title"])}</strong><p>{E(r["data"]["sha256"])}</p><a href="/rights?id={E(r["id"])}">Consultar expediente y permisos</a> · <a href="/studio?id={E(r["id"])}">Laboratorio de audio</a></article>' for r in h.list("recording"))
    err=f'<p class="notice">{E(error)}</p>' if error else ""
    return _shell("Originales",f'''<a href="/">Volver a la consola</a><h1>Originales y derechos.</h1><p>Cuenta {E(p.account)} · {E(p.role)}. Archivos separados por cuenta; no se publican ni se entrenan modelos.</p>{err}<div class="grid"><section class="panel"><h2>Original WAV PCM</h2><form method="post" action="/upload" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{nonce}"><input type="hidden" name="kind" value="original"><label>Título</label><input name="title" maxlength="2000" required><label>Archivo original (máx. 150 MB)</label><input type="file" name="file" accept=".wav" required><button>Registrar original privado</button></form><h2>Documento de derechos</h2><form method="post" action="/upload" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{nonce}"><input type="hidden" name="kind" value="agreement"><label>PDF (máx. 10 MB)</label><input type="file" name="file" accept=".pdf" required><button>Guardar evidencia privada</button></form></section><section><h2>Grabaciones</h2>{recs or "<p>Sin originales registrados.</p>"}<h2>Archivos privados</h2>{docs or "<p>Sin archivos.</p>"}</section></div>''')

def rights_page(h,p,nonce,ident,error=""):
    from vault import Vault,PURPOSES
    v=Vault(h,p)
    rec=v.recording(ident);s=v.status(ident);hist=v.history(ident)
    labels={"studio_analysis":"Análisis privado en SFI Studio","production":"Producción","distribution":"Distribución","institutional_research":"Investigación SFI","training":"Entrenamiento de IA","voice_synthesis":"Síntesis de voz","master_ownership":"Titularidad del máster"}
    status_labels={"PENDING":"Pendiente","BLOCKED":"Bloqueado/retirado","EXPIRED":"Vigencia vencida","EVIDENCE_UNVERIFIED":"Evidencia no comprobada","LOCAL_PRODUCTION_REVIEWED":"Revisión humana local registrada","LOCAL_ANALYSIS_REVIEWED":"Permiso de análisis revisado localmente","DECLARED_DOCUMENT_REVIEW_REQUIRED":"Declaración documentada · revisión requerida"}
    states="".join(f'<dt>{labels[k]}</dt><dd>{E(status_labels.get(value,value))}</dd>' for k,value in s["purpose_status"].items())
    options="".join(f'<option value="{k}">{labels[k]}</option>' for k in PURPOSES)
    evidence="".join(f'<option value="{E(d["id"])}">{E(d["sha256"][:16])}… · PDF privado</option>' for d in v.list() if d["kind"]=="agreement")
    actions='<option value="declare">Declarar permiso con evidencia</option><option value="deny">Denegar</option><option value="withdraw">Retirar permiso</option>'
    if p.role=="producer":actions+='<option value="review_production">Registrar revisión humana de producción</option><option value="review_analysis">Registrar revisión humana de análisis en Studio</option>'
    event_names={"declare":"Declaración","deny":"Denegación","withdraw":"Retiro","review_production":"Revisión humana declarada","review_analysis":"Revisión humana de análisis declarada"}
    history="".join(f'<article><small>{E(e["created_at"])}</small><p>{E(labels[e["purpose"]])} · {E(event_names[e["action"]])}</p><p>{E(e["scope"])}</p></article>' for e in hist)
    err=f'<p class="notice">{E(error)}</p>' if error else ""
    return _shell("Derechos",f'''<a href="/vault">Volver a originales</a> · <a href="/studio?id={E(ident)}">Laboratorio de audio</a><h1>{E(rec["title"])}</h1><p>Integridad del original: {"comprobada" if s["original_integrity_verified"] else "no comprobada"}. Este registro no autoriza por sí solo ninguna ejecución externa.</p>{err}<div class="grid"><section class="panel"><h2>Registrar decisión</h2><form method="post" action="/rights/decision"><input type="hidden" name="csrf" value="{nonce}"><input type="hidden" name="recording_id" value="{E(ident)}"><label>Finalidad</label><select name="purpose">{options}</select><label>Acción</label><select name="action">{actions}</select><label>Alcance, territorio y condiciones revisadas</label><textarea name="scope" maxlength="2000" required></textarea><label>Documento privado (para declarar permiso)</label><select name="evidence_id"><option value="">Seleccionar PDF</option>{evidence}</select><label>Vigencia (requerida al declarar)</label><input type="date" name="until_date"><button>Registrar en expediente</button></form><p>Una revisión es una declaración humana, no una firma electrónica ni transferencia de propiedad.</p></section><section><h2>Permisos por finalidad</h2><dl>{states}</dl><h2>Historial</h2>{history or "<p>Sin decisiones registradas.</p>"}</section></div>''')

def studio_page(h,p,nonce,ident,error=""):
    from studio import Studio,KEYS,METHOD_LIMITS
    from vault import Vault
    st=Studio(h,p);rec=st.v.recording(ident);rights=st.v.status(ident)
    requests=[]
    states={"DRAFT":"Propuesta guardada","SOURCE_READBACK":"Medidas de fuente recuperadas","OBSERVATION_READBACK":"Análisis leído de Studio","TECHNICAL_READBACK":"Versión releída y contrastada","HUMAN_LISTENING_DECLARED":"Escucha humana registrada","MUTATION_REQUESTED":"Solicitud enviada; resultado pendiente","OUTPUT_REFERENCE_REPORTED":"Referencia de resultado; falta verificación","RECONCILIATION_REQUIRED":"Revisar en Studio antes de repetir","BLOCKED":"No se verificó la operación"}
    mode_labels={"OBSERVE":"Recuperar medidas existentes","ANALYZE":"Solicitar análisis acústico","VOICE_MUSICALIZE":"Musicalizar voz original","MASTER_ADJUST":"Probar ajuste del máster"}
    for r in st.list(ident):
        spec=r["spec"];events=[]
        for e in r["events"]:
            d=e["data"];snap=d.get("snapshot");lines=[]
            if snap:
                lines.append("<h3>Medidas recuperadas de Studio</h3><dl>"+"".join(f'<dt>{E(KEYS.get(m["feature"],m["feature"]))}</dt><dd>{E(m["value"])} {E(m["unit"])}</dd>' for m in snap["metrics"])+"</dl>")
                lines.append(f'<small>Motor: {E(snap["engine_version"])} · {"Análisis completo según Studio" if snap["analysis_status"]=="COMPLETE" else "Análisis degradado; faltan medidas"} · Huella: {E(snap["sha256"])}</small>')
            if d.get("budget"):lines.append(f'<p>Presupuesto declarado: {E(d["budget"]["max_minor"])} unidades menores {E(d["budget"]["currency"])}. Estimado: {E(d["budget"]["estimated_minor"])}. No es cobro verificado ni límite remoto.</p>')
            if e["kind"]=="SOURCE_READBACK" and d.get("analysis_ack_correlated") is False:lines.append("<p>El servidor no entregó identificador del intento en la respuesta de análisis; la lectura corresponde al registro actual, no a causalidad comprobada.</p>")
            if d.get("suggestions"):lines.append("<h3>Qué probar a oído</h3><ul>"+"".join(f"<li>{E(x)}</li>" for x in d["suggestions"])+"</ul>")
            if d.get("comparison"):lines.append("<h3>Original frente a versión</h3><dl>"+"".join(f'<dt>{E(KEYS.get(m["feature"],m["feature"]))}</dt><dd>{E(m["before"])} → {E(m["after"])} {E(m["unit"])}; diferencia {E(m["delta"])}</dd>' for m in d["comparison"])+"</dl>")
            if e["kind"]=="HUMAN_LISTENING_DECLARED":lines.append(f'<p>{E(d["assessment"])}</p><p>Elección declarada: {E({"original":"Original","variant":"Versión","no_preference":"Sin preferencia"}[d["choice"]])}. Escucha ciega declarada: {"sí" if d["blind_declared"] else "no"}.</p>')
            if e["kind"]=="RECONCILIATION_REQUIRED":lines.append("<p>La solicitud pudo haber llegado al servidor. Comprueba el objeto remoto; no se repetirá automáticamente.</p>")
            events.append(f'<section class="panel"><small>{E(e["at"])}</small><h3>{E(states.get(e["kind"],e["kind"]))}</h3>{"".join(lines)}</section>')
        review=""
        if any(e["kind"]=="TECHNICAL_READBACK" for e in r["events"]):
            review=f'<form method="post" action="/studio/listen"><input type="hidden" name="csrf" value="{nonce}"><input type="hidden" name="recording_id" value="{E(ident)}"><input type="hidden" name="request_id" value="{E(r["id"])}"><label>¿Qué escuchaste y qué preservó mejor la intención?</label><textarea name="assessment" required maxlength="2000"></textarea><label>Preferencia después de escuchar a volumen igualado</label><select name="choice"><option value="original">Original</option><option value="variant">Versión propuesta</option><option value="no_preference">Sin preferencia</option></select><label><input style="width:auto" type="checkbox" name="blind" value="yes"> Escuché sin conocer cuál era cada versión</label><button>Registrar escucha</button></form>'
        requests.append(f'<article><small>{E(states.get(r["state"],r["state"]))}</small><h2>{E(mode_labels[spec["mode"]])}</h2><p>{E(spec["intent"])}</p><p>Conservar / evitar: {E(spec["constraints"])}</p><small>Solicitud: {E(r["id"])} · Objeto Studio: {E(spec["object_id"])}</small><p>BPM: {E(spec["bpm"] if spec["bpm"] else "Sin fijar")} · Tonalidad: {E(spec["key"] or "Sin fijar")}</p>{"".join(events)}{review}</article>')
    missing="Permiso de análisis revisado." if rights["purpose_status"].get("studio_analysis")=="LOCAL_ANALYSIS_REVIEWED" else "Falta revisar el permiso de análisis en el expediente."
    opts="".join(f'<option value="{k}">{E(v)}</option>' for k,v in mode_labels.items())
    methods="".join(f'<dt>{E(k)}</dt><dd>{E(v)}</dd>' for k,v in METHOD_LIMITS.items())
    return _shell("Laboratorio de audio",f"""<a href="/vault">Originales</a> · <a href="/rights?id={E(ident)}">Derechos</a> · <a href="/lab?id={E(ident)}">Versiones y QA O03</a><h1>Laboratorio de audio.</h1><p>{E(rec["title"])} · {E(missing)} No se envían grabaciones desde esta consola.</p>{f'<p class="notice">{E(error)}</p>' if error else ""}<div class="grid"><section class="panel"><h2>Preparar una prueba</h2><p>Usa el identificador del mismo original que ya existe en tu Studio SFI. El operador confirmará la huella antes de ejecutar.</p><form method="post" action="/studio/create"><input type="hidden" name="csrf" value="{nonce}"><input type="hidden" name="recording_id" value="{E(ident)}"><label>Objeto original de SFI Studio</label><input name="object_id" required><label>Qué quieres hacer</label><select name="mode">{opts}</select><label>Intención del artista</label><textarea name="intent" required maxlength="1000"></textarea><label>Qué conservar / qué evitar</label><textarea name="constraints" required maxlength="1000"></textarea><label>Tempo deseado (solo producción, opcional)</label><input name="bpm" type="number" min="60" max="200" step="0.1"><label>Tonalidad (solo producción, opcional; C major, A minor)</label><input name="key" maxlength="24"><button>Guardar propuesta privada</button></form><p>La ejecución se realiza por el operador autenticado, una solicitud cada vez, tras permiso explícito. Las restricciones de texto son para revisión humana, no instrucciones del motor.</p><h2>Contexto metodológico pendiente</h2><dl>{methods}</dl></section><section><h2>Propuestas y observaciones</h2>{"".join(requests) or "<p>No hay solicitudes aún.</p>"}</section></div>""")

def create_server(port=8766):
    import cgi, hmac, hashlib, shutil
    from http.cookies import SimpleCookie
    from identity import Identity,SESSION_SECONDS
    from vault import Vault,AUDIO_LIMIT
    identity=Identity(); login_nonce=secrets.token_urlsafe(32); csrf_key=secrets.token_bytes(32)
    bound=""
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
            self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; media-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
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
                elif route.path=="/studio":self.html(studio_page(h,p,csrf,params.get("id",[""])[0]))
                elif route.path in ("/lab","/lab/listening","/observatory"):
                    from lab_console import lab_page,listen_page,observatory_page
                    ident=params.get("id",[""])[0]
                    if route.path=="/lab":self.html(lab_page(h,p,csrf,ident))
                    elif route.path=="/lab/listening":self.html(listen_page(h,p,csrf,ident))
                    else:self.html(observatory_page(h,p,csrf))
                elif route.path=="/lab/audio":
                    from audio_lab import AudioLab
                    slot=params.get("slot",[""])[0]
                    row,path=AudioLab(h,p).listening_file(params.get("id",[""])[0],slot)
                    self.send_response(200);self.send_header("Content-Type","audio/wav")
                    self.send_header("Content-Disposition",f'inline; filename="{slot}.wav"')
                    self.send_header("Content-Length",str(row["bytes"]));self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.end_headers()
                    with path.open("rb") as f:shutil.copyfileobj(f,self.wfile)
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
            if self.path in ("/upload","/lab/upload"):
                if p.role not in ("producer","artist"):self.send_error(403);return
                try:
                    length=int(self.headers.get("Content-Length","0"))
                    if not 0<length<=AUDIO_LIMIT+65536 or not self.headers.get("Content-Type","").startswith("multipart/form-data;"):raise ValueError("Carga inválida.")
                    form=cgi.FieldStorage(fp=self.rfile,headers=self.headers,environ={"REQUEST_METHOD":"POST","CONTENT_TYPE":self.headers["Content-Type"],"CONTENT_LENGTH":str(length)},limit=length,keep_blank_values=True,max_num_fields=12)
                    if not secrets.compare_digest(str(form.getfirst("csrf","")),csrf):self.send_error(403);return
                    field=form["file"]
                    if isinstance(field,list) or field.file is None or not field.filename:raise ValueError("Archivo requerido.")
                    v=Vault(h,p);kind=form.getfirst("kind","")
                    if self.path=="/lab/upload":
                        from audio_lab import AudioLab
                        lab=AudioLab(h,p);ident=form.getfirst("recording_id","");project=form.getfirst("project_id","")
                        lab._active(human=True,producer=True)
                        if lab.get(project)["recording_id"]!=ident:raise ValueError("Proyecto ajeno a la grabación.")
                        lab._rights(ident)
                        obj=v.ingest(field.file,"original")
                        lab.register(project,form.getfirst("slot",""),obj["id"],form.getfirst("parent_slot",""),
                                     form.getfirst("prompt",""),int(form.getfirst("cost","")),form.getfirst("receipt_ref",""))
                        self.redirect("/lab?id="+ident);return
                    if kind=="original":v.record_original(form.getfirst("title",""),field.file)
                    elif kind=="agreement":v.ingest(field.file,"agreement")
                    else:raise ValueError("Clase de archivo inválida.")
                    self.redirect("/vault")
                except (ValueError,KeyError,PermissionError,OSError,TypeError) as exc:
                    if self.path=="/lab/upload":
                        from lab_console import lab_page
                        try:self.html(lab_page(h,p,csrf,form.getfirst("recording_id",""),str(exc)),400)
                        except (ValueError,PermissionError,UnboundLocalError):self.send_error(400)
                    else:self.html(vault_page(h,p,csrf,str(exc)),400)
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
            if self.path in ("/studio/create","/studio/listen"):
                from studio import Studio
                ident=data.get("recording_id","")
                try:
                    st=Studio(h,p)
                    if self.path=="/studio/create":
                        st.create(ident,data.get("object_id",""),data.get("mode",""),data.get("intent",""),data.get("constraints",""),float(data["bpm"]) if data.get("bpm") else None,data.get("key",""))
                    else:
                        request=st.get(data.get("request_id",""))
                        if request["recording_id"]!=ident:raise ValueError("La solicitud no pertenece a este expediente.")
                        st.listen(request["id"],data.get("assessment",""),data.get("choice",""),data.get("blind")=="yes")
                    self.redirect("/studio?id="+ident)
                except (ValueError,PermissionError):
                    try:self.html(studio_page(h,p,csrf,ident,"No se guardó la solicitud: comprueba el objeto, el permiso, la grabación y los parámetros."),400)
                    except (ValueError,PermissionError):self.send_error(404)
                return
            if self.path in ("/lab/create","/lab/start","/lab/review"):
                from audio_lab import AudioLab
                from lab_console import lab_page,listen_page
                ident=data.get("recording_id","")
                try:
                    lab=AudioLab(h,p)
                    if self.path=="/lab/create":
                        lab.create(ident,data.get("intent",""),data.get("constraints",""),int(data.get("budget","")),data.get("currency",""),data.get("provider",""),data.get("model",""),data.get("budget_ref",""))
                        self.redirect("/lab?id="+ident)
                    elif self.path=="/lab/start":
                        project=data.get("project_id","")
                        if lab.get(project)["recording_id"]!=ident:raise ValueError("Proyecto ajeno.")
                        lid=lab.start_listening(project);self.redirect("/lab/listening?id="+lid)
                    else:
                        lid=data.get("listen_id","")
                        lab.submit_listening(lid,data.get("choice",""),data.get("assessment",""),data.get("matched")=="yes")
                        self.redirect("/lab/listening?id="+lid)
                except (ValueError,PermissionError) as exc:
                    try:
                        self.html(listen_page(h,p,csrf,data.get("listen_id",""),str(exc)) if self.path=="/lab/review" else lab_page(h,p,csrf,ident,str(exc)),400)
                    except (ValueError,PermissionError):self.send_error(404)
                return
            if self.path in ("/observatory/create","/observatory/ingest","/observatory/review"):
                from observatory import Observatory
                from lab_console import observatory_page
                try:
                    o=Observatory(h,p)
                    if self.path=="/observatory/create":
                        for k in ("min_sample","min_coverage_pct","threshold_pp"):data[k]=int(data[k])
                        o.create(data)
                    elif self.path=="/observatory/ingest":
                        ident=data.pop("protocol_id")
                        for k in ("count","denominator","frame_size"):data[k]=int(data[k])
                        for k in ("platform_change","source_checked"):
                            if data[k] not in ("yes","no"):raise ValueError("Valor de control inválido.")
                            data[k]=data[k]=="yes"
                        support=data.pop("support")
                        o.ingest(ident,data,support)
                    else:o.review(data.get("protocol_id",""),data.get("confirm")=="yes")
                    self.redirect("/observatory")
                except (ValueError,PermissionError,KeyError) as exc:
                    try:self.html(observatory_page(h,p,csrf,str(exc)),400)
                    except (ValueError,PermissionError):self.send_error(403)
                return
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
    server=ThreadingHTTPServer(("127.0.0.1",port),H)
    bound="127.0.0.1:"+str(server.server_port)
    return server

def serve():
    with create_server() as server:
        print("S115 local: http://127.0.0.1:"+str(server.server_port),flush=True)
        server.serve_forever()
