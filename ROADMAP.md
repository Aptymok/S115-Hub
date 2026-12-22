# S115 Signal Hub · Plan maestro
Objetivo: que una oportunidad real se convierta en una obra musical, un retorno verificable y un ingreso, sin confundir predicción con evidencia. El aprendizaje de campo permitido retroalimenta SFI; el material personal, privado y reservado queda en su cuenta.

## Ciclo
Observar mercado y mundo → identificar oportunidad con fuente y fecha → redactar propuesta → revisar comercialmente → contratar y registrar derechos → captar voz acústica → analizar fuente abonada → definir intención y proyección antes de intervenir → producir versiones comparables → escucha ciega y decisión artística → aprobar campaña → publicar bajo permiso → registrar costos, ingresos y retorno → contraste y aprendizaje SFI.
No se cierran ventas, resultados ni contratos por escribir borradores.

## Fases y criterio de cierre
| Fase | Entrega | Criterio de cierre |
|---|---|---|
| O00 Constitución | Repositorio privado, registro, consola, SDK MCP local y plan | Crear y recuperar registros, bloquear exportación y cruce privado; verificación local y commit main. |
| O01 Prospectos e ingresos | Reutilizar radar SFI público con alcance limitado, buscar estudios/agencias/editoriales audiovisuales, creadores, cantantes, cine independiente y marcas; evidencias, dedupe, contacto empresarial público, prioridad, oferta, cotización, siguiente acción. | 10 oportunidades reales verificadas y 3 propuestas diferenciadas listas para decisión. Primer ingreso solo cuando exista pago confirmado. No duplicar el radar. |
| O02 Identidad y derechos | OAuth, rol fundador/productor/artista/investigador/operador, MFA si proveedor lo permite, almacenamiento privado, RLS por cuenta, enlaces temporales, conservación y borrado. Master, composición, voz, licencias, plazo/territorio/compensación, revocación y entrenamiento en acuerdos verificables separados. | Dos cuentas con pruebas de aislamiento; una sesión autorizada, archivo con hash verificado, derecho de producción aprobado; negativo en solicitudes sin autorización. |
| O03 Estudio de audio | Consumir Studio MCP para ingestión análisis/producción, pipeline WAV/stems, control de calidad, cadena de versiones, presupuesto, proveedor/modelo, prompts, hashes, escucha ciega. Evaluar motor base de audio (p.ej. ACE-Step) previa revisión de licencia, hardware y calidad, sin prometer modelo propio. | Una canción de muestra real autorizada; original intacto, dos arreglos, mezcla, evaluación ciega por autor y recibos; cero gastos no autorizados. |
| O04 Observatorio SFI | Dataset institucional de señales permitidas públicas/licenciadas, muestreo, fuentes, denominador, fechas, intervalos, cobertura y cambios de plataforma. Reusar WorldSpect/WVS, MIHM, Felt World y FAD con contratos y recibos. | Una hipótesis prerregistrada, datos verificables, baseline ingenuo, ventana y contraste; límites y abstención. Subir al writer institucional los derivados aprobados, no PII. |
| O05 Contenido y canales | Adaptar pipeline SFI de borrador social y revisión MIHM/WorldSpect. Generador guiones, copy, artwork original, clips, música con derechos, calendario, review queue, Metricool/canales autorizados y correo SFI identificado. | Aprobación/versionado, 1 pieza en canal autorizado y evidencia externa de publicación; métricas posteriores por cuenta. No spam ni publicación automática sin política delegada. |
| O06 MCP remoto y agentes | OAuth por usuario con URL HTTPS, servidor MCP protegido, herramientas de lectura, drafts y propuestas primero; colas persistentes, idempotencia, presupuesto, control de permisos, registro del agente y retorno, interoperabilidad con ChatGPT y otros clientes compatibles. Usar gateway SFI existente para pares LLM, canal contextual mínimo/borradores. | Inicialización remota, autorización de dos roles y llamadas de extremo a extremo. Aislamiento, revocación, fallo de token y rechazo de escalación. Agente externo no puede mintar RETURN ni autoconcederse poderes. |
| O07 Corpus y entrenamiento | Separar master/derivados/datos públicos/licenciados, ledger de consentimiento verificable por finalidad (producción, investigación, entrenamiento, síntesis de voz, distribución), revisión licencias/modelos/privacidad, exclusión por defecto, retiro futuro y versionado del dataset. | Exportación dry-run reproducible que excluye toda obra o consentimiento insuficiente; revisión humana/jurídica; presupuesto y evaluación definidos antes de GPU. |
| O08 Operación sostenida | Consola única real: prospecto a propuesta, obra a campaña, pagos, seguimiento, agenda, bloqueos, agent runs, vínculos a SFI y resultados. Límites de costo, alertas, backup, recuperación y revisión mensual. | Segundo ciclo completo con ingreso verificado o negativa documentada y cambio de enfoque; funcionamiento no dependiente de una sesión de ChatGPT. |

