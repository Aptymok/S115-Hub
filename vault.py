"""Local account-bound immutable originals and evidence. Never serves a public URL."""
import hashlib
import os
import stat
import tempfile
import uuid
import wave
from pathlib import Path
from hub import Hub, now, require_text

AUDIO_LIMIT=150*1024*1024
DOC_LIMIT=10*1024*1024
PURPOSES=("studio_analysis","production","distribution","institutional_research","training","voice_synthesis","master_ownership")
AUDIO_ROLES={"producer","artist"}

def sha_file(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

class Vault:
    def __init__(self, hub, principal):
        if principal.account!=hub.account:raise PermissionError("Cuenta de sesión distinta.")
        self.hub,self.principal=hub,principal
        self.root=hub.path.parent/("vault-"+hub.path.stem)
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        if self.root.is_symlink() or not self.root.is_dir():raise PermissionError("Directorio privado inválido.")
        if os.name=="posix" and (self.root.stat().st_mode & 0o077):raise PermissionError("El directorio de originales requiere permisos 0700.")
        with hub.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS vault_objects (
              id TEXT PRIMARY KEY, account TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('original','agreement')),
              sha256 TEXT NOT NULL, bytes INTEGER NOT NULL, media_type TEXT NOT NULL, created_at TEXT NOT NULL,
              UNIQUE(account,kind,sha256)
            );
            CREATE INDEX IF NOT EXISTS vault_owner ON vault_objects(account,kind);
            CREATE TABLE IF NOT EXISTS rights_events (
              id TEXT PRIMARY KEY, account TEXT NOT NULL, recording_id TEXT NOT NULL REFERENCES records(id),
              purpose TEXT NOT NULL, action TEXT NOT NULL, evidence_id TEXT REFERENCES vault_objects(id),
              scope TEXT NOT NULL, until_date TEXT, actor TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS rights_owner_rec ON rights_events(account,recording_id,purpose,created_at);
            """)

    def _audio_role(self):
        if self.principal.role not in AUDIO_ROLES:raise PermissionError("Rol sin acceso a originales o expedientes.")

    def list(self):
        self._audio_role()
        with self.hub.connect() as c:
            return [dict(r) for r in c.execute("SELECT id,kind,sha256,bytes,media_type,created_at FROM vault_objects WHERE account=? ORDER BY created_at DESC",(self.hub.account,))]

    def get(self, object_id, kind=None):
        self._audio_role()
        if not isinstance(object_id,str):raise ValueError("Archivo no encontrado.")
        with self.hub.connect() as c:
            r=c.execute("SELECT id,kind,sha256,bytes,media_type,created_at FROM vault_objects WHERE account=? AND id=?",(self.hub.account,object_id)).fetchone()
        if not r or (kind and r["kind"]!=kind):raise ValueError("Archivo no encontrado.")
        return dict(r)

    def _path(self, ident):
        try: normalized=str(uuid.UUID(ident))
        except (ValueError,TypeError,AttributeError):raise ValueError("Identificador inválido.")
        if normalized!=ident:raise ValueError("Identificador inválido.")
        return self.root/normalized

    def verified_path(self, object_id, kind=None):
        row=self.get(object_id,kind);path=self._path(row["id"])
        if path.is_symlink() or not path.is_file() or path.stat().st_size!=row["bytes"] or sha_file(path)!=row["sha256"]:
            raise ValueError("Integridad del archivo no comprobada.")
        return row,path

    def _check(self,path,kind):
        if kind=="agreement":
            with path.open("rb") as f:
                if not f.read(5)==b"%PDF-": raise ValueError("Acuerdo: se requiere un PDF identificado; no se verifica firma ni contenido.")
            return "application/pdf"
        try:
            with wave.open(str(path),"rb") as audio:
                channels,width,rate,frames=audio.getnchannels(),audio.getsampwidth(),audio.getframerate(),audio.getnframes()
                if not (1<=channels<=8 and 1<=width<=4 and 8000<=rate<=192000 and frames>0):
                    raise ValueError("Formato PCM WAV fuera de límites.")
                remaining=frames
                while remaining:
                    n=min(remaining,16384); raw=audio.readframes(n)
                    if len(raw)!=n*channels*width: raise ValueError("WAV truncado.")
                    remaining-=n
        except (wave.Error,EOFError) as exc:raise ValueError("Original: WAV PCM válido requerido.") from exc
        return "audio/wav"

    def ingest(self,stream,kind):
        self._audio_role()
        if kind not in ("original","agreement"):raise ValueError("Tipo de archivo inválido.")
        limit=AUDIO_LIMIT if kind=="original" else DOC_LIMIT
        fd,tmp=tempfile.mkstemp(prefix=".intake-",dir=self.root)
        temp=Path(tmp);final=None
        try:
            digest=hashlib.sha256(); size=0
            with os.fdopen(fd,"wb") as f:
                while chunk:=stream.read(1024*1024):
                    size+=len(chunk)
                    if size>limit:raise ValueError("Archivo supera el límite permitido.")
                    digest.update(chunk);f.write(chunk)
                f.flush();os.fsync(f.fileno())
            if not size:raise ValueError("Archivo vacío.")
            media=self._check(temp,kind);sha=digest.hexdigest()
            # Lock competing imports of the same content in this database.
            with self.hub.connect() as c:
                c.execute("BEGIN IMMEDIATE")
                r=c.execute("SELECT id FROM vault_objects WHERE account=? AND kind=? AND sha256=?",(self.hub.account,kind,sha)).fetchone()
                if r:ident=r["id"]
                else:
                    ident=str(uuid.uuid4());final=self._path(ident)
                    os.replace(temp,final)
                    if os.name=="posix":final.chmod(0o400)
                    c.execute("INSERT INTO vault_objects VALUES (?,?,?,?,?,?,?)",(ident,self.hub.account,kind,sha,size,media,now()))
            final=None  # database transaction succeeded
            row,_=self.verified_path(ident,kind)
            return row
        finally:
            temp.unlink(missing_ok=True)
            if final is not None:final.unlink(missing_ok=True)

    def record_original(self,title,stream):
        obj=self.ingest(stream,"original")
        return self.hub.add("recording",{"title":title,"sha256":obj["sha256"],"master_claim":"unresolved",
                                           "original_file_ref":obj["id"]})

    def recording(self,ident):
        self._audio_role();return self.hub.get(ident,"recording")["data"]

    def history(self,ident):
        self.recording(ident)
        with self.hub.connect() as c:
            return [dict(r) for r in c.execute("SELECT id,purpose,action,evidence_id,scope,until_date,actor,created_at FROM rights_events WHERE account=? AND recording_id=? ORDER BY created_at DESC,rowid DESC",(self.hub.account,ident))]

    def _current(self,c,recording_id,purpose):
        return c.execute("SELECT * FROM rights_events WHERE account=? AND recording_id=? AND purpose=? ORDER BY created_at DESC,rowid DESC LIMIT 1",(self.hub.account,recording_id,purpose)).fetchone()

    def decide(self,recording_id,purpose,action,scope,evidence_id="",until_date=""):
        from datetime import date
        from zoneinfo import ZoneInfo
        from datetime import datetime
        self._audio_role();recording=self.recording(recording_id)
        if purpose not in PURPOSES or action not in ("declare","deny","withdraw","review_production","review_analysis"):
            raise ValueError("Decisión no admitida.")
        scope=require_text(scope,"alcance y condiciones")
        today=datetime.now(ZoneInfo("America/Mexico_City")).date()
        if action=="declare":
            self.verified_path(evidence_id,"agreement")
            try: end=date.fromisoformat(until_date)
            except (ValueError,TypeError):raise ValueError("Fecha de vigencia requerida.")
            if end<today:raise ValueError("Vigencia anterior a hoy.")
            until_date=end.isoformat()
        else:
            evidence_id=None;until_date=None
        with self.hub.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if action in ("review_production","review_analysis"):
                expected="production" if action=="review_production" else "studio_analysis"
                if purpose!=expected or self.principal.role!="producer":raise PermissionError("Solo productor revisa el propósito correspondiente de su propia cuenta.")
                previous=self._current(c,recording_id,purpose)
                if not previous or previous["action"]!="declare" or date.fromisoformat(previous["until_date"])<today:
                    raise ValueError("Requiere una declaración vigente y no retirada.")
                ref=recording.get("original_file_ref")
                obj,_=self.verified_path(ref,"original")
                if obj["sha256"]!=recording["sha256"]:raise ValueError("Huella de grabación no coincide.")
                self.verified_path(previous["evidence_id"],"agreement")
                evidence_id=previous["evidence_id"];until_date=previous["until_date"]
                scope="Declaración previa: "+previous["scope"]+" | Revisión humana: "+scope
            ident=str(uuid.uuid4())
            c.execute("INSERT INTO rights_events VALUES (?,?,?,?,?,?,?,?,?,?)",(ident,self.hub.account,recording_id,purpose,action,evidence_id,scope,until_date,self.principal.account,now()))
        return self.status(recording_id)

    def status(self,recording_id):
        from datetime import date,datetime
        from zoneinfo import ZoneInfo
        rec=self.recording(recording_id)
        try:
            obj,_=self.verified_path(rec.get("original_file_ref"),"original"); original_ok=(obj["sha256"]==rec["sha256"])
        except (ValueError,OSError):original_ok=False
        today=datetime.now(ZoneInfo("America/Mexico_City")).date()
        recent={}
        for e in self.history(recording_id):recent.setdefault(e["purpose"],e)
        result={}
        for purpose in PURPOSES:
            row=recent.get(purpose); status="PENDING"
            if row:
                if row["action"] in ("deny","withdraw"):status="BLOCKED"
                elif date.fromisoformat(row["until_date"])<today:status="EXPIRED"
                else:
                    try:self.verified_path(row["evidence_id"],"agreement")
                    except (ValueError,OSError):status="EVIDENCE_UNVERIFIED"
                    else:
                        status=({"review_production":"LOCAL_PRODUCTION_REVIEWED","review_analysis":"LOCAL_ANALYSIS_REVIEWED"}.get(row["action"],"DECLARED_DOCUMENT_REVIEW_REQUIRED") if original_ok else "DECLARED_DOCUMENT_REVIEW_REQUIRED")
            result[purpose]=status
        return {"original_integrity_verified":original_ok,"purpose_status":result,"production_execution_allowed":False,
                "distribution_allowed":False,"training_allowed":False,"voice_synthesis_allowed":False,
                "note":"Revisión local de documentos y huellas no verifica firmas, titularidad jurídica ni permiso de ejecución externa."}
