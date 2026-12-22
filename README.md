# S115 · Signal Hub
**Operación musical independiente, inteligencia de SFI.**

Un solo registro de oportunidades, propuestas comerciales, grabaciones y derechos, hipótesis musicales, observaciones culturales, calendario y pendientes.

## Qué está ejercido
- Consola local con sesiones autenticadas, roles y búsqueda por cuenta; no hay contraseña predeterminada.
- Custodia local de originales WAV PCM (hasta 150 MiB) y documentos PDF (hasta 10 MiB), con SHA-256 comprobado, descargas privadas e historial de permisos por finalidad.
- SQLite persistente; deduplicación; referencias a prospectos y grabaciones validadas por cuenta.
- MCP stdio con SDK oficial: 20 herramientas, sesión de agente local separada y revocable; no acepta identidad por variable de cuenta.
- Ingreso privado de datos agregados; revisión humana separada y proyección intercuentas con campos limitados. No se sincroniza con SFI automáticamente.
- Revisión de derechos como declaraciones y referencias, no como evidencia de titularidad. Exportación para entrenamiento bloqueada.
- Adaptador de lectura del MCP público existente de SFI; no envía datos privados. Efectividad remota pendiente de verificación.
- No hay campañas, pagos, publicaciones, envíos, descargas de redes, modelos entrenados, servicio multiusuario ni OAuth remoto activados.