## Agentes como funciones acotadas (no flota desplegada)
1. Radar comercial: busca organizaciones y necesidades expresas; verifica fuentes, evita datos sensibles, entrega propuestas de oportunidad.
2. Productor musical: convierte una intención y material autorizado en variantes; registra parámetros, presupuesto y artefactos.
3. Custodio de derechos: revisa evidencia contractual y consentimiento; no firma en nombre de nadie y no decide autoría por inferencia.
4. Observador cultural SFI: registra muestras, cobertura, ventanas y fuentes; solicita análisis con contrato válido; conserva incertidumbre.
5. Analista / director creativo: proyecta hipótesis y adapta la música al encuentro artista–contexto sin sacrificar intención creativa; contrasta baseline.
6. Editor y distribución: genera borradores multicanal y calendario; prepara envío/revisión; no publica sin permiso de canal/contenido.
7. Coordinador de operación: administra pendientes, reintentos acotados, presupuestos y recibos; separa propuesta de ejecución.
8. Par LLM externo: entrega lectura INFERRED con identidad de modelo, cápsula, versión y evidencia. No recibe PII o audio sin autorización específica y política del proveedor.

No duplicar agentes SFI ya registrados: verificar primero su definición, runtime, autoridad, herramientas, persistencia y resultados.

## Separación de información
- PRIVADA POR CUENTA: audios brutos, stems, contratos, contactos, métricas propias no autorizadas para investigación, conversaciones, datos identificativos, credenciales. Roles y políticas en base, no filtros de interfaz. 
- COMPARTIDA INSTITUCIONALMENTE: solo agregados no identificantes, fuentes públicas permitidas y derivados licenciados con finalidad SFI explícita. Incorporación por escritor canónico y revisión de procedencia; nunca acceso global a datos brutos.
- ENTRENAMIENTO: separado del uso de producción y del acceso a investigación; licencia/consentimiento granular, evidencia de origen, dataset manifest con exclusiones y versión, tratamiento de revocación futuro. Nada de scraping indiscriminado, clonación vocal sin permiso, ni entrenamiento en conversaciones/artistas no consentidos.
- Identidad personal, datos sensibles y datos de menores no se usan para perfiles, tendencias o segmentación individual. Agregación no equivale por sí sola a anonimización. Revisar reglas de plataforma y legislación aplicable antes de persistir y usar.

## Qué significa un porcentaje
Definir universo observable, periodo, fuente, algoritmo de muestreo, tópico y unidad. Ejemplo solo ilustrativo: de 400 videos muestreados según protocolo, 80 relacionados con música acústica = 20% de *esa muestra* (no del planeta). Comparar periodos equivalentes, deduplicar, cuantificar cobertura, sesgo y cambios de definiciones. Si no hay denominador, no publicar porcentaje. Una proyección necesita horizonte, método, M0, criterio de refutación y retorno. No sumar likes entre plataformas como si fueran equivalentes ni interpretar búsquedas/reproducciones como emoción. No prometer viralidad.

