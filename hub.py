"""S115's local operational register. No external side effects or inferred consent."""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

KINDS = ("prospect", "proposal", "calendar", "recording", "signal", "projection", "task")
PLATFORMS = ("instagram", "tiktok", "youtube", "facebook", "linkedin", "spotify", "other")
TOPICS = ("acoustic", "electronic", "independent_music", "short_video", "soundtrack", "live_music", "music_production", "other")
METHODS = ("FAD", "MIHM", "The Felt World", "WSV", "WorldSpect")
FIELDS = {
    "prospect": ("name", "sector", "source", "reason", "signal_type", "observed_date", "published_date", "deadline_date", "budget_declared", "ai_policy", "rights_constraint", "next_step", "origin_ref"),
    "proposal": ("prospect_id", "offer", "price", "currency", "next_step", "price_basis"),
    "calendar": ("platform", "scheduled_for", "material", "objective"),
    "recording": ("title", "sha256", "studio_object_ref", "agreement_ref", "master_claim", "training_consent_ref", "voice_consent_ref", "intake_sha256", "original_file_ref"),
    "signal": ("platform", "topic", "source", "period_start", "period_end", "count", "denominator", "collection_basis", "sample_method"),
    "projection": ("recording_id", "intent", "method", "hypothesis", "falsifier", "context_ref"),
    "task": ("title", "next_step", "due"),
}
OPTIONAL = {"proposal": {"price_basis"}, "prospect": {"signal_type","observed_date","published_date","deadline_date","budget_declared","ai_policy","rights_constraint","next_step","origin_ref"}, "recording": {"studio_object_ref", "agreement_ref", "training_consent_ref", "voice_consent_ref", "intake_sha256", "original_file_ref"}, "projection": {"context_ref"}}

def now():
    return datetime.now(timezone.utc).isoformat()

def require_text(value, key, maximum=2000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"Campo inválido: {key}")
    return value.strip()

def timestamp(value):
    d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError("Fecha requiere zona horaria explícita (ISO 8601).")
    return d.astimezone(timezone.utc).isoformat()

def source_url(value):
    p = urlsplit(value)
    if p.scheme != "https" or not p.hostname or p.username or p.password:
        raise ValueError("Fuente: URL HTTPS sin credenciales.")
    return value

def integer(val):
    if isinstance(val, bool) or not re.fullmatch(r"[0-9]{1,12}", str(val)):
        raise ValueError("El conteo debe ser entero no negativo.")
    return int(val)

