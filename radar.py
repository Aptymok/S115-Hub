"""S115 qualification and intake of public leads or an existing SFI ROOT report.
No web scraping, credentials, messaging, contracts or autonomous research side effects.
"""
import json
from datetime import date, datetime
from zoneinfo import ZoneInfo
from hub import source_url

def local_date():
    return datetime.now(ZoneInfo("America/Mexico_City")).date()

def load_json(path):
    with open(path,"rb") as f:
        raw=f.read(750001)
    if len(raw)>750000: raise ValueError("Manifest demasiado grande.")
    return json.loads(raw)

def qualification(p, today=None):
    today=today or local_date()
    typ=p.get("signal_type","")
    ai=p.get("ai_policy","unknown")
    deadline=p.get("deadline_date")
    if deadline and date.fromisoformat(deadline)<today:
        return "VENCIDA"
    if typ=="restricted" or ai=="human_only":
        return "RESTRINGIDA"
    if typ=="paid_request":
        observed=p.get("observed_date")
        if not observed or not 0 <= (today-date.fromisoformat(observed)).days <= 3:
            return "REVALIDAR"
        return "SOLICITUD_PUBLICADA"
    if typ in ("partner_channel","catalog_channel"):
        return "CANAL_POTENCIAL"
    return "CANDIDATO_SIN_VALIDAR"

ORDER={"SOLICITUD_PUBLICADA":0,"REVALIDAR":1,"CANAL_POTENCIAL":2,"CANDIDATO_SIN_VALIDAR":3,"RESTRINGIDA":4,"VENCIDA":5}

def shortlist(h,today=None,limit=100):
    # Keep original snapshots in the account; choose newest observation for each source/name.
    with h.connect() as c:
        rows=c.execute("SELECT * FROM records WHERE account=? AND kind='prospect' ORDER BY created_at DESC",(h.account,)).fetchall()
    selected={}
    for row in rows:
        r=h.render(row); p=r["data"]
        key=(p["name"].casefold(),p["source"])
        if key not in selected or p.get("observed_date","")>selected[key]["data"].get("observed_date",""):
            selected[key]=r
    records=[]
    for r in selected.values():
        p=r["data"]; r={**r,"qualification":qualification(p,today),"contact_authorized":False,"buying_intent_verified":False}
        records.append(r)
    records.sort(key=lambda x:(ORDER[x["qualification"]],x["data"].get("name","").casefold()))
    return records[:max(1,min(int(limit),100))]

def import_batch(h,manifest,*,today=None):
    if not isinstance(manifest,dict) or manifest.get("schema")!="s115-radar-intake-v1": raise ValueError("Formato de radar no admitido.")
    leads=manifest.get("prospects")
    drafts=manifest.get("proposals",[])
    if not isinstance(leads,list) or not 1<=len(leads)<=50 or not isinstance(drafts,list) or len(drafts)>20: raise ValueError("Límites de importación.")
    keys=[x.get("key") if isinstance(x,dict) else None for x in leads]
    if any(not isinstance(k,str) or not k for k in keys) or len(keys)!=len(set(keys)): raise ValueError("Claves de prospectos inválidas o duplicadas.")
    records={}; failed=[]
    for x in leads:
        try:
            data=x.get("data")
            if not isinstance(data,dict) or not data.get("signal_type") or not data.get("next_step"): raise ValueError("Falta clase de señal o siguiente acción.")
            r=h.add("prospect",data); records[x["key"]]=r["id"]
        except (ValueError,TypeError) as exc:
            failed.append({"key":x["key"],"reason":str(exc)})
    proposals=[]
    for i,d in enumerate(drafts):
        try:
            if not isinstance(d,dict) or not {"prospect_key","offer","price","currency","next_step"} <= set(d) or set(d)-{"prospect_key","offer","price","currency","next_step","price_basis"}: raise ValueError("Estructura de propuesta inválida.")
            rid=records.get(d["prospect_key"])
            if not rid: raise ValueError("Prospecto del manifiesto no admitido.")
            p=h.get(rid,"prospect")["data"]
            if qualification(p,today) in ("RESTRINGIDA","VENCIDA"): raise ValueError("Propuesta retenida por restricción o fecha.")
            r=h.add("proposal",{"prospect_id":rid,**{k:v for k,v in d.items() if k!="prospect_key"}})
            proposals.append(r["id"])
        except (ValueError,TypeError) as exc:
            failed.append({"proposal_index":i,"reason":str(exc)})
    return {"state":"PARTIAL" if failed else "REGISTERED_LOCAL_DRAFTS","prospect_ids":records,"proposal_ids":proposals,
            "errors":failed,"external_actions":False,"note":"Información declarada de fuentes; no verifica disponibilidad, derechos, contratación ni pago."}

