# O04 · Observatorio local S115

**Alcance:** implementación local en S115-Hub; no invoca otros hubs, no recolecta plataformas, no replica FAD/MIHM/Felt World/WorldSpect y no escribe en el writer institucional. No confundir evidencia sintética de QA con observación cultural.

## Operación

Desde consola, con rol productor o investigador, abrir Observatorio O04. Prerregistrar fuente HTTPS (sin credenciales, query o fragmento), base de uso, referencia privada de derechos, unidad, método de muestreo/deduplicación, definición versionada, ventanas base y objetivo disjuntas e iguales, fecha futura de inicio objetivo, tamaño y cobertura mínimos, dirección, umbral entero en puntos porcentuales, hipótesis, falsificador y límites. El protocolo queda congelado con SHA-256. El umbral numérico es el criterio de contraste ejecutable; la descripción humana no se interpreta automáticamente.

Cada ventana se registra después de que termine y no en el futuro. Introducir conteos, denominador, universo observable del marco (0 si desconocido), versión, cambio de plataforma, fecha de observación, revisión humana de origen y referencia privada. Aportar soporte agregado JSON de hasta 16 KB con los campos exactos:

```json
{"source":"https://example.invalid/aggregate","period_start":"2030-01-01T00:00:00+00:00","period_end":"2030-01-11T00:00:00+00:00","count":20,"denominator":100,"frame_size":110,"definition_version":"v1"}
```

Ejemplo sintético, no fuente real. Calcular SHA-256 de los bytes exactos del documento (p. ej. `python -c "import hashlib,pathlib;print(hashlib.sha256(pathlib.Path('soporte.json').read_bytes()).hexdigest())"`). Pegar contenido exacto y huella, incluyendo saltos finales si existen. El sistema verifica hash, estructura, fechas, fuente y conteos y guarda el soporte privado sin identidades ni filas individuales. La existencia del soporte **no** autentica la plataforma ni sustituye la revisión de licencia/validez de fuente. No se puede cambiar silenciosamente una observación ya congelada; se requiere un nuevo protocolo para nueva hipótesis.

## Contraste y abstención

Baseline ingenuo = persistencia de la proporción previa. Desviación en puntos porcentuales respecto a esa base. Se contrasta el umbral prerregistrado, sin redondear para la decisión; se comparte la cifra redondeada solo para lectura. No es inferencia causal, estimación poblacional, intervalo de confianza ni "porcentaje de sociedad". Se abstiene ante ventana faltante, denominador desconocido, muestra menor que el mínimo (>=30), cobertura desconocida/insuficiente, cambio de definición/plataforma o fuente no revisada. No compara plataformas ni extrapola una tendencia.

La revisión humana prepara únicamente un candidato local reducido para futura revisión del writer. Excluye cuenta, URL, texto libre, referencias privadas y evidencia bruta; solo base de uso pública autorizada o licenciada, taxonomía, ventanas y conteos, cobertura, contraste y umbral. Las celdas numerador/complemento menores a 5 bloquean la preparación (no garantizan anonimato). La base `account_authorized` puede contrastarse de forma privada pero no compartir institucionalmente. El candidato se identifica como NOT_SENT: no se ha comunicado ni canonizado. Las herramientas MCP solo consultan protocolos de la cuenta autenticada; no admiten revisión, scraping, emisión de hipótesis retrospectivas ni escritura externa.

## QA y cierre

`python -m unittest discover -s tests -v` valida prerregistro, soporte congelado y su huella, rechazo de fechas/fuentes/conteos incompatibles, umbral y baseline, abstención, aislamiento, candidato sin PII, roles, lectura HTTP y SDK MCP stdio. Los fixtures son sintéticos (example.invalid) y no se hacen consultas a otras plataformas/hubs. Se cierra el desarrollo local de O04; no se declara hipótesis de campo contrastada ni candidato publicado. Para cierre operativo siguen faltando datos públicos/licenciados reales revisados dentro del protocolo prospectivo y un writer autorizado; no se lo invocará mientras esté prohibido acceder a otros hubs.
