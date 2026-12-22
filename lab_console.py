"""Authenticated O03/O04 console panels; all inputs validated by domain services."""
import json
from console import E, _shell
from audio_lab import AudioLab
from observatory import Observatory, PLAN_FIELDS, SAMPLE_FIELDS
from hub import PLATFORMS, TOPICS


def hidden(name,value):
    return f'<input type="hidden" name="{E(name)}" value="{E(value)}">'


def field(name,label,kind="text",options=None):
    if options is not None:
        control='<select name="'+E(name)+'">'+''.join(f'<option value="{E(x)}">{E(x)}</option>' for x in options)+'</select>'
    elif kind=="textarea":
        control=f'<textarea name="{E(name)}" required maxlength="2000"></textarea>'
    else:
        control=f'<input name="{E(name)}" type="{kind}" required>'
    return f'<label>{E(label)}{control}</label>'


def details(data):
    return '<dl>'+''.join(f'<dt>{E(k)}</dt><dd>{E(v if not isinstance(v,(dict,list)) else json.dumps(v,ensure_ascii=False))}</dd>' for k,v in data.items())+'</dl>'


def lab_page(h,p,nonce,recording,error=""):
    lab=AudioLab(h,p); rec=lab.v.recording(recording)
    create=""
    if p.role=="producer":
        fields=field("intent","Intención","textarea")+field("constraints","Restricciones","textarea")+field("budget","Presupuesto máximo (unidades menores, p. ej. centavos)","number")+field("currency","Divisa",options=("MXN","USD","EUR"))+field("provider","Proveedor / estudio")+field("model","Modelo o DAW y versión")+field("budget_ref","Referencia privada de aprobación")
        create=f'<section class="panel"><h2>Plan de piloto</h2><form method="post" action="/lab/create">{hidden("csrf",nonce)}{hidden("recording_id",recording)}{fields}<button>Crear piloto</button></form></section>'
    projects=[]
    for a in lab.list(recording):
        body=details({"estado":a["state"],"intención":a["spec"]["intent"],"original SHA-256":a["spec"]["original_sha256"],"presupuesto (unidades menores)":a["spec"]["budget"],"coste declarado":a["cost_declared"],"restante":a["budget_remaining"],"moneda":a["spec"]["currency"],"QA PCM original":a["spec"].get("original_qc")})
        for artifact in a["artifacts"]:
            body+=f'<section class="panel"><h3>{E(artifact["slot"])}</h3>{details({k:artifact[k] for k in ("sha256","parent_slot","parent_sha256","cost","receipt_ref","qc","integrity_verified")})}<a href="/download?id={E(artifact["file_id"])}">Descargar WAV custodiado</a></section>'
        if p.role=="producer" and a["authorized"] and not a["listening_id"]:
            fields=field("slot","Versión (arrangement_a, arrangement_b, mix o stem_nombre)")+field("parent_slot","Padre (original o versión registrada)")+field("prompt","Parámetros / prompt / proceso humano","textarea")+field("cost","Coste declarado en unidades menores","number")+field("receipt_ref","Recibo o declaración de coste cero")
            body+=f'<form method="post" action="/lab/upload" enctype="multipart/form-data">{hidden("csrf",nonce)}{hidden("recording_id",recording)}{hidden("project_id",a["id"])}{fields}<label>WAV renderizado<input type="file" name="file" accept=".wav" required></label><button>Registrar WAV y ejecutar QA</button></form>'
        if a["state"]=="READY_FOR_BLIND_REVIEW" and p.role=="producer" and not a["listening_id"]:
            body+=f'<form method="post" action="/lab/start">{hidden("csrf",nonce)}{hidden("recording_id",recording)}{hidden("project_id",a["id"])}<button>Iniciar comparación A/B</button></form>'
        if a["listening_id"]:
            body+=f'<p><a href="/lab/listening?id={E(a["listening_id"])}">Abrir escucha A/B</a></p>'
        projects.append(f'<article><h2>Piloto {E(a["id"][:8])}</h2>{body}</article>')
    return _shell("Piloto de audio",f'<a href="/studio?id={E(recording)}">Laboratorio Studio</a><h1>Versiones y QA.</h1><p>{E(rec["title"])} · Custodia privada de renders existentes, no motor generativo. Coste declarado, no pago verificado.</p>{f"<p class=notice>{E(error)}</p>" if error else ""}<div class="grid">{create}<section>{"".join(projects) or "<p>Sin pilotos registrados.</p>"}</section></div>')


