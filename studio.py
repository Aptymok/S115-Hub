"""O03: account-bound requests and evidence from the existing SFI Studio, not a DSP."""
import hashlib
import json
import math
import uuid
import re
from hub import now, require_text
from identity import require_active
from vault import Vault

MODES = ("OBSERVE", "ANALYZE", "VOICE_MUSICALIZE", "MASTER_ADJUST")
KEYS = {
    "duration_seconds":"Duración", "sample_rate_hz":"Frecuencia de muestreo",
    "channel_count":"Canales","bit_depth":"Profundidad de bits",
    "rms_dbfs":"Nivel RMS","peak_dbfs":"Pico","clipping_sample_count":"Muestras recortadas",
    "dynamic_range_db":"Rango dinámico","crest_factor_db":"Factor de cresta","headroom_db":"Margen",
    "integrated_lufs":"Sonoridad integrada","lufs_integrated":"Sonoridad integrada",
    "true_peak_dbtp":"Pico verdadero","loudness_range_lu":"Rango de sonoridad",
    "tempo_global_bpm":"Tempo estimado","tempo_confidence":"Confianza del tempo",
    "key_estimate":"Tonalidad estimada","key_confidence":"Confianza de tonalidad",
    "pitch_voiced_frame_ratio":"Proporción de cuadros sonoros","pitch_confidence":"Confianza de altura",
    "fundamental_frequency_hz":"Frecuencia fundamental estimada","tuning_offset_cents":"Desviación de afinación",
    "spectral_centroid_hz":"Centroide espectral","noise_floor_dbfs":"Piso de ruido estimado",
    "stereo_width":"Anchura estéreo","stereo_correlation":"Correlación estéreo",
}
METHOD_LIMITS = {
    "FAD":"El MCP Studio no ejecuta ni devuelve el recibo del contraste estructural FAD en este flujo.",
    "MIHM":"El extractor canónico MIHM no se invoca desde studio_analyze.",
    "The Felt World":"Requiere observación perceptual situada y revisión del artista; no inferida de métricas.",
    "WSV / WorldSpect":"Requiere fuentes culturales, muestra, ventana temporal y comparación; no observado.",
}
def row(x): return x if isinstance(x,dict) else {}
def ident(x):
    try: return str(uuid.UUID(x)) if str(uuid.UUID(x))==x else None
    except (TypeError,ValueError,AttributeError): return None
