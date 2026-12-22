"""S115 local-only authenticated principals, no default credentials or remote OAuth impersonation."""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from hub import Hub

SESSION_SECONDS = 8 * 3600
AGENT_SECONDS = 3600
ROLES = ("producer", "artist", "researcher", "operator")
ROLE_KINDS = {
    "producer": frozenset(("prospect","proposal","calendar","recording","signal","projection","task")),
    "artist": frozenset(("recording","projection","calendar","signal","task")),
    "researcher": frozenset(("signal","task")),
    "operator": frozenset(("prospect","proposal","calendar","task"))
}
def permitted_kinds(role):
    return ROLE_KINDS.get(role,frozenset())
def require_kind(role,kind):
    if kind not in permitted_kinds(role):raise PermissionError("Rol sin acceso a esta sección.")

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
ACCOUNT_PATTERN = re.compile(r"[a-zA-Z0-9_.-]{1,100}")

def password_digest(password, salt):
    # OWASP scrypt alternate work factor: N=2^15, r=8, p=3.
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**15, r=8, p=3, maxmem=128*1024*1024, dklen=32)

def token_hash(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()

@dataclass(frozen=True)
class Principal:
    account: str
    role: str
    session_hash: str
    scope: str

class Identity:
    def __init__(self, db=None):
        self.hub = Hub(db)
        with self.hub.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS local_identities (
               account TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('producer','artist','researcher','operator')),
               salt BLOB NOT NULL, password_hash BLOB NOT NULL, enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
               created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS local_sessions (
               session_hash TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES local_identities(account),
               scope TEXT NOT NULL CHECK(scope IN ('browser','agent')), expires_at INTEGER NOT NULL,
               created_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS local_sessions_account ON local_sessions(account,expires_at);
            CREATE TABLE IF NOT EXISTS local_login_limit (
               bucket INTEGER PRIMARY KEY CHECK(bucket=1), window_start INTEGER NOT NULL, attempts INTEGER NOT NULL
            );
            """)

    def provision(self, account, role, password):
        if not isinstance(account,str) or not ACCOUNT_PATTERN.fullmatch(account) or role not in ROLES:
            raise ValueError("Cuenta o rol local inválido.")
        if not isinstance(password,str) or len(password)<15 or len(password)>256:
            raise ValueError("Contraseña local: mínimo 15 caracteres, máximo 256; usa una frase única.")
        if password.casefold() in ("123456789012345","passwordpassword","contraseñacontraseña"):
            raise ValueError("Elige una contraseña menos predecible.")
        salt=secrets.token_bytes(16)
        digest=password_digest(password,salt)
        try:
            with self.hub.connect() as c:
                c.execute("INSERT INTO local_identities VALUES (?,?,?,?,1,?)",(account,role,salt,digest,int(time.time())))
        except sqlite3.IntegrityError:
            raise ValueError("La cuenta ya existe; no se sobrescribió.") from None

    def _consume_login_attempt(self, current):
        # Shared local rate bucket; serialize increments across processes.
        with self.hub.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT window_start,attempts FROM local_login_limit WHERE bucket=1").fetchone()
            if row is None or current-row["window_start"]>=60:
                c.execute("INSERT INTO local_login_limit VALUES (1,?,1) ON CONFLICT(bucket) DO UPDATE SET window_start=excluded.window_start,attempts=1",(current,))
            elif row["attempts"]>=8:
                raise PermissionError("Espera un minuto antes de volver a intentar.")
            else:
                c.execute("UPDATE local_login_limit SET attempts=attempts+1 WHERE bucket=1")

    def login(self, account, password, scope="browser"):
        if scope not in ("browser","agent"): raise ValueError("Ámbito de sesión inválido.")
        if not isinstance(account,str) or not ACCOUNT_PATTERN.fullmatch(account) or not isinstance(password,str) or len(password)>256:
            raise PermissionError("Credenciales inválidas.")
        current=int(time.time());self._consume_login_attempt(current)
        with self.hub.connect() as c:
            row=c.execute("SELECT * FROM local_identities WHERE account=?",(account,)).fetchone()
        salt=row["salt"] if row else bytes(16)
        actual=password_digest(password,salt)
        if not row or not hmac.compare_digest(actual,row["password_hash"]) or not row["enabled"]:
            raise PermissionError("Credenciales inválidas.")
        expires=current+(AGENT_SECONDS if scope=="agent" else SESSION_SECONDS)
        token=secrets.token_urlsafe(32)
        with self.hub.connect() as c:
            c.execute("DELETE FROM local_sessions WHERE expires_at<=?",(current,))
            # A concurrent account suspension must not issue a session.
            result=c.execute("INSERT INTO local_sessions SELECT ?,account,?,?,? FROM local_identities WHERE account=? AND enabled=1",
                      (token_hash(token),scope,expires,current,account))
            if result.rowcount!=1: raise PermissionError("Cuenta no disponible.")
        return token

    def authenticate(self, token, scope="browser"):
        if not isinstance(token,str) or not TOKEN_PATTERN.fullmatch(token): return None
        digest=token_hash(token)
        with self.hub.connect() as c:
            row=c.execute("""SELECT i.account,i.role,s.scope FROM local_sessions s
                    JOIN local_identities i ON i.account=s.account
                    WHERE s.session_hash=? AND s.scope=? AND s.expires_at>? AND i.enabled=1""",
                    (digest,scope,int(time.time()))).fetchone()
        return Principal(row["account"],row["role"],digest,row["scope"]) if row else None

    def logout(self, principal):
        with self.hub.connect() as c:
            c.execute("DELETE FROM local_sessions WHERE session_hash=? AND account=?",(principal.session_hash,principal.account))

    def suspend(self, account):
        with self.hub.connect() as c:
            result=c.execute("UPDATE local_identities SET enabled=0 WHERE account=?",(account,))
            if result.rowcount!=1:raise ValueError("Cuenta local no encontrada.")
            c.execute("DELETE FROM local_sessions WHERE account=?",(account,))

    def write_agent_session(self, account, password, path):
        token=self.login(account,password,"agent")
        p=Path(path)
        # Exclusive creation, no overwrite/symlink follow; mode intended for local OS trust.
        try:
            fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w") as f: f.write(token+"\n")
        except OSError:
            principal=self.authenticate(token,"agent")
            if principal:self.logout(principal)
            raise
        return "Archivo de sesión creado; no lo publiques ni lo subas al repositorio."

def require_active(hub, principal, roles=None, scope=None):
    """Revalidate a principal (including session scope) on each protected operation."""
    if (principal is None or principal.account != hub.account
            or (roles is not None and principal.role not in roles)
            or (scope is not None and principal.scope != scope)):
        raise PermissionError("Cuenta, rol o ámbito no autorizado.")
    with hub.connect() as c:
        row = c.execute("""SELECT 1 FROM local_sessions s
            JOIN local_identities i ON i.account=s.account
            WHERE s.session_hash=? AND s.account=? AND s.scope=?
              AND s.expires_at>? AND i.enabled=1 AND i.role=?""",
            (principal.session_hash, principal.account, principal.scope,
             int(time.time()), principal.role)).fetchone()
    if not row:
        raise PermissionError("Sesión local no vigente.")


def agent_principal():
    """A local MCP launch cannot pick an account by S115_ACCOUNT alone."""
    path=os.environ.get("S115_AGENT_SESSION_FILE")
    if not path: raise PermissionError("Sesión de agente requerida. Emite una sesión local con hub.py agent-session.")
    p=Path(path)
    if p.is_symlink() or not p.is_file():raise PermissionError("Archivo de sesión inválido.")
    if os.name=="posix" and (p.stat().st_mode & 0o077):raise PermissionError("Protege el archivo de sesión (0600).")
    with p.open("r") as f: token=f.read(100).strip()
    identity=Identity()
    principal=identity.authenticate(token,"agent")
    if not principal:raise PermissionError("Sesión caducada o no autorizada.")
    return Hub(identity.hub.path,principal.account),principal

def agent_hub(kind=None):
    h,p=agent_principal()
    if kind:require_kind(p.role,kind)
    return h