def import_sfi_report(h,payload):
    # Compatibility with SFI route response {ok,report,audit} or explicitly exported report.
    if not isinstance(payload,dict): raise ValueError("Informe SFI inválido.")
    if "report" in payload:
        if payload.get("ok") is not True: raise ValueError("SFI no reportó ejecución exitosa.")
        report=payload["report"]
    else: report=payload
    if not isinstance(report,dict) or report.get("researchProvider")!="public_rss_no_key" or report.get("epistemicStatus")!="projected_not_validated":
        raise ValueError("Contrato de radar SFI no reconocido.")
    run=report.get("runId")
    if not isinstance(run,str) or not run.strip() or len(run)>100: raise ValueError("Referencia de ejecución SFI requerida.")
    try: observed=datetime.fromisoformat(report["generatedAt"].replace("Z","+00:00")).date().isoformat()
    except (KeyError,TypeError,ValueError,AttributeError): raise ValueError("Fecha de ejecución SFI inválida.")
    sources=report.get("sources",[]); candidates=report.get("candidates",[])
    if not isinstance(sources,list) or not isinstance(candidates,list) or len(sources)>40 or len(candidates)>5: raise ValueError("Límites de informe SFI.")
    allow={}
    for row in sources:
        if not isinstance(row,dict): continue
        try:
            url=source_url(row["url"])
            allow[url]=row
        except (KeyError,ValueError,TypeError,AttributeError): continue
    leads=[]; omitted=[]
    for i,c in enumerate(candidates):
        if not isinstance(c,dict) or not isinstance(c.get("company"),str) or not c["company"].strip() or c["company"]=="NO_VERIFIED_COMPANY":
            omitted.append(i);continue
        urls=c.get("sourceUrls",[])
        if not isinstance(urls,list): omitted.append(i);continue
        present=[u for u in urls if isinstance(u,str) and u in allow]
        if not present: omitted.append(i);continue
        # Only use evidence from the exact report; keep SFI's candidate claim provisional.
        for j,u in enumerate(dict.fromkeys(present[:5])):
            reason=c.get("reason")
            leads.append({"key":f"sfi-{i}-{j}","data":{
                "name":c["company"],"sector":str(c.get("sector") or "unknown"),"source":u,
                "reason":(str(reason)[:1700] if reason else "Referencia pública pendiente de contrastar.")+" | Candidato proyectado por SFI; no prueba demanda musical.",
                "signal_type":"sfi_candidate","observed_date":observed,"ai_policy":"unknown",
                "next_step":"Abrir fuente original y comprobar necesidad específica de audio, permiso y canal antes de redactar contacto.",
                "origin_ref":"SFI prospect radar run "+run}})
    if not leads: return {"state":"NO_ADMISSIBLE_CANDIDATES","omitted":omitted,"external_actions":False}
    result=import_batch(h,{"schema":"s115-radar-intake-v1","prospects":leads})
    result["sfi_run_ref"]=run; result["omitted"]=omitted
    result["sfi_persistence"]="NOT_VERIFIED_BY_IMPORT"
    return result
