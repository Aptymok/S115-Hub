"""Public SFI discovery bridge. No account data or authorization is transmitted."""
import json
import urllib.request
from datetime import datetime, timezone

URL = "https://www.systemfriction.org/api/mcp/public"
TOOLS = {"world":"get_public_world_state", "methods":"search_methods", "contract":"get_epistemic_contract"}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None

def read_public_context(kind: str):
    if kind not in TOOLS:
        raise ValueError("Consulta pública no permitida.")
    request = urllib.request.Request(URL, data=json.dumps({
        "jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":TOOLS[kind],"arguments":{}}
    }).encode(), headers={"Content-Type":"application/json","Accept":"application/json","MCP-Protocol-Version":"2026-07-28"},method="POST")
    at = datetime.now(timezone.utc).isoformat()
    try:
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=15) as res:
            raw=res.read(1_000_001)
            if len(raw)>1_000_000: raise ValueError("Respuesta supera límite.")
            response=json.loads(raw)
        if response.get("error") or response.get("result",{}).get("isError"):
            return {"state":"UNAVAILABLE","source":URL,"requested_at":at,"reason":"SFI reportó un error."}
        if "result" not in response:
            raise ValueError("Respuesta MCP sin resultado.")
        return {"state":"REMOTE_RESPONSE_RECEIVED","source":URL,"requested_at":at,"response":response["result"],
                "limitation":"Respuesta de origen, no verificación independiente ni autorización de ejecución."}
    except (OSError, ValueError) as exc:
        return {"state":"UNAVAILABLE","source":URL,"requested_at":at,"reason":type(exc).__name__}
