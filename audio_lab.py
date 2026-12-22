"""O03: private rendered-asset custody and pilot QA; never generates audio or spends money."""
import json
import math
import secrets
import uuid
import wave
from array import array
from hub import now, require_text
from identity import require_active
from studio import canonical
from vault import Vault

SLOTS = ("arrangement_a", "arrangement_b", "mix")
CURRENCIES = ("MXN", "USD", "EUR")


def minor_units(value):
    if type(value) is not int or not 0 <= value <= 10**10:
        raise ValueError("Importe en centavos/unidades menores, entero no negativo.")
    return value


def wav_qc(path):
    """Minimal PCM transport/technical check, NOT LUFS, DSP or perceptual quality."""
    with wave.open(str(path), "rb") as w:
        channels, width, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        if not (1 <= channels <= 8 and 1 <= width <= 4 and 8000 <= rate <= 192000 and frames > 0):
            raise ValueError("WAV PCM fuera de límites.")
        peak = squares = clipped = count = 0
        full = 1 << (8 * width - 1)
        remaining = frames
        while remaining:
            n = min(remaining, 16384)
            raw = w.readframes(n)
            if len(raw) != n * width * channels:
                raise ValueError("WAV truncado.")
            if width == 1:
                vals = (x - 128 for x in raw)
            elif width in (2, 4):
                import sys
                vals = array("h" if width == 2 else "i", raw)
                if sys.byteorder != "little":
                    vals.byteswap()
            else:
                vals = (int.from_bytes(raw[i:i+3], "little", signed=True) for i in range(0, len(raw), 3))
            for v in vals:
                peak = max(peak, abs(v))
                squares += v*v
                clipped += v in (-full, full-1)
                count += 1
            remaining -= n
    db = lambda x: round(20 * math.log10(x), 3) if x else None
    return {"channels": channels, "sample_width": width, "sample_rate": rate, "frames": frames,
            "duration_seconds": frames / rate, "peak_dbfs": db(peak/full),
            "rms_dbfs": db(math.sqrt(squares/count)/full), "full_scale_samples": clipped,
            "silent": peak == 0, "kind": "PCM_TECHNICAL_ONLY"}


