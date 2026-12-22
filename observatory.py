"""O04: preregistered, bounded comparisons of aggregate observations, entirely local.
No source scraping, no external writer, no individual records or canonical SFI methods.
"""
import hashlib
import json
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit
from hub import PLATFORMS, TOPICS, now, require_text, timestamp
from identity import require_active
from studio import canonical, digest

BASES = ("public_authorized","licensed","account_authorized")
MIN_SAMPLE = 30
MIN_CELL = 5


def utc_now():
    return datetime.now(timezone.utc)


def date_time(value):
    if not isinstance(value,str):
        raise ValueError("Fecha ISO con zona requerida.")
    return datetime.fromisoformat(timestamp(value))


def integer(value, name, lo=0, hi=10**9):
    if type(value) is not int or not lo<=value<=hi:
        raise ValueError("Entero inválido: "+name)
    return value


def source_url(value):
    value=require_text(value,"fuente",1000)
    p=urlsplit(value)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.query or p.fragment:
        raise ValueError("Fuente HTTPS sin credenciales, query ni fragmento.")
    return value


def strict_dict(value, fields):
    if not isinstance(value,dict) or set(value)!=set(fields):
        raise ValueError("Campos requeridos o desconocidos.")
    return value


def compare(plan, samples):
    """Descriptive difference vs baseline persistence. Neither causal nor population inference."""
    blockers=[]
    if set(samples)!={"baseline","target"}:
        return {"status":"ABSTAIN","reasons":["MISSING_WINDOW"],"baseline_percent":None,"target_percent":None}
    a,b=samples["baseline"],samples["target"]
    for label,x in (("baseline",a),("target",b)):
        if x["denominator"]==0:
            blockers.append(label+":UNKNOWN_DENOMINATOR")
        elif x["denominator"]<plan["min_sample"]:
            blockers.append(label+":SMALL_SAMPLE")
        if x["frame_size"]==0 or x["denominator"]*100<x["frame_size"]*plan["min_coverage_pct"]:
            blockers.append(label+":LOW_OR_UNKNOWN_COVERAGE")
        if x["definition_version"]!=plan["definition_version"]:
            blockers.append(label+":DEFINITION_CHANGED")
        if x["platform_change"]:
            blockers.append(label+":PLATFORM_CHANGE")
        if not x["source_checked"]:
            blockers.append(label+":SOURCE_NOT_REVIEWED")
    if blockers:
        return {"status":"ABSTAIN","reasons":blockers,"baseline_percent":None,"target_percent":None,
                "meaning":"Sin proporción comparable; no se sustituye con predicción."}
    p0=100*a["count"]/a["denominator"];p1=100*b["count"]/b["denominator"];delta=p1-p0
    # Use integer cross multiplication for threshold boundaries, not rounded percentages.
    num=100*(b["count"]*a["denominator"]-a["count"]*b["denominator"])
    den=a["denominator"]*b["denominator"]
    directional=num if plan["direction"]=="increase" else -num
    hit=directional>=plan["threshold_pp"]*den
    return {"status":"THRESHOLD_MET" if hit else "THRESHOLD_NOT_MET","reasons":[],
            "baseline_percent":round(p0,4),"target_percent":round(p1,4),
            "naive_forecast_percent":round(p0,4),"difference_pp":round(delta,4),
            "absolute_naive_error_pp":round(abs(delta),4),
            "baseline_coverage_percent":round(100*a["denominator"]/a["frame_size"],2),
            "target_coverage_percent":round(100*b["denominator"]/b["frame_size"],2),
            "meaning":"Contraste descriptivo de muestras declaradas; no causalidad, significancia ni extrapolación."}


PLAN_FIELDS=("platform","topic","source","basis","rights_ref","unit","method","definition_version",
             "baseline_start","baseline_end","target_start","target_end","min_sample","min_coverage_pct",
             "direction","threshold_pp","hypothesis","falsifier","limitations")
SUPPORT_FIELDS=("source","period_start","period_end","count","denominator","frame_size","definition_version")
SAMPLE_FIELDS=("window","source","observed_at","period_start","period_end","count","denominator","frame_size",
               "definition_version","platform_change","evidence_sha256","evidence_ref","source_checked")


