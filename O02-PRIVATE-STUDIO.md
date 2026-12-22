# O02 · Identidad, originales y derechos

## Resultado
Se amplió la consola existente, no se creó otra aplicación ni otro motor SFI. O02 local: sesiones reales, expediente privado por cuenta, archivos originales/agreements, decisiones separadas por finalidad, revisión de producción local y revocación. No hay despliegue público, cuenta real creada, transferencia de derechos ni integración OAuth viva.

## Operación 
1. Operador del sistema local: `python hub.py provision-account --account local-operator --role producer`. Solicita una frase de contraseña única de 15+ caracteres de forma interactiva. No existe contraseña de fábrica. Se vincula al registro local O01; no concede ROOT.
2. Si se requiere una segunda cuenta: `python hub.py provision-account --account identificador-artista --role artist`. La identidad se limita al ámbito S115 local, no es una cuenta SFI.
3. `python hub.py console`, abrir http://127.0.0.1:8766. Las sesiones de navegador expiran tras 8 horas; login limitado, cierre y suspensión invalidan tokens. El servidor solo escucha loopback; no usar túneles ni publicar el puerto.
4. En **Originales y derechos privados** seleccionar WAV PCM (original), guardar PDF de evidencia y consultar expediente. Se valida WAV (PCM, canales y frecuencia acotados, no truncado), PDF por cabecera solamente, tamaño máximo de cada objeto; no se verifica contenido ni firma del PDF. Se guardan fuera de las rutas web, bajo UUID aleatorio, permisos de archivo locales y registro por cuenta. El hash se vuelve a comprobar antes de descargar o registrar revisión. No hay enlaces públicos ni pase automático de datos a SFI.
5. Declarar por finalidad y con evidencia/fecha de vigencia. Denegar o retirar permanece en el historial. Un productor puede registrar una revisión humana local de la producción de su propia cuenta, conservando la declaración anterior y su evidencia; requiere original intacto y declaración vigente. **No equivale a autorización legal verificada, consentimiento firmado ni permiso para llamar a un motor externo.**
6. MCP requiere sesión de agente separada de navegador (1 hora), obtenida con `python hub.py agent-session --account local-operator --session-file data/agent.session` y configurando `S115_AGENT_SESSION_FILE`. No guardar, imprimir, compartir ni subir este archivo; si existe, no se sobrescribe. El administrador local puede suspender una cuenta con `python hub.py suspend-account --account IDENTIFICADOR`. La suspensión invalida sesiones, no borra archivos.
7. Roles acotados: producer (operación propia completa); artist (grabaciones, proyecciones, calendario, señales y tareas propias); researcher (señales y tareas, candidatos agregados revisados); operator (prospectos, propuestas, calendario y tareas). Las descargas y derechos de originales están limitados a producer/artist de la cuenta. No hay acceso global del productor a otros artistas, asignaciones ni delegación intercuenta aún. El administrador del dispositivo tiene acceso al sistema de archivos; no es una barrera contra un administrador comprometido.

## Derechos: seis finalidades independientes
- Producción.
- Distribución.
- Investigación institucional.
- Entrenamiento IA.
- Síntesis de voz identificable.
- Titularidad del máster.

Una declaración no prueba derechos; no se transfieren por defecto al estudio. PDF conservado con hash no prueba que esté firmado ni identifica por sí mismo al titular. El estado de revisión local de producción no autoriza envío a SFI, publicación, comercialización, entrenamiento o síntesis. Las acciones externas conservan bloqueo absoluto; la eventual admisión exige verificación humana jurídica y condiciones específicas. La retirada es append-only y bloquea el estado vigente. No se concede permiso por un checkbox u orden de un agente.

## Integración futura sin duplicar SFI
Revisado en GitHub SFI: `src/integrations/auth/externalAuth.ts` restringe los tokens personales a rutas, con alcance Studio; `oauthConfig.ts` registra ámbitos y clientes; `src/studio/audio/audioStorage.ts` carga objetos y uploads con checksum. No copiar secretos de firma, credenciales ROOT, ni asumir que un token SFI es identidad S115. S115 conserva cuenta/consentimiento/operación propios. Tras seleccionar proyecto dedicado, conectar proveedor de identidad verificado y autenticar sujeto real del lado servidor; relación usuario→cuenta y asignación de roles administrada por servidor; servidor de objetos privado/RLS por cuenta y permisos por objeto, sin service role en cliente. Para análisis autorizado, usar Studio bajo su alcance de usuario y referenciar su objeto/recibo, sin replicar análisis. El registro de decisiones no debe salir de la cuenta sin un permiso específico y un canal de datos autorizado.

No se cambió Supabase ni SFI: el conector solicitó reautenticación, no se pudo determinar un proyecto S115 separado. No se generaron migraciones no verificadas ni se reservó infraestructura nueva. Criterio remoto pendiente: identidad y roles verificados en servicio dedicado, dos sesiones y pruebas RLS/storage/UI/MCP negativo, revocación, políticas de ciclo de vida, backup, TLS, auditoría y límites; después una primera grabación real aportada con permiso.

## Verificación local
16 pruebas unitarias de O00–O02, además de dos recorridos reales: HTTP (login, carga WAV/PDF sintéticos, descarga propia, rechazo 404 a una segunda cuenta, declaración y revisión) y SDK MCP (rol/cuenta por sesión, revocación, no confiar en variable de cuenta). Evidencia sintética exclusivamente: no existe producción, permiso jurídico o archivo de artista real ingresado.

## Referencias técnicas consultadas
- OWASP File Upload Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
- OWASP Session Management Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
- Supabase Auth: https://supabase.com/docs/guides/auth/architecture
- Supabase server-side user verification: https://supabase.com/docs/reference/javascript/auth-getuser
