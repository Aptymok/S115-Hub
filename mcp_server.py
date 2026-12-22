"""Local MCP SDK adapter; OS-trusted operator only. No remote deployment."""
from mcp.server.fastmcp import FastMCP
from identity import agent_hub, agent_principal, permitted_kinds, require_kind

server = FastMCP("S115 Signal Hub", instructions="Local S115 drafts only. Never interpret a draft as permission, execution, consent, published research or actual market response.")

@server.tool()
def s115_overview() -> dict:
    """Observe counts and actual local operational limits."""
    h,p=agent_principal();r=h.overview();r["counts"]={k:v for k,v in r["counts"].items() if k in permitted_kinds(p.role)}
    if p.role not in ("producer","researcher"):r.pop("institutional_candidates",None)
    return r

@server.tool()
def s115_search(kind: str = "", query: str = "", limit: int = 30) -> list[dict]:
    """Search this account's registered records, not the internet."""
    h,p=agent_principal()
    if kind:require_kind(p.role,kind);return h.list(kind,query,limit)
    result=[r for k in permitted_kinds(p.role) for r in h.list(k,query,limit)]
    return sorted(result,key=lambda r:r["created_at"],reverse=True)[:max(1,min(limit,100))]

@server.tool()
def s115_register_prospect(name: str, sector: str, source: str, reason: str) -> dict:
    """Register a sourced commercial candidate. No contact, consent or verification implied."""
    return agent_hub("prospect").add("prospect",locals())

@server.tool()
def s115_draft_proposal(prospect_id: str, offer: str, price: int, currency: str, next_step: str, price_basis: str = "") -> dict:
    """Create a private unsent proposal, price in whole currency units; optional fixed or hourly basis."""
    return agent_hub("proposal").add("proposal",locals())

@server.tool()
def s115_draft_calendar(platform: str, scheduled_for: str, material: str, objective: str) -> dict:
    """Draft content with timezone-aware intended date. Does not schedule or publish externally."""
    return agent_hub("calendar").add("calendar",locals())

@server.tool()
def s115_register_recording(title: str, sha256: str, master_claim: str = "unresolved", studio_object_ref: str = "", agreement_ref: str = "", training_consent_ref: str = "", voice_consent_ref: str = "") -> dict:
    """Register declared recording metadata; references do not prove rights, consent or hash verification."""
    return agent_hub("recording").add("recording",locals())

@server.tool()
def s115_training_check(recording_id: str) -> dict:
    """Check whether training is enabled. Initial version always blocks export."""
    return agent_hub("recording").training_check(recording_id)

@server.tool()
def s115_register_signal(platform: str, topic: str, source: str, period_start: str, period_end: str, count: int, denominator: int, collection_basis: str, sample_method: str) -> dict:
    """Record a declared aggregate candidate privately. No automatic institutional transfer or training."""
    return agent_hub("signal").add("signal",locals())

@server.tool()
def s115_research_candidates() -> list[dict]:
    """Read exclusively reviewed aggregate candidates shared in this local instance."""
    h,p=agent_principal()
    if p.role not in ("producer","researcher"):raise PermissionError("Rol sin acceso a candidatos institucionales.")
    return h.institutional_candidates()

@server.tool()
def s115_declare_projection(recording_id: str, intent: str, method: str, hypothesis: str, falsifier: str, context_ref: str = "") -> dict:
    """Set a musical hypothesis before release. Does not run SFI methods or assert results."""
    return agent_hub("projection").add("projection",locals())

@server.tool()
def s115_draft_task(title: str, next_step: str, due: str) -> dict:
    """Save a private task with intended due time."""
    return agent_hub("task").add("task",locals())

@server.tool()
def s115_read_sfi_context(kind: str = "world") -> dict:
    """Call only the existing public SFI MCP (world, methods, or contract); transmits no private information."""
    agent_hub()
    from sfi_bridge import read_public_context
    return read_public_context(kind)

@server.tool()
def s115_radar(limit: int = 30) -> list[dict]:
    """Rank local saved leads, label source age and restrictions. Not a live search or verified buyer intent."""
    from radar import shortlist
    return shortlist(agent_hub("prospect"),limit=limit)

@server.tool()
def s115_import_sfi_radar(report: dict) -> dict:
    """Import a user-authorized export of the existing SFI ROOT Radar; no ROOT credentials, execution or external contact."""
    from radar import import_sfi_report
    return import_sfi_report(agent_hub("prospect"),report)

@server.tool()
def s115_import_sourced_radar(manifest: dict) -> dict:
    """Import a bounded evidence manifest of public research already exercised by an authorized search client; all entries are drafts."""
    from radar import import_batch
    return import_batch(agent_hub("prospect"),manifest)


@server.tool()
def s115_recording_rights(recording_id: str) -> dict:
    """Read the authenticated account's local evidence status. No training, production or release consent can be granted via MCP."""
    from vault import Vault
    h,p=agent_principal()
    return Vault(h,p).status(recording_id)

@server.tool()
def s115_prepare_audio_request(recording_id: str, object_id: str, mode: str, intent: str, constraints: str, bpm: float | None = None, key: str = "") -> dict:
    """Prepare a private audio request. No upload, analysis, production, external execution or authority granted. Modes: OBSERVE, ANALYZE, VOICE_MUSICALIZE, MASTER_ADJUST."""
    from studio import Studio
    h,p=agent_principal()
    return Studio(h,p).create(recording_id,object_id,mode,intent,constraints,bpm,key)

@server.tool()
def s115_audio_requests(recording_id: str) -> list[dict]:
    """Read private prepared requests and persisted local Studio readbacks for this account; cannot invoke external Studio or approve production."""
    from studio import Studio
    h,p=agent_principal()
    return Studio(h,p).list(recording_id)


@server.tool()
def s115_audio_pilots(recording_id: str) -> list[dict]:
    """Read private local audio pilot QA, receipts and recorded reviews; no rendering or permission mutation."""
    from audio_lab import AudioLab
    h,p=agent_principal()
    return AudioLab(h,p).list(recording_id)

@server.tool()
def s115_observatory_protocols() -> list[dict]:
    """Read this account's preregistered protocols and descriptive contrasts; no external writer or collection."""
    from observatory import Observatory
    h,p=agent_principal()
    return Observatory(h,p).list()