class AudioLab:
    def __init__(self, hub, principal):
        self.h, self.p = hub, principal
        self._active()
        self.v = Vault(hub, principal)
        with hub.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS lab_projects (
              id TEXT PRIMARY KEY, account TEXT NOT NULL, recording_id TEXT NOT NULL REFERENCES records(id),
              created_at TEXT NOT NULL, spec TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS lab_artifacts (
              id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES lab_projects(id),
              slot TEXT NOT NULL, file_id TEXT NOT NULL REFERENCES vault_objects(id),
              sha256 TEXT NOT NULL, cost INTEGER NOT NULL, payload TEXT NOT NULL,
              UNIQUE(project_id,slot), UNIQUE(project_id,sha256));
            CREATE TABLE IF NOT EXISTS lab_listening (
              id TEXT PRIMARY KEY, project_id TEXT NOT NULL UNIQUE REFERENCES lab_projects(id),
              mapping TEXT NOT NULL, result TEXT, created_at TEXT NOT NULL);
            """)

    def _active(self, human=False, producer=False):
        require_active(self.h, self.p, ("producer",) if producer else ("producer","artist"),
                       "browser" if human else None)

    def _rights(self, recording):
        status = self.v.status(recording)
        if not status["original_integrity_verified"] or status["purpose_status"]["production"] != "LOCAL_PRODUCTION_REVIEWED":
            raise PermissionError("Original íntegro y permiso de producción revisado requeridos.")

    def _project(self, c, project):
        r = c.execute("SELECT * FROM lab_projects WHERE id=? AND account=?", (project,self.h.account)).fetchone()
        if not r:
            raise ValueError("Proyecto no encontrado.")
        return dict(r), json.loads(r["spec"])

    def _artifacts(self, c, project):
        return [{**dict(r), **json.loads(r["payload"])} for r in c.execute(
            "SELECT * FROM lab_artifacts WHERE project_id=? ORDER BY rowid",(project,))]

    def create(self, recording, intent, constraints, budget, currency, provider, model, budget_ref):
        self._active(human=True, producer=True)
        self._rights(recording)
        rec = self.v.recording(recording)
        source_obj,source_path=self.v.verified_path(rec["original_file_ref"],"original")
        original_qc=wav_qc(source_path)
        spec = dict(intent=require_text(intent,"intención",1000), constraints=require_text(constraints,"restricciones",1000),
                    budget=minor_units(budget), currency=currency, provider=require_text(provider,"proveedor",100),
                    model=require_text(model,"modelo o DAW/versión",100), budget_ref=require_text(budget_ref,"referencia de aprobación",250),
                    original_sha256=rec["sha256"], original_qc=original_qc, external_execution=False)
        if currency not in CURRENCIES:
            raise ValueError("Divisa no admitida.")
        project = str(uuid.uuid4())
        with self.h.connect() as c:
            c.execute("INSERT INTO lab_projects VALUES (?,?,?,?,?)",(project,self.h.account,recording,now(),canonical(spec)))
        return self.get(project)

    def list(self, recording):
        self._active()
        self.v.recording(recording)
        with self.h.connect() as c:
            ids=[r[0] for r in c.execute("SELECT id FROM lab_projects WHERE account=? AND recording_id=? ORDER BY created_at DESC",(self.h.account,recording))]
        return [self.get(i) for i in ids]

    def get(self, project):
        self._active()
        with self.h.connect() as c:
            row,spec=self._project(c,project)
            artifacts=self._artifacts(c,project)
            review=c.execute("SELECT id,result FROM lab_listening WHERE project_id=?",(project,)).fetchone()
        valid=self.v.status(row["recording_id"])
        for a in artifacts:
            a.pop("payload",None)
            try:
                obj,_=self.v.verified_path(a["file_id"],"original")
                a["integrity_verified"]=obj["sha256"]==a["sha256"]
            except (ValueError,OSError):
                a["integrity_verified"]=False
        result=json.loads(review["result"]) if review and review["result"] else None
        ready=set(a["slot"] for a in artifacts)>=set(SLOTS) and all(a["integrity_verified"] for a in artifacts)
        source=self.v.recording(row["recording_id"])
        ready=ready and source["sha256"]==spec["original_sha256"]
        authorized=valid["original_integrity_verified"] and valid["purpose_status"]["production"]=="LOCAL_PRODUCTION_REVIEWED"
        spent=sum(a["cost"] for a in artifacts)
        return {"id":project,"recording_id":row["recording_id"],"spec":spec,"artifacts":artifacts,
                "cost_declared":spent,"budget_remaining":spec["budget"]-spent,"authorized":authorized,
                "state":"LOCAL_PILOT_REVIEW_DECLARED" if ready and authorized and result else
                        "READY_FOR_BLIND_REVIEW" if ready and authorized else "DRAFT_OR_BLOCKED",
                "listening_id":review["id"] if review else None,"listening_result":result,
                "external_execution":False,"financial_verification":False,"production_closure":False}

    def register(self, project, slot, file_id, parent_slot, prompt, cost, receipt_ref):
        """Register already-rendered private WAV; budget is a local ledger, not an external spend cap."""
        self._active(human=True, producer=True)
        cost=minor_units(cost)
        prompt=require_text(prompt,"parámetros o prompt",2000)
        receipt_ref=require_text(receipt_ref,"referencia de recibo o declaración coste cero",250)
        if slot not in SLOTS and not (slot.startswith("stem_") and 5<len(slot)<=40 and slot[5:].replace("_","").isalnum()):
            raise ValueError("Clase de versión inválida.")
        obj,path=self.v.verified_path(file_id,"original")
        qc=wav_qc(path)
        if qc["silent"] or qc["full_scale_samples"]:
            raise ValueError("QA PCM: silencio total o muestras a escala completa. Corregir antes de registrar.")
        with self.h.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row,spec=self._project(c,project); self._rights(row["recording_id"])
            if obj["sha256"]==spec["original_sha256"]:
                raise ValueError("La versión no puede ser idéntica al original.")
            artifacts=self._artifacts(c,project)
            if c.execute("SELECT 1 FROM lab_listening WHERE project_id=?",(project,)).fetchone():
                raise ValueError("Versiones congeladas al iniciar la escucha.")
            existing={a["slot"]:a for a in artifacts}
            if slot in existing or any(a["sha256"]==obj["sha256"] for a in artifacts):
                raise ValueError("Versión o contenido duplicado.")
            if slot in SLOTS[:2] and parent_slot!="original":
                raise ValueError("Cada arreglo deriva del original.")
            if slot=="mix" and (parent_slot not in SLOTS[:2] or parent_slot not in existing):
                raise ValueError("La mezcla debe derivar de un arreglo registrado.")
            if slot.startswith("stem_") and parent_slot not in existing:
                raise ValueError("El stem requiere padre registrado.")
            if parent_slot in existing:
                parent=existing[parent_slot]
                parent_obj,_=self.v.verified_path(parent["file_id"],"original")
                if parent_obj["sha256"]!=parent["sha256"]:
                    raise ValueError("Integridad del padre no comprobada.")
                if any(qc[k]!=parent["qc"][k] for k in ("frames","sample_rate")):
                    raise ValueError("Stem/mezcla no alineado con su padre.")
            if sum(a["cost"] for a in artifacts)+cost>spec["budget"]:
                raise PermissionError("Excede presupuesto local aprobado.")
            payload={"parent_slot":parent_slot,"parent_sha256":existing[parent_slot]["sha256"] if parent_slot in existing else spec["original_sha256"],"prompt":prompt,"receipt_ref":receipt_ref,"qc":qc,
                     "registered_at":now(),"source":"HUMAN_DECLARED_RENDER","cost_status":"DECLARED_NOT_VERIFIED"}
            c.execute("INSERT INTO lab_artifacts VALUES (?,?,?,?,?,?,?)",
                      (str(uuid.uuid4()),project,slot,file_id,obj["sha256"],cost,canonical(payload)))
        return self.get(project)

    def start_listening(self, project):
        self._active(human=True, producer=True)
        info=self.get(project)
        if info["state"]!="READY_FOR_BLIND_REVIEW":
            raise ValueError("Faltan dos arreglos, mezcla, integridad o permiso.")
        a={v["slot"]:v for v in info["artifacts"]}
        pair=[a["arrangement_a"],a["arrangement_b"]]
        if any(pair[0]["qc"][k]!=pair[1]["qc"][k] for k in ("channels","frames","sample_rate")) or abs(pair[0]["qc"]["rms_dbfs"]-pair[1]["qc"]["rms_dbfs"])>1:
            raise ValueError("Arreglos no comparables: igualar formato, duración y RMS (tolerancia 1 dB; no LUFS).")
        with self.h.connect() as c:
            c.execute("BEGIN IMMEDIATE"); row,_=self._project(c,project);self._rights(row["recording_id"])
            found=c.execute("SELECT id FROM lab_listening WHERE project_id=?",(project,)).fetchone()
            if found:return found["id"]
            secrets.SystemRandom().shuffle(pair)
            ident=str(uuid.uuid4())
            c.execute("INSERT INTO lab_listening VALUES (?,?,?,NULL,?)",(ident,project,canonical({k:v["id"] for k,v in zip(("A","B"),pair)}),now()))
        return ident

    def _listen(self,c,ident):
        r=c.execute("""SELECT l.*,p.recording_id FROM lab_listening l JOIN lab_projects p ON p.id=l.project_id
                      WHERE l.id=? AND p.account=?""",(ident,self.h.account)).fetchone()
        if not r:raise ValueError("Escucha no encontrada.")
        self._rights(r["recording_id"])
        return r

    def listening(self, ident):
        self._active(human=True)
        with self.h.connect() as c:
            row=self._listen(c,ident)
            return {"id":ident,"slots":["A","B"],"result":json.loads(row["result"]) if row["result"] else None,
                    "project_id":row["project_id"]}

    def listening_file(self, ident, slot):
        self._active(human=True)
        if slot not in ("A","B"):raise ValueError("Pista desconocida.")
        with self.h.connect() as c:
            r=self._listen(c,ident)
            artifact_id=json.loads(r["mapping"])[slot]
            a=c.execute("SELECT file_id,sha256 FROM lab_artifacts WHERE id=? AND project_id=?",(artifact_id,r["project_id"])).fetchone()
        obj,path=self.v.verified_path(a["file_id"],"original")
        if obj["sha256"]!=a["sha256"]:raise ValueError("Integridad de pista no comprobada.")
        return obj,path

    def submit_listening(self, ident, choice, assessment, level_matched):
        self._active(human=True)
        if choice not in ("A","B","no_preference") or level_matched is not True:
            raise ValueError("Escucha comparativa y confirmación humana de nivel requeridas.")
        assessment=require_text(assessment,"valoración humana",2000)
        for slot in ("A","B"):self.listening_file(ident,slot)
        with self.h.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            r=self._listen(c,ident)
            if r["result"]:raise ValueError("La escucha ya fue registrada.")
            mapping=json.loads(r["mapping"])
            revealed={slot:c.execute("SELECT slot FROM lab_artifacts WHERE id=?",(aid,)).fetchone()[0] for slot,aid in mapping.items()}
            result={"preference":choice,"revealed":revealed,"assessment":assessment,"at":now(),
                    "level_matched_declared":True,"meaning":"Escucha humana declarada, no prueba de autoría ni estudio de audiencia."}
            c.execute("UPDATE lab_listening SET result=? WHERE id=?",(canonical(result),ident))
        return self.listening(ident)