class Hub:
    def __init__(self, db=None, account=None):
        self.account = require_text(account or os.environ.get("S115_ACCOUNT", "local-operator"), "account", 100)
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", self.account):
            raise ValueError("Identificador local de cuenta inválido.")
        self.path = Path(db or os.environ.get("S115_DB", "data/hub.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS records (
              id TEXT PRIMARY KEY, account TEXT NOT NULL, kind TEXT NOT NULL,
              created_at TEXT NOT NULL, payload TEXT NOT NULL, fingerprint TEXT NOT NULL,
              UNIQUE(account, kind, fingerprint)
            );
            CREATE INDEX IF NOT EXISTS records_account_kind ON records(account,kind,created_at);
            CREATE TABLE IF NOT EXISTS aggregate_candidates (
              signal_id TEXT PRIMARY KEY, reviewed_at TEXT NOT NULL, payload TEXT NOT NULL,
              FOREIGN KEY(signal_id) REFERENCES records(id)
            );
            """)
        if os.name == "posix":
            self.path.chmod(0o600)

    def connect(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c

    def get(self, record_id, kind=None):
        with self.connect() as c:
            row = c.execute("SELECT * FROM records WHERE id=? AND account=?", (record_id,self.account)).fetchone()
        if not row or (kind and row["kind"] != kind):
            raise ValueError("Registro no encontrado en esta cuenta.")
        return self.render(row)

    @staticmethod
    def render(row):
        return {"id": row["id"], "kind": row["kind"], "created_at": row["created_at"],
                "state": "DECLARED_DRAFT", "data": json.loads(row["payload"])}

    def list(self, kind=None, query="", limit=100):
        if kind and kind not in KINDS:
            raise ValueError("Categoría inválida.")
        limit = max(1, min(int(limit), 100))
        q = "SELECT * FROM records WHERE account=?"
        args = [self.account]
        if kind:
            q += " AND kind=?"; args.append(kind)
        if query:
            q += " AND instr(lower(payload), lower(?)) > 0"; args.append(query)
        q += " ORDER BY created_at DESC LIMIT ?"; args.append(limit)
        with self.connect() as c:
            return [self.render(r) for r in c.execute(q,args)]

    def add(self, kind, data):
        if kind not in KINDS or not isinstance(data, dict) or set(data)-set(FIELDS[kind]):
            raise ValueError("Tipo o campos no admitidos.")
        p = {}
        for key in FIELDS[kind]:
            v = data.get(key)
            if key in OPTIONAL.get(kind, set()) and not v:
                if kind not in ("prospect","proposal"): p[key] = ""
                continue
            if key in ("count","denominator","price"): p[key] = integer(v)
            else: p[key] = require_text(v,key)
        if "source" in p: source_url(p["source"])
        if "platform" in p and p["platform"] not in PLATFORMS: raise ValueError("Plataforma no admitida.")
        if kind == "prospect":
            from datetime import date
            if p.get("signal_type") and p["signal_type"] not in ("paid_request","partner_channel","catalog_channel","restricted","sfi_candidate"):
                raise ValueError("Clase de señal inválida.")
            if p.get("ai_policy") and p["ai_policy"] not in ("explicit_ai_context","human_only","review_required","unknown"):
                raise ValueError("Política IA inválida.")
            for field in ("observed_date","published_date","deadline_date"):
                if p.get(field):
                    try: p[field] = date.fromisoformat(p[field]).isoformat()
                    except ValueError: raise ValueError(f"Fecha inválida: {field}")
            if p.get("signal_type") and not p.get("observed_date"):
                raise ValueError("Fecha de observación requerida.")
        if kind == "proposal":
            target=self.get(p["prospect_id"], "prospect")["data"]
            if target.get("signal_type")=="restricted" or target.get("ai_policy")=="human_only":
                raise ValueError("Canal restringido: verificar y documentar catálogo humano compatible antes de proponer.")
            if p["currency"] not in ("MXN","USD","EUR"): raise ValueError("Divisa no admitida.")
            if p["price"] <= 0: raise ValueError("Precio debe ser positivo (unidades enteras).")
            if p.get("price_basis") and p["price_basis"] not in ("fixed","hourly"): raise ValueError("Unidad de cotización inválida.")
        if kind == "calendar": p["scheduled_for"] = timestamp(p["scheduled_for"])
        if kind == "task": p["due"] = timestamp(p["due"])
        if kind == "recording":
            if not re.fullmatch(r"[0-9a-fA-F]{64}",p["sha256"]): raise ValueError("SHA-256 inválido.")
            p["sha256"] = p["sha256"].lower()
            if p["intake_sha256"] and not re.fullmatch(r"[0-9a-f]{64}",p["intake_sha256"]): raise ValueError("Huella de ficha inválida.")
            if p["original_file_ref"] and not re.fullmatch(r"[0-9a-f-]{36}",p["original_file_ref"]): raise ValueError("Referencia de original inválida.")
            if p["master_claim"] not in ("unresolved","s115_claimed","artist_claimed","licensed"):
                raise ValueError("Titularidad declarada inválida.")
        if kind == "signal":
            if p["topic"] not in TOPICS: raise ValueError("Tema fuera de taxonomía inicial.")
            p["period_start"], p["period_end"] = timestamp(p["period_start"]), timestamp(p["period_end"])
            if p["period_end"] <= p["period_start"]: raise ValueError("Ventana inválida.")
            if p["denominator"] > 0 and p["count"] > p["denominator"]: raise ValueError("Numerador > denominador.")
            if p["collection_basis"] not in ("public_authorized", "account_authorized", "unknown"):
                raise ValueError("Base de recolección inválida.")
        if kind == "projection":
            self.get(p["recording_id"], "recording")
            if p["method"] not in METHODS: raise ValueError("Método no admitido.")
        body = json.dumps(p,ensure_ascii=False,sort_keys=True)
        fp = hashlib.sha256(body.encode()).hexdigest()
        with self.connect() as c:
            rid = str(uuid.uuid4())
            c.execute("INSERT OR IGNORE INTO records VALUES (?,?,?,?,?,?)", (rid,self.account,kind,now(),body,fp))
            row = c.execute("SELECT * FROM records WHERE account=? AND kind=? AND fingerprint=?",(self.account,kind,fp)).fetchone()
        return self.render(row)

    def import_intake(self, path):
        """Import the existing offline intake, preserving its source-document hash."""
        with open(path,"rb") as file:
            raw=file.read(256001)
        if len(raw)>256000: raise ValueError("Ficha demasiado grande.")
        obj=json.loads(raw)
        if not isinstance(obj,dict) or obj.get("schema") != "s115-recording-intake-draft-1":
            raise ValueError("Formato de ficha no admitido.")
        declared, recording = obj.get("declared"),obj.get("recording")
        if not isinstance(declared,dict) or not isinstance(recording,dict):
            raise ValueError("La ficha requiere grabación identificada.")
        # A selection or checkbox on this draft is not an executed legal grant.
        return self.add("recording", {
            "title":declared.get("title"),"sha256":recording.get("sha256"),
            "master_claim":"unresolved", "agreement_ref":declared.get("agreement",""),
            "training_consent_ref":declared.get("aiAgreement","") if declared.get("training") is True else "",
            "voice_consent_ref":declared.get("aiAgreement","") if declared.get("voiceclone") is True else "",
            "intake_sha256":hashlib.sha256(raw).hexdigest()
        })

    def training_check(self, recording_id):
        r = self.get(recording_id, "recording")["data"]
        return {"status": "BLOCKED", "reason": "No existe verificador jurídico ni consentimiento autenticado en esta versión.",
                "consent_reference_declared": bool(r["training_consent_ref"]), "voice_reference_declared": bool(r["voice_consent_ref"]),
                "master_claim": r["master_claim"], "export_enabled": False}

    def review_signal(self, signal_id, confirm=False):
        """Local human-only review. Never exposed as an MCP or HTTP mutation."""
        if not confirm: raise ValueError("Revisión humana explícita requerida.")
        r = self.get(signal_id,"signal")["data"]
        if r["collection_basis"] == "unknown" or r["denominator"] < 30 or r["count"] < 5 or r["denominator"]-r["count"] < 5:
            raise ValueError("No se comparte: uso no documentado o muestra/celdas demasiado pequeñas.")
        # No raw text, identity, source URL, account, contact or file references cross this boundary.
        payload = {k:r[k] for k in ("platform","topic","period_start","period_end","count","denominator","collection_basis")}
        payload["share_percent"] = round(100*r["count"]/r["denominator"],2)
        payload["meaning"] = "Proporción de la muestra declarada; no estimación de toda la sociedad."
        payload["status"] = "REVIEWED_AGGREGATE_CANDIDATE"
        with self.connect() as c:
            c.execute("INSERT OR IGNORE INTO aggregate_candidates VALUES (?,?,?)",(signal_id,now(),json.dumps(payload,ensure_ascii=False,sort_keys=True)))
        return payload

    def institutional_candidates(self):
        with self.connect() as c:
            rows = c.execute("SELECT reviewed_at,payload FROM aggregate_candidates ORDER BY reviewed_at DESC LIMIT 100").fetchall()
        return [{"reviewed_at":r["reviewed_at"],**json.loads(r["payload"])} for r in rows]

    def overview(self):
        with self.connect() as c:
            rows = c.execute("SELECT kind,count(*) AS n FROM records WHERE account=? GROUP BY kind",(self.account,)).fetchall()
        return {"account": self.account, "counts": {k: next((r["n"] for r in rows if r["kind"]==k),0) for k in KINDS},
                "institutional_candidates":len(self.institutional_candidates()),
                "execution": "LOCAL_DRAFTS_ONLY", "external_actions":False}

def main():
    ap=argparse.ArgumentParser(description="S115 local hub")
    ap.add_argument("command",choices=["console","mcp","overview","review-signal","import-intake","import-radar","import-sfi-radar","radar","provision-account","agent-session","suspend-account","studio-run"])
    ap.add_argument("--signal-id")
    ap.add_argument("--request-id")
    ap.add_argument("--intake-file")
    ap.add_argument("--radar-file")
    ap.add_argument("--account")
    ap.add_argument("--role",choices=["producer","artist","researcher","operator"])
    ap.add_argument("--session-file")
    ap.add_argument("--confirm-reviewed-privacy-and-source-rights",action="store_true")
    opt=ap.parse_args()
    if opt.command in ("provision-account","agent-session","suspend-account"):
        from identity import Identity
        from getpass import getpass
        if not opt.account:ap.error("--account requerido")
        auth=Identity()
        if opt.command=="suspend-account":
            auth.suspend(opt.account);print("Cuenta local suspendida; sesiones revocadas.")
        else:
            if opt.command=="provision-account" and not opt.role:ap.error("--role requerido")
            if opt.command=="agent-session" and not opt.session_file:ap.error("--session-file requerido")
            password=getpass("Contraseña local (no se muestra): ")
            if opt.command=="provision-account":
                if password!=getpass("Repítela: "):ap.error("Las contraseñas no coinciden.")
                auth.provision(opt.account,opt.role,password);print("Cuenta local creada.")
            else:print(auth.write_agent_session(opt.account,password,opt.session_file))
    elif opt.command=="studio-run":
        if not opt.account or not opt.request_id:ap.error("--account y --request-id requeridos")
        from studio_http import cli
        cli(opt.account,opt.request_id)
    elif opt.command=="console":
        from console import serve
        serve()
    elif opt.command=="mcp":
        from mcp_server import server
        server.run(transport="stdio")
    elif opt.command=="overview": print(json.dumps(Hub().overview(),ensure_ascii=False,indent=2))
    elif opt.command in ("import-radar","import-sfi-radar","radar"):
        from radar import import_batch, import_sfi_report, shortlist, load_json
        h=Hub()
        if opt.command=="radar": result=shortlist(h)
        else:
            if not opt.radar_file: ap.error("--radar-file requerido")
            payload=load_json(opt.radar_file)
            result=import_batch(h,payload) if opt.command=="import-radar" else import_sfi_report(h,payload)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    elif opt.command=="import-intake":
        if not opt.intake_file: ap.error("--intake-file requerido")
        print(json.dumps(Hub().import_intake(opt.intake_file),ensure_ascii=False,indent=2))
    else: print(json.dumps(Hub().review_signal(opt.signal_id,opt.confirm_reviewed_privacy_and_source_rights),ensure_ascii=False))

if __name__=="__main__": main()