## Arranque (Python 3.12)
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python hub.py provision-account --account local-operator --role producer
python hub.py console
```
Abrir http://127.0.0.1:8766. La contraseña local debe tener al menos 15 caracteres; no se muestra al introducirla. La cuenta `local-operator` recupera la operación O01 previamente declarada. Solo máquina local, operador de confianza. 
```bash
python -m unittest discover -s tests -v
python hub.py overview
python hub.py agent-session --account local-operator --session-file data/agent.session
# PowerShell: $env:S115_AGENT_SESSION_FILE = "$PWD/data/agent.session"
# Linux/macOS: export S115_AGENT_SESSION_FILE="$PWD/data/agent.session"
python hub.py mcp
```

El cliente MCP que inicie procesos locales debe usar el directorio de este repositorio, el intérprete del entorno y argumentos `hub.py mcp`. Configurar `S115_DB` (ruta absoluta a SQLite) y `S115_AGENT_SESSION_FILE` (archivo secreto creado por el operador). Una variable de cuenta no concede acceso a MCP. **El sistema operativo es el administrador local:** quien posee acceso a archivos/SQLite puede leerlos; las sesiones separan el acceso de aplicación, no aíslan al administrador del dispositivo. No abrir el puerto a internet ni usar SQLite local como multiusuario productivo.

Para compartir una observación agregada dentro de esta instancia, el operador revisa fuente, licencias, privacidad, finalidad y riesgo de reidentificación antes de ejecutar:
```bash
python hub.py review-signal --signal-id ID --confirm-reviewed-privacy-and-source-rights
```
La revisión proyecta exclusivamente campos de taxonomía, ventana, conteos y proporción de la muestra. Rechaza base de uso desconocida, muestra menor a 30 o celdas menores a 5; estos umbrales son cautela inicial, no garantía de anonimato. No hay transporte a SFI ni dataset para entrenamiento.

No almacenar en GitHub archivos de artistas, credenciales, contratos reales ni claves. Las referencias de derechos deben apuntar a un almacén privado autorizado. Ver [plan de operación](ROADMAP.md) y [integraciones verificadas en código](INTEGRATIONS.md).

## Reutilización de la ficha de grabación existente
Abrir localmente [la ficha original](intake/S115_Ficha_Grabacion_Prototipo.html), seleccionar audio y exportar la ficha JSON. Conservar el JSON y audio en almacenamiento privado; **no subirlos al repo**. Importar solo metadatos de operación y huella de la ficha al hub:
```bash
python hub.py import-intake --intake-file /ruta/privada/S115_ficha_grabacion.json
```
La huella de la ficha permite contrastarla con el original; los detalles de intérprete, composición, licencia y condiciones permanecen en el documento privado. La importación no transforma declaraciones en autorizaciones ni concede titularidad. El puente SFI público intentado en esta sesión devolvió HTTPError: sin estado del mundo verificado.

## O01 — radar comercial, primera carga
La consola reutiliza la categoría de prospectos. El radar ordena solicitudes remuneradas publicadas, canales potenciales, candidatos pendientes y restricciones; cada candidato conserva procedencia, fecha, condición de IA, presupuesto si está declarado y siguiente acción. Una solicitud con observación de más de tres días se marca para revalidación; una fecha límite pasada se distingue. No se calcula probabilidad de venta.

Importación reproducible (sin comunicaciones ni coste):
```bash
python hub.py import-radar --radar-file research/O01-2026-12-21.json
python hub.py radar
python hub.py console
```
Manifiesto visto el 21 de diciembre de 2026: 12 señales (4 solicitudes de trabajo remunerado, 6 canales comerciales, 2 restricciones IA), 3 borradores condicionados a validación. Los importes son las cifras anunciadas o propuestas preliminares, no ventas. Upwork expresa sus costes en USD ([fuente oficial](https://support.upwork.com/hc/en-us/articles/211068028-How-to-pay-in-your-local-currency)). No redistribuir material del cliente ni enviar contactos fuera de canales autorizados.

El radar autónomo existente de SFI sigue siendo el motor de investigación: [ruta ROOT](https://github.com/Aptymok/system-friction/blob/main/src/app/api/root/agentic/prospect-radar/route.ts). Para incorporar un informe obtenido legítimamente por un operador ROOT, guardar el resultado autorizado y:
```bash
python hub.py import-sfi-radar --radar-file /ruta/privada/report.json
```
La compatibilidad fue ejercida con un informe sintético conforme a la estructura observada en código, no con una ejecución viva de ROOT. No se envían credenciales ROOT al hub, ni se incorporan los correos/borradores del informe. Solo candidatos con fuentes que coinciden exactamente con el informe, manteniendo su clase provisional y referencia de ejecución. La conexión ROOT solicitó reautenticación, por lo que la consulta en vivo aún no está cerrada. El primer lote es investigación web externa ejercida en ChatGPT, **no** un resultado de SFI.

MCP local agrega `s115_radar`, `s115_import_sourced_radar` y `s115_import_sfi_radar`. No confundir importación con búsqueda web en el servidor; no se instaló un segundo motor ni se habilitó ejecución remota. El archivo JSON es un manifiesto reproducible; la base local no se sincroniza con GitHub.

### O03 · Laboratorio de audio
Desde Originales y derechos, abrir Laboratorio de audio para preparar un análisis, musicalización o ajuste del máster en el Studio SFI existente. El audio debe existir en Studio y coincidir byte por byte (SHA-256) con el WAV original de S115. El nuevo permiso de análisis Studio es independiente de producción y de entrenamiento. MCP local incorpora `s115_prepare_audio_request` y `s115_audio_requests` (preparación/lectura, sin ejecución remota). Productor puede ejecutar una solicitud por CLI con conexión propia OAuth y confirmaciones de derechos y recursos; no se guarda el token. Ver [O03-AUDIO-LAB.md](O03-AUDIO-LAB.md). Implementación local, no conexión OAuth ni material real verificados.

### O03–O04 · Pilotos y observatorio local

En la consola autenticada, **Grabaciones y derechos → Laboratorio de audio → Versiones y QA O03** permite registrar WAV renderizados existentes, dos arreglos, mezcla y stems opcionales, con QA PCM, huellas, linaje, presupuesto/recibos declarados y escucha A/B. No genera audio ni habilita pagos/publicación. Ver [O03-AUDIO-LAB.md](O03-AUDIO-LAB.md).

**Observatorio O04** (productor/investigador) añade protocolos prospectivos congelados, soporte agregado privado con SHA-256, ventanas comparables, baseline de persistencia, abstención y candidato local minimizado. Ver [O04-OBSERVATORY.md](O04-OBSERVATORY.md). El MCP stdio incorpora `s115_audio_pilots` y `s115_observatory_protocols`, únicamente lectura de datos de la cuenta. Los cierres operativos externos siguen pendientes: no se realizó acceso a otros hubs.

QA reproducible: `python -m unittest discover -s tests -v` (Python 3.12, MCP 1.29.0). Incluye HTTP loopback real y sesión SDK MCP stdio; los WAV y muestras de investigación de prueba son sintéticos y temporales.