class Observatory:
    def __init__(self, hub, principal):
        self.h,self.p=hub,principal;self._active()
        with hub.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS observatory_protocols (
              id TEXT PRIMARY KEY,account TEXT NOT NULL,created_at TEXT NOT NULL,payload TEXT NOT NULL,digest TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS observatory_samples (
              protocol_id TEXT NOT NULL REFERENCES observatory_protocols(id),window TEXT NOT NULL,
              created_at TEXT NOT NULL,payload TEXT NOT NULL,digest TEXT NOT NULL,
              PRIMARY KEY(protocol_id,window));
            CREATE TABLE IF NOT EXISTS observatory_support (
              protocol_id TEXT NOT NULL,window TEXT NOT NULL,body BLOB NOT NULL,
              PRIMARY KEY(protocol_id,window),
              FOREIGN KEY(protocol_id,window) REFERENCES observatory_samples(protocol_id,window));
            CREATE TABLE IF NOT EXISTS observatory_reviews (
              protocol_id TEXT PRIMARY KEY REFERENCES observatory_protocols(id),created_at TEXT NOT NULL,
              payload TEXT NOT NULL,digest TEXT NOT NULL);
            """)

    def _active(self,human=False):
        require_active(self.h,self.p,("producer","researcher"),"browser" if human else None)

    def _get(self,c,ident):
        r=c.execute("SELECT * FROM observatory_protocols WHERE id=? AND account=?",(ident,self.h.account)).fetchone()
        if not r:raise ValueError("Protocolo no encontrado.")
        p=json.loads(r["payload"])
        if digest(p)!=r["digest"]:raise ValueError("Integridad de protocolo inválida.")
        return r,p

    def create(self,plan):
        self._active(human=True)
        strict_dict(plan,PLAN_FIELDS)
        p=dict(plan)
        if p["platform"] not in PLATFORMS or p["topic"] not in TOPICS or p["basis"] not in BASES:
            raise ValueError("Plataforma, tema o base de uso inválidos.")
        p["source"]=source_url(p["source"])
        for k in ("rights_ref","unit","method","definition_version","hypothesis","falsifier","limitations"):
            p[k]=require_text(p[k],k,1000)
        for k in ("baseline_start","baseline_end","target_start","target_end"):
            p[k]=date_time(p[k]).isoformat()
        bs,be,ts,te=[date_time(p[k]) for k in ("baseline_start","baseline_end","target_start","target_end")]
        registered=utc_now()
        if not bs<be<=ts<te or be-bs!=te-ts or ts<=registered:
            raise ValueError("Ventanas disjuntas de igual duración; objetivo posterior al prerregistro.")
        integer(p["min_sample"],"tamaño mínimo",MIN_SAMPLE)
        integer(p["min_coverage_pct"],"cobertura mínima",1,100)
        integer(p["threshold_pp"],"umbral pp",1,100)
        if p["direction"] not in ("increase","decrease"):raise ValueError("Dirección inválida.")
        ident=str(uuid.uuid4())
        with self.h.connect() as c:
            c.execute("INSERT INTO observatory_protocols VALUES (?,?,?,?,?)",(ident,self.h.account,registered.isoformat(),canonical(p),digest(p)))
        return self.get(ident)

    def list(self):
        self._active()
        with self.h.connect() as c:
            ids=[r[0] for r in c.execute("SELECT id FROM observatory_protocols WHERE account=? ORDER BY created_at DESC",(self.h.account,))]
        return [self.get(x) for x in ids]

    def ingest(self,ident,sample,support):
        self._active(human=True); strict_dict(sample,SAMPLE_FIELDS)
        x=dict(sample)
        if x["window"] not in ("baseline","target"):raise ValueError("Ventana inválida.")
        for k in ("period_start","period_end","observed_at"):x[k]=date_time(x[k]).isoformat()
        for k in ("count","denominator","frame_size"):integer(x[k],k)
        if x["count"]>x["denominator"] or (x["frame_size"] and x["denominator"]>x["frame_size"]):
            raise ValueError("Conteos incompatibles.")
        if type(x["platform_change"]) is not bool or type(x["source_checked"]) is not bool:
            raise ValueError("Declaraciones de control no booleanas.")
        import re
        if not isinstance(x["evidence_sha256"],str) or not re.fullmatch("[0-9a-f]{64}",x["evidence_sha256"]):
            raise ValueError("Se requiere huella SHA-256 de evidencia agregada privada.")
        x["source"]=source_url(x["source"])
        x["definition_version"]=require_text(x["definition_version"],"definición",100)
        x["evidence_ref"]=require_text(x["evidence_ref"],"referencia privada de evidencia",250)
        if isinstance(support,str):support=support.encode("utf-8")
        if not isinstance(support,bytes) or not 1<=len(support)<=16000:
            raise ValueError("Soporte agregado JSON requerido (máximo 16 KB).")
        if hashlib.sha256(support).hexdigest()!=x["evidence_sha256"]:
            raise ValueError("La huella del soporte no coincide.")
        try:document=json.loads(support)
        except (ValueError,UnicodeError):raise ValueError("Soporte agregado JSON inválido.") from None
        strict_dict(document,SUPPORT_FIELDS)
        for k in ("period_start","period_end"):document[k]=date_time(document[k]).isoformat()
        for k in ("count","denominator","frame_size"):integer(document[k],k)
        if document!={k:x[k] for k in SUPPORT_FIELDS}:
            raise ValueError("El soporte no coincide con fuente, ventana, definición o conteos.")
        with self.h.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            r,p=self._get(c,ident)
            if x["source"]!=p["source"] or x["period_start"]!=p[x["window"]+"_start"] or x["period_end"]!=p[x["window"]+"_end"]:
                raise ValueError("Fuente o ventana no corresponde al protocolo.")
            if not date_time(x["period_end"])<=date_time(x["observed_at"])<=utc_now():
                raise ValueError("La observación debe ser posterior al cierre, nunca futura.")
            old=c.execute("SELECT digest FROM observatory_samples WHERE protocol_id=? AND window=?",(ident,x["window"])).fetchone()
            if old and old["digest"]!=digest(x):
                raise ValueError("Observación congelada; no sustituir evidencia a posteriori.")
            if not old:
                c.execute("INSERT INTO observatory_samples VALUES (?,?,?,?,?)",(ident,x["window"],now(),canonical(x),digest(x)))
                c.execute("INSERT INTO observatory_support VALUES (?,?,?)",(ident,x["window"],support))
        return self.get(ident)

    def _samples(self,c,ident):
        samples={}
        for row in c.execute("SELECT * FROM observatory_samples WHERE protocol_id=?",(ident,)):
            x=json.loads(row["payload"])
            if digest(x)!=row["digest"]:raise ValueError("Integridad de observación inválida.")
            support=c.execute("SELECT body FROM observatory_support WHERE protocol_id=? AND window=?",(ident,row["window"])).fetchone()
            if not support or hashlib.sha256(support["body"]).hexdigest()!=x["evidence_sha256"]:
                raise ValueError("Integridad del soporte agregado inválida.")
            samples[row["window"]]=x
        return samples

    def get(self,ident):
        self._active()
        with self.h.connect() as c:
            r,p=self._get(c,ident);samples=self._samples(c,ident)
            review=c.execute("SELECT * FROM observatory_reviews WHERE protocol_id=?",(ident,)).fetchone()
            candidate=json.loads(review["payload"]) if review else None
            if review and digest(candidate)!=review["digest"]:raise ValueError("Integridad de revisión inválida.")
        return {"id":ident,"preregistered_at":r["created_at"],"protocol_sha256":r["digest"],"protocol":p,
                "samples":samples,"comparison":compare(p,samples),"candidate":candidate,
                "source_verification":"SUPPORT_HASH_VERIFIED_SOURCE_HUMAN_DECLARED","sfi_writer":"NOT_INVOKED","external_execution":False}

    def review(self,ident,confirmed):
        """Human approves a minimized packet for possible later writer; never sends it."""
        self._active(human=True)
        if confirmed is not True:raise PermissionError("Revisión humana de derechos, fuente y reidentificación requerida.")
        with self.h.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            r,p=self._get(c,ident);samples=self._samples(c,ident); result=compare(p,samples)
            if result["status"]=="ABSTAIN" or p["basis"] not in ("public_authorized","licensed"):
                raise PermissionError("No hay comparación compartible o base de uso institucional.")
            if any(x["count"]<MIN_CELL or x["denominator"]-x["count"]<MIN_CELL for x in samples.values()):
                raise PermissionError("Celdas pequeñas; no se crea candidato.")
            packet={"schema":"s115-observatory-candidate-v1","status":"REVIEWED_LOCAL_CANDIDATE",
                    "platform":p["platform"],"topic":p["topic"],"basis":p["basis"],
                    "windows":{k:{field:x[field] for field in ("period_start","period_end","count","denominator","frame_size")} for k,x in samples.items()},
                    "comparison":result,"baseline_method":"naive_persistence","direction":p["direction"],"threshold_pp":p["threshold_pp"],"transfer":"NOT_SENT","training":False,
                    "meaning":"Agregados revisados localmente; no evidencia institucional canonizada."}
            c.execute("INSERT OR IGNORE INTO observatory_reviews VALUES (?,?,?,?)",(ident,now(),canonical(packet),digest(packet)))
        return self.get(ident)["candidate"]
