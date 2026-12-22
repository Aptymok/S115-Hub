"""Local MCP SDK adapter; OS-trusted operator only. No remote deployment."""
from mcp.server.fastmcp import FastMCP
from hub import Hub

server = FastMCP("S115 Signal Hub", instructions="Local S115 drafts only. Never interpret a draft as permission, execution, consent, published research or actual market response.")

@server.tool()
def s115_overview() -> dict:
    """Observe counts and actual local operational limits."""
    return Hub().overview()

@server.tool()
def s115_search(kind: str = "", query: str = "", limit: int = 30) -> list[dict]:
    """Search this account's registered records, not the internet."""
    return Hub().list(kind or None,query,limit)

@server.tool()
def s115_register_prospect(name: str, sector: str, source: str, reason: str) -> dict:
    """Register a sourced commercial candidate. No contact, consent or verification implied."""
    return Hub().add("prospect",locals())

@server.tool()
def s115_draft_proposal(prospect_id: str, offer: str, price: int, currency: str, next_step: str, price_basis: str = "") -> dict:
    """Create a private unsent proposal, price in whole currency units; optional fixed or hourly basis."""
    return Hub().add("proposal",locals())

@server.tool()
def s115_draft_calendar(platform: str, scheduled_for: str, material: str, objective: str) -> dict:
    """Draft content with timezone-aware intended date. Does not schedule or publish externally."""
    return Hub().add("calendar",locals())

@server.tool()
def s115_register_recording(title: str, sha256: str, master_claim: str = "unresolved", studio_object_ref: str = "", agreement_ref: str = "", training_consent_ref: str = "", voice_consent_ref: str = "") -> dict:
    """Register declared recording metadata; references do not prove rights, consent or hash verification."""
    return Hub().add("recording",locals())

@server.tool()
def s115_training_check(recording_id: str) -> dict:
    """Check whether training is enabled. Initial version always blocks export."""
    return Hub().training_check(recording_id)

@server.tool()
def s115_register_signal(platform: str, topic: str, source: str, period_start: str, period_end: str, count: int, denominator: int, collection_basis: str, sample_method: str) -> dict:
    """Record a declared aggregate candidate privately. No automatic institutional transfer or training."""
    return Hub().add("signal",locals())

@server.tool()
def s115_research_candidates() -> list[dict]:
    """Read exclusively reviewed aggregate candidates shared in this local instance."""
    return Hub().institutional_candidates()

@server.tool()
def s115_declare_projection(recording_id: str, intent: str, method: str, hypothesis: str, falsifier: str, context_ref: str = "") -> dict:
    """Set a musical hypothesis before release. Does not run SFI methods or assert results."""
    return Hub().add("projection",locals())

@server.tool()
def s115_draft_task(title: str, next_step: str, due: str) -> dict:
    """Save a private task with intended due time."""
    return Hub().add("task",locals())

@server.tool()
def s115_read_sfi_context(kind: str = "world") -> dict:
    """Call only the existing public SFI MCP (world, methods, or contract); transmits no private information."""
    from sfi_bridge import read_public_context
    return read_public_context(kind)

@server.tool()
def s115_radar(limit: int = 30) -> list[dict]:
    """Rank local saved leads, label source age and restrictions. Not a live search or verified buyer intent."""
    from radar import shortlist
    return shortlist(Hub(),limit=limit)

@server.tool()
def s115_import_sfi_radar(report: dict) -> dict:
    """Import a user-authorized export of the existing SFI ROOT Radar; no ROOT credentials, execution or external contact."""
    from radar import import_sfi_report
    return import_sfi_report(Hub(),report)

@server.tool()
def s115_import_sourced_radar(manifest: dict) -> dict:
    """Import a bounded evidence manifest of public research already exercised by an authorized search client; all entries are drafts."""
    from radar import import_batch
    return import_batch(Hub(),manifest)