def sha(x): return isinstance(x,str) and bool(re.fullmatch("[0-9a-f]{64}",x))
def canonical(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":"))
def digest(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def finite(x):
    try:return type(x) in (int,float) and math.isfinite(x)
    except OverflowError:return False

class MutationAlreadyRequested(ValueError):
    """A competing operator already reserved this mutation."""

def budget_approval(value):
    if not isinstance(value,dict) or set(value)!={"max_minor","estimated_minor","currency","approval_ref"}:
        raise PermissionError("Presupuesto y referencia explícitos requeridos.")
    if any(type(value[k]) is not int or not 0<=value[k]<=10**10 for k in ("max_minor","estimated_minor")):
        raise ValueError("Presupuesto en unidades menores enteras.")
    if value["estimated_minor"]>value["max_minor"] or value["currency"] not in ("MXN","USD","EUR"):
        raise PermissionError("Estimación superior al presupuesto o divisa inválida.")
    return {**value,"approval_ref":require_text(value["approval_ref"],"referencia de autorización",250),
            "cost_status":"HUMAN_ESTIMATE_NOT_VERIFIED","remote_cap_enforced":False}

def verify_object(payload, object_id, expected_hash=None, owner=None):
    obj=row(payload.get("object")); meta=row(obj.get("metadata")); hyg=row(meta.get("hygiene"))
    identity=row(hyg.get("contentIdentity"))
    if payload.get("ok") is not True or obj.get("id")!=object_id or not ident(obj.get("owner_id")):
        raise ValueError("Studio no confirmó el objeto propietario exacto.")
    if owner is not None and obj["owner_id"]!=owner:raise ValueError("El propietario remoto cambió.")
    if obj.get("object_type")!="audio" and not str(obj.get("mime_type","")).startswith("audio/"):
        raise ValueError("El objeto no es audio.")
    fingerprint=identity.get("hash")
    if identity.get("state")!="VERIFIED_HASH" or identity.get("algorithm")!="sha256" or not sha(fingerprint) or (expected_hash and expected_hash!=fingerprint):
        raise ValueError("No coincide la identidad SHA-256 del original de Studio.")
    if hyg.get("binaryRetrievable") is not True or obj.get("status")=="archived":
        raise ValueError("Studio no declara material original disponible y activo.")
    return obj, fingerprint

def project_features(payload, object_id, expected_hash, owner):
    # Never ingest the raw payload, transcript, voice embeddings, signed URLs, owner identifier or title.
    obj, fingerprint=verify_object(payload,object_id,expected_hash,owner)
    engine=row(row(obj.get("metadata")).get("studioAudioEngine"))
    attempt=engine.get("idempotencyKey")
    if not isinstance(attempt,str) or not attempt or len(attempt)>500:raise ValueError("Sin identidad de ejecución del análisis persistido.")
    analysis_status=str(engine.get("status","")).upper()
    if analysis_status not in ("COMPLETE","DEGRADED"):raise ValueError("El análisis no está disponible en estado completo o degradado.")
    if engine.get("checksumSha256") and engine.get("checksumSha256")!=fingerprint:raise ValueError("La metadata del motor no corresponde a la huella.")
    values={}
    for item in payload.get("features",[]):
        f=row(item); p=row(f.get("payload")); k=f.get("feature_key")
        if k not in KEYS or f.get("object_id")!=object_id or p.get("checksumSha256")!=fingerprint or p.get("idempotencyKey")!=attempt:continue
        if not ident(f.get("id")):continue
        value=f.get("numeric_value")
        if not finite(value):
            value=f.get("text_value")
            if k!="key_estimate" or not isinstance(value,str) or not re.fullmatch(r"[A-G][#b♯♭]?(?:[ -]?(?:major|minor|Major|Minor|maj|min))?",value):continue
        unit=f.get("unit")
        if unit not in ("","dB","dBFS","dBTP","LUFS","LU","Hz","BPM","seconds","s","channels","bits","samples","ratio","%","cents","bpm","hz","dbfs","dbtp","lufs","lu","unitless","count"):unit=""
        entry={"feature":k,"value":value,"unit":unit,"feature_ref":f["id"],"confidence":f.get("confidence") if finite(f.get("confidence")) else None}
        if k in values and values[k]!=entry:raise ValueError("Filas ambiguas para la misma ejecución; no se combinan.")
        values[k]=entry
    if not values:raise ValueError("Sin métricas admitidas y vinculadas a esta ejecución.")
    return {"object_ref":object_id,"sha256":fingerprint,"attempt":attempt,"engine_version":str(engine.get("engineVersion","UNKNOWN"))[:100],
            "analysis_status":analysis_status,"observed_at":now(),"metrics":sorted(values.values(),key=lambda x:x["feature"]),"source":"SFI Studio / studio_features",
            "meaning":"Respuesta de lectura de registros de Studio, no medición independiente ni evaluación perceptual."}

def compare(before,after):
    a={r["feature"]:r for r in before["metrics"]}; b={r["feature"]:r for r in after["metrics"]}
    return [{"feature":k,"unit":v["unit"],"before":v["value"],"after":b[k]["value"],"delta":round(b[k]["value"]-v["value"],6)}
            for k,v in a.items() if k in b and finite(v["value"]) and finite(b[k]["value"]) and v["unit"]==b[k]["unit"]]

def suggestions(snapshot):
    m={r["feature"]:r["value"] for r in snapshot["metrics"]}
    out=[]
    if m.get("clipping_sample_count",0)>0:out.append("Hay muestras marcadas como recortadas. Escuchar el original para distinguir saturación intencional de un problema y, si procede, probar una versión reversible.")
    if "tempo_global_bpm" in m:out.append("Usar el tempo estimado como punto de partida; comprobar a oído pulso, fraseo y silencios antes de cuantizar.")
    if "key_estimate" in m:out.append("La tonalidad es una estimación, no una orden de corregir alturas o cambiar la interpretación.")
    out.append("Comparar a volumen igualado la versión original y la propuesta, sin identificar cuál es cuál; preguntar cuál preserva mejor la intención declarada.")
    return out

class Studio:
    def __init__(self,hub,principal):
        if principal.account!=hub.account or principal.role not in ("producer","artist"):raise PermissionError("Expediente de audio privado.")
        self.h,self.p=hub,principal; self.v=Vault(hub,principal)
        with hub.connect() as c:
            c.executescript("""CREATE TABLE IF NOT EXISTS studio_requests (
              id TEXT PRIMARY KEY, account TEXT NOT NULL, recording_id TEXT NOT NULL REFERENCES records(id),
              created_at TEXT NOT NULL, spec TEXT NOT NULL);
              CREATE INDEX IF NOT EXISTS studio_requests_account ON studio_requests(account,created_at);
              CREATE TABLE IF NOT EXISTS studio_request_events (
              id TEXT PRIMARY KEY, request_id TEXT NOT NULL REFERENCES studio_requests(id), created_at TEXT NOT NULL,
              kind TEXT NOT NULL, payload TEXT NOT NULL);
              CREATE INDEX IF NOT EXISTS studio_request_events_request ON studio_request_events(request_id,created_at);
            """)
    def _active(self):
        require_active(self.h,self.p,("producer","artist"))
    def create(self,recording_id,object_id,mode,intent,constraints,bpm=None,key=""):
        self._active()
        rec=self.v.recording(recording_id)
        if not self.v.status(recording_id)["original_integrity_verified"]:raise ValueError("Se requiere original privado con huella comprobada.")
        if not ident(object_id) or mode not in MODES:raise ValueError("Objeto SFI o modo inválido.")
        if mode not in ("VOICE_MUSICALIZE","MASTER_ADJUST") and (bpm is not None or key):raise ValueError("Parámetros solo para propuesta de producción.")
        if bpm is not None and (not finite(bpm) or not 60<=bpm<=200):raise ValueError("Tempo entre 60 y 200 BPM.")
        if key and not re.fullmatch(r"[A-G][#b]?(?:[ -]?(?:major|minor|maj|min))?",key):raise ValueError("Tonalidad musical no admitida.")
        data={"object_id":object_id,"original_sha256":rec["sha256"],"mode":mode,"intent":require_text(intent,"intención",1000),
              "constraints":require_text(constraints,"conservar / evitar",1000),"bpm":bpm,"key":key,
              "cost_policy":"Sin gasto o ejecución automática; aprobación separada de capacidad y presupuesto.",
              "methods":METHOD_LIMITS,"training":False,"voice_cloning":False,"publishing":False}
        req=str(uuid.uuid4())
        with self.h.connect() as c:c.execute("INSERT INTO studio_requests VALUES (?,?,?,?,?)",(req,self.h.account,recording_id,now(),canonical(data)))
        return self.get(req)
    def get(self,req):
        self._active()
        with self.h.connect() as c:
            r=c.execute("SELECT id,recording_id,created_at,spec FROM studio_requests WHERE id=? AND account=?",(req,self.h.account)).fetchone()
            if not r:raise ValueError("Solicitud no encontrada en esta cuenta.")
            events=[{"id":e["id"],"at":e["created_at"],"kind":e["kind"],"data":json.loads(e["payload"])} for e in c.execute("SELECT * FROM studio_request_events WHERE request_id=? ORDER BY rowid",(req,))]
        state=events[-1]["kind"] if events else "DRAFT"
        if any(e["kind"]=="MUTATION_REQUESTED" for e in events):
            decisive=[e["kind"] for e in events if e["kind"] in ("MUTATION_REQUESTED","OUTPUT_REFERENCE_REPORTED","RECONCILIATION_REQUIRED","OBSERVATION_READBACK","TECHNICAL_READBACK","HUMAN_LISTENING_DECLARED")]
            state=decisive[-1]
        return {"id":r["id"],"recording_id":r["recording_id"],"created_at":r["created_at"],"spec":json.loads(r["spec"]),"events":events,"state":state}
    def list(self,recording_id):
        self._active()
        self.v.recording(recording_id)
        with self.h.connect() as c: ids=[r["id"] for r in c.execute("SELECT id FROM studio_requests WHERE account=? AND recording_id=? ORDER BY created_at DESC LIMIT 50",(self.h.account,recording_id))]
        return [self.get(i) for i in ids]
    def _event(self,req,kind,payload,once=False):
        with self.h.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if not c.execute("SELECT 1 FROM studio_requests WHERE id=? AND account=?",(req,self.h.account)).fetchone():raise ValueError("Solicitud no encontrada.")
            if once and c.execute("SELECT 1 FROM studio_request_events WHERE request_id=? AND kind=?",(req,kind)).fetchone():raise MutationAlreadyRequested("Ya se intentó esta operación. No se repite automáticamente.")
            c.execute("INSERT INTO studio_request_events VALUES (?,?,?,?,?)",(str(uuid.uuid4()),req,now(),kind,canonical(payload)))
    def _gate(self,r,production=False):
        self._active()
        if self.p.role!="producer" or self.p.scope!="browser":raise PermissionError("Solo productor con sesión humana vigente realiza la operación.")
        s=self.v.status(r["recording_id"])
        if not s["original_integrity_verified"] or s["purpose_status"].get("studio_analysis")!="LOCAL_ANALYSIS_REVIEWED":
            raise PermissionError("Se necesita permiso de análisis Studio revisado y original íntegro.")
        if production and s["purpose_status"]["production"]!="LOCAL_PRODUCTION_REVIEWED":
            raise PermissionError("Se requiere revisión vigente del permiso de producción.")
    def _authority_refs(self,r,production):
        purposes=("studio_analysis","production") if production else ("studio_analysis",)
        events=self.v.history(r["recording_id"]);refs={}
        for e in events:
            if e["purpose"] in purposes and e["purpose"] not in refs:refs[e["purpose"]]=e["id"]
        return refs
    def run(self,req,client,allow_run=False,allow_production=False,budget=None):
        """Human CLI only. Never export local bytes; only select already-owned Studio objects."""
        r=self.get(req); s=r["spec"]; mode=s["mode"]; producing=mode in ("VOICE_MUSICALIZE","MASTER_ADJUST")
        self._gate(r,producing)
        if mode!="OBSERVE" and allow_run is not True:raise PermissionError("La ejecución no ha sido aprobada por el operador.")
        if producing and allow_production is not True:raise PermissionError("Producción no aprobada; requiere revisión de presupuesto y condiciones.")
        if any(e["kind"]=="MUTATION_REQUESTED" for e in r["events"]):raise ValueError("Solicitud enviada previamente; reconciliar en Studio antes de nueva producción o análisis.")
        approved=budget_approval(budget) if mode!="OBSERVE" else None
        started=False; acknowledged_attempt=None
        try:
            source,_=verify_object(client.call("studio_inspect",{"objectId":s["object_id"]}),s["object_id"],s["original_sha256"])
            owner=source["owner_id"]
            if mode=="ANALYZE":
                self._gate(r)
                self._event(req,"MUTATION_REQUESTED",{"operation":"studio_analyze","object_id":s["object_id"],"force":False,"budget":approved,"local_authority_refs":self._authority_refs(r,False)},once=True);started=True
                response=client.call("studio_analyze",{"objectId":s["object_id"],"force":False})
                rr=row(response.get("result"))
                if rr.get("objectId")!=s["object_id"] or rr.get("checksumSha256")!=s["original_sha256"] or rr.get("ok") is not True:raise ValueError("Respuesta de análisis no coincide.")
                acknowledged_attempt=rr.get("idempotencyKey")
            before=project_features(client.call("studio_features",{"objectId":s["object_id"]}),s["object_id"],s["original_sha256"],owner)
            if acknowledged_attempt is not None and acknowledged_attempt!=before["attempt"]:
                raise ValueError("El análisis leído no corresponde al intento reconocido.")
            self._gate(r,producing)
            self._event(req,"SOURCE_READBACK",{"snapshot":before,"digest":digest(before),"suggestions":suggestions(before),
                "analysis_ack_correlated": (acknowledged_attempt is not None) if mode=="ANALYZE" else None})
            if producing:
                if before["analysis_status"]!="COMPLETE":raise ValueError("No se produce desde un análisis de referencia degradado.")
                # The CLI obtains explicit per-job attestation. Reviewed documents alone never imply execution authority.
                params={"objectId":s["object_id"],"mode":mode,"force":False,
                  "productionAuthorization":{"authorizedForProduction":True,"basis":"session_specific_permission",
                    "note":"Human operator confirmed this bounded session; no transfer of rights or permission for training."}}
                if s["bpm"] is not None:params["bpm"]=s["bpm"]
                if s["key"]:params["key"]=s["key"]
                self._gate(r,True)
                self._event(req,"MUTATION_REQUESTED",{"operation":"studio_produce","object_id":s["object_id"],"mode":mode,"bpm":s["bpm"],"key":s["key"],"budget":approved,"local_authority_refs":self._authority_refs(r,True)},once=True);started=True
                result=row(client.call("studio_produce",params).get("result")); output=result.get("resultObjectId")
                if (not ident(output) or output==s["object_id"] or result.get("sourceObjectId")!=s["object_id"]
                     or result.get("mode")!=mode or result.get("canonicalPromotion") is not False
                     or row(result.get("authorization")).get("rightsTransfer") is not False):raise ValueError("Respuesta de producción no reconciliada.")
                self._event(req,"OUTPUT_REFERENCE_REPORTED",{"output_ref":output,"source_ref":s["object_id"]})
                material=client.call("studio_inspect",{"objectId":output})
                obj,outsha=verify_object(material,output,owner=owner)
                lineage=row(row(obj.get("metadata")).get("materialProduction"))
                if lineage.get("sourceObjectId")!=s["object_id"] or lineage.get("mode")!=mode or lineage.get("rightsTransfer") is not False or lineage.get("canonicalPromotion") is not False:
                    raise ValueError("La versión persistida no confirma linaje y límites.")
                after=project_features(client.call("studio_features",{"objectId":output}),output,outsha,owner)
                # Confirm the remote source still has the same identity after the operation.
                verify_object(client.call("studio_inspect",{"objectId":s["object_id"]}),s["object_id"],s["original_sha256"],owner)
                self._gate(r,True)
                self._event(req,"TECHNICAL_READBACK",{"snapshot":after,"digest":digest(after),"comparison":compare(before,after),
                    "source_sha256":s["original_sha256"],"output_sha256":outsha,"same_content":outsha==s["original_sha256"],
                    "artist_review":"PENDING","cultural_result":"NOT_OBSERVED","training":False,"rights_transfer":False})
            else:self._event(req,"OBSERVATION_READBACK",{"source_ref":s["object_id"],"artist_review":"PENDING","cultural_result":"NOT_OBSERVED"})
        except MutationAlreadyRequested:
            raise
        except Exception as e:
            # Never persist exceptions, tokens, raw content, upstream private fields or signed URLs.
            self._event(req,"RECONCILIATION_REQUIRED" if started else "BLOCKED",{"reason":type(e).__name__,"retry_external_mutation":False,
                "note":"No afirmar éxito. Consultar Studio con el titular; no repetir una mutación enviada."})
            raise
        return self.get(req)
    def listen(self,req,assessment,choice,blind):
        require_active(self.h,self.p,("producer","artist"),"browser");r=self.get(req)
        if not any(e["kind"]=="TECHNICAL_READBACK" for e in r["events"]):raise ValueError("Primero se requiere readback de una versión producida.")
        if choice not in ("original","variant","no_preference"):raise ValueError("Elección no admitida.")
        if not isinstance(blind,bool):raise ValueError("Declarar si se ocultó la identidad de las versiones.")
        self._event(req,"HUMAN_LISTENING_DECLARED",{"assessment":require_text(assessment,"observación de escucha",2000),
             "choice":choice,"blind_declared":blind,"meaning":"Declaración humana guardada, no audiencia observada ni validación experimental."})
        return self.get(req)