def listen_page(h,p,nonce,ident,error=""):
    obj=AudioLab(h,p).listening(ident)
    if obj["result"]:
        body=details(obj["result"])
    else:
        body=''.join(f'<section class="panel"><h2>Pista {s}</h2><audio controls preload="none" src="/lab/audio?id={E(ident)}&amp;slot={s}"></audio><p><a href="/lab/audio?id={E(ident)}&amp;slot={s}">Abrir WAV {s}</a></p></section>' for s in obj["slots"])
        body+=f'<form method="post" action="/lab/review">{hidden("csrf",nonce)}{hidden("listen_id",ident)}{field("choice","Preferencia",options=("A","B","no_preference"))}{field("assessment","Observación","textarea")}<label><input type="checkbox" name="matched" value="yes" required style="width:auto"> Confirmo escucha a nivel igualado y sin conocer las identidades</label><button>Registrar y revelar</button></form>'
    return _shell("Escucha comparativa",f'<h1>Escucha A/B.</h1><p>El orden permanece oculto hasta registrar la preferencia. RMS no equivale a sonoridad perceptual.</p>{f"<p class=notice>{E(error)}</p>" if error else ""}{body}<p><a href="/">Volver</a></p>')


PLAN_LABELS={"platform":"Plataforma","topic":"Tema","source":"Fuente HTTPS sin parámetros","basis":"Base autorizada","rights_ref":"Referencia derechos / licencia privada","unit":"Unidad observada","method":"Método de muestreo y deduplicación","definition_version":"Versión definición / protocolo","baseline_start":"Inicio base ISO 8601 con zona","baseline_end":"Fin base ISO 8601 con zona","target_start":"Inicio futuro objetivo ISO 8601 con zona","target_end":"Fin objetivo ISO 8601 con zona","min_sample":"Muestra mínima","min_coverage_pct":"Cobertura mínima (%)","direction":"Dirección prevista","threshold_pp":"Umbral en puntos porcentuales","hypothesis":"Hipótesis","falsifier":"Criterio de refutación","limitations":"Sesgos, cobertura y límites"}
SAMPLE_LABELS={"window":"Ventana","source":"Fuente HTTPS exacta","observed_at":"Fecha de observación ISO 8601 con zona","period_start":"Inicio ISO 8601 con zona","period_end":"Fin ISO 8601 con zona","count":"Numerador","denominator":"Denominador (0 si desconocido)","frame_size":"Universo observable de muestreo (0 si desconocido)","definition_version":"Versión de definición","platform_change":"Cambio de plataforma / metodología","evidence_sha256":"SHA-256 del soporte agregado privado","evidence_ref":"Referencia del soporte privado","source_checked":"Fuente y soporte revisados por humano"}


def observatory_page(h,p,nonce,error=""):
    o=Observatory(h,p)
    opt={"platform":PLATFORMS,"topic":TOPICS,"basis":("public_authorized","licensed","account_authorized"),"direction":("increase","decrease")}
    fields=''.join(field(k,PLAN_LABELS[k],"number" if k in ("min_sample","min_coverage_pct","threshold_pp") else "textarea" if k in ("method","hypothesis","falsifier","limitations") else "text",opt.get(k)) for k in PLAN_FIELDS)
    create=f'<section class="panel"><h2>Prerregistro</h2><form method="post" action="/observatory/create">{hidden("csrf",nonce)}{fields}<button>Congelar protocolo</button></form></section>'
    panels=[]
    for p in o.list():
        body=details({"estado":p["comparison"]["status"],"prerregistro":p["preregistered_at"],"protocolo SHA-256":p["protocol_sha256"],**p["protocol"]})
        if p["samples"]:body+='<h3>Observaciones privadas</h3>'+details(p["samples"])
        body+='<h3>Contraste descriptivo</h3>'+details(p["comparison"])
        if len(p["samples"])<2:
            opts={"window":tuple(k for k in ("baseline","target") if k not in p["samples"]),"platform_change":("no","yes"),"source_checked":("no","yes")}
            fs=''.join(field(k,SAMPLE_LABELS[k],"number" if k in ("count","denominator","frame_size") else "text",opts.get(k)) for k in SAMPLE_FIELDS)
            body+=f'<form method="post" action="/observatory/ingest">{hidden("csrf",nonce)}{hidden("protocol_id",p["id"])}{fs}{field("support","Soporte JSON agregado exacto (source, period_start, period_end, count, denominator, frame_size, definition_version)","textarea")}<button>Registrar observación congelada</button></form>'
        if p["candidate"]:body+='<h3>Candidato local (no enviado)</h3>'+details(p["candidate"])
        elif p["comparison"]["status"]!="ABSTAIN":
            body+=f'<form method="post" action="/observatory/review">{hidden("csrf",nonce)}{hidden("protocol_id",p["id"])}<label><input type="checkbox" name="confirm" required value="yes" style="width:auto"> Revisé fuente, licencia institucional y riesgo de reidentificación</label><button>Preparar candidato agregado local</button></form>'
        panels.append(f'<article><h2>{E(p["protocol"]["topic"])}</h2>{body}</article>')
    return _shell("Observatorio",f'<a href="/">Consola</a><h1>Observatorio S115.</h1><p>Protocolo previo, dos ventanas equivalentes, denominador y baseline ingenuo. No consulta ni escribe otros hubs.</p>{f"<p class=notice>{E(error)}</p>" if error else ""}<div class="grid">{create}<section>{"".join(panels) or "<p>Sin protocolos prerregistrados.</p>"}</section></div>')