## Piloto prioritario
Una voz acústica autorizada y una necesidad comercial concreta. Elegir audiencia/canal con muestra permitida, declarar hipótesis de arreglo acústico vs híbrido, conservar el original, crear dos versiones de presupuesto controlado y escucha ciega. Definir medidas antes (p. ej. preferencia entre versiones, retención comparable y solicitudes de información, no un índice inventado). Revisar condiciones de publicación y consentimiento, observar resultados y decidir siguiente producción. Separar propiedad del máster, composición y permisos de síntesis/entrenamiento. 

## Estado O01 · 21 diciembre 2026
- Observado: código de radar ROOT, búsqueda web de fuentes originales de contratación y páginas comerciales, lotes importados localmente.
- 12 referencias reales registradas y 3 propuestas privadas preliminares: 4 solicitudes remuneradas publicadas, 6 canales potenciales y 2 restricciones. La disponibilidad de los anuncios y compatibilidad de material se deben revalidar antes de considerar una propuesta lista para enviar.
- Reproducido: importación sin duplicados, aislamiento lógico de cuenta, estado por antigüedad/fecha límite, retención de historial, restricción de catálogo generativo, unidad de cotización, consulta local MCP y consola HTTP. Informe SFI de prueba exclusivamente sintético.
- Falta ROOT vivo / permiso acotado, demo auditiva autorizada y envío humano autorizado; no se afirmó cliente confirmado, autonomía remota ni ingreso efectivo. O01 parcialmente ejercida, no cerrar ejecución SFI sin retorno.

## Estado O02 · 21-dic-2026
- Implementado local: sesión autenticada y revocable, roles S115 por cuenta, almacenamiento y descarga privada WAV/PDF, integridad SHA-256, historial por finalidad, revisión de producción declarada y revocación; MCP local con sesión de agente limitada, las acciones externas permanecen bloqueadas.
- Ejercido con dos cuentas y datos sintéticos: aislamiento de originales, derechos y registros; intento negativo de acceso intercuenta; retiro de declaración y bloqueo; prueba SDK de suplantación por variable de cuenta y suspensión.
- Pendiente: OAuth y almacenamiento remoto de S115, política RLS ejercida y verificada, primer original real y revisión documental real. No se modificó SFI/Supabase ni se provisionó una cuenta real. Véase [O02](O02-PRIVATE-STUDIO.md).

## Estado O03 · 21-dic-2026
- Laboratorio privado en la consola y MCP: preparación de solicitudes, permiso Studio diferenciado, verificación de original por hash y cliente OAuth dedicado para análisis/producción de objetos existentes; lectura posterior, versiones y escucha declarada. No nuevo extractor DSP.
- O03 implementado localmente y probado con respuestas simuladas; no cerrado en producción. No se activaron cuentas ni recursos remotos, no se efectuó análisis musical real, no se renderizaron dos versiones. No se cambió SFI. Véase [O03](O03-AUDIO-LAB.md) para operación, coste y límites. FAD/MIHM y observatorio cultural permanecen pendientes de invocación por capacidades autorizadas.

## Lotes O03 y O04 · 22-dic-2026 · rama qa/o03-integrity-batch-20261222
- O03: desarrollo local ampliado: guarda versiones WAV/mezcla/stems, control técnico PCM y SHA-256, linaje, presupuesto local y recibos declarados, escucha A/B aleatorizada con orden oculto, revalidación de identidad y presupuesto antes de mutaciones Studio. Se conserva el criterio operativo original, pendiente de un piloto musical real consentido y verificación Studio/autor/recibos. No se habilitó entrenamiento ni generación remota.
- O04: desarrollo local del observatorio: prerregistro prospectivo inmutable, dos ventanas comparables, soporte agregado con comprobación de hash, marco muestral, baseline ingenuo, contraste por umbral y abstención, revisión humana y candidato mínimo NOT_SENT. No se invocaron métodos ni escritor institucional; el piloto de datos reales sigue pendiente.
- QA de regresión e integración reproducible en `tests/`. Esto cierra el desarrollo local de estos dos lotes, no los criterios de cierre externo de la tabla. [O03](O03-AUDIO-LAB.md) · [O04](O04-OBSERVATORY.md).
