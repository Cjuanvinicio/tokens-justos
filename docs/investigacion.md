# Investigación: reducción del consumo de tokens en Claude Code y agentes similares

Fecha de la investigación: 24-11-2026. Autor: Investigador de recursos (equipo de agentes).
Alcance: inventario de lo que existe, documentación oficial, técnicas por impacto y mitos. Sin instalar ni ejecutar nada de terceros.

Confianza: media-alta. La documentación oficial se leyó directamente de las páginas de Anthropic (fecha de lectura 24-11-2026). Las cifras de ahorro de los repos de terceros son autodeclaradas y no las pude verificar de forma independiente, y las marco como tales.

Leyenda: [D] dato con fuente, [E] estimación mía, [S] supuesto por verificar.

---

## 1. Resumen en 3 líneas

1. El ahorro grande y de bajo riesgo ya viene de la propia plataforma y de hábitos: mantener la caché de prompts caliente (no cambiar modelo, esfuerzo ni herramientas a mitad de sesión), `/clear` entre tareas, CLAUDE.md corto, MCP diferido, modelo y esfuerzo adecuados, y subagentes con modelo barato. [D]
2. En una sesión de ejemplo de la documentación oficial, la salida del modelo es solo ~14% del coste, la lectura de caché ~51% y la escritura de caché ~34% [E, calculado sobre datos [D] de /usage], así que los estilos de respuesta tipo "caveman" tocan una parte pequeña del gasto, y su propio README admite que el ahorro frente a "Answer concisely" es de ~3%.
3. Los compresores de salida de comandos (RTK, context-mode) pueden ahorrar mucho en bytes de salida, pero meten hooks que ejecutan binarios de terceros: RTK tuvo un CVE de elusión de permisos (corregido en 0.42.2) y un issue de códigos de salida; context-mode usa licencia Elastic 2.0 y ejecuta código en un sandbox con red. Para un paquete propio conviene diseñar equivalentes pequeños, auditables y sin dependencias externas.

---

## 2. Documentación oficial (fuentes primarias)

### 2.1 Costes y contexto (página "Manage costs effectively")
Fuente: https://code.claude.com/docs/en/costs (leída 24-11-2026).

- Coste medio en despliegues empresariales: ~13 USD por desarrollador y día activo; 150-250 USD por mes; por debajo de 30 USD/día para el 90% de usuarios. [D]
- `/usage` muestra tokens de la sesión, línea `Prompt cache (main)` con porcentaje servido desde caché, fallos y si la caché está caliente (requiere v2.1.251+; causa probable del fallo desde v2.1.260). En planes de suscripción desglosa el uso por skills, subagentes, plugins y servidores MCP, y recomienda cambios cuando algo pasa del 10%. [D]
- Estrategias oficiales para reducir tokens [D]:
  - `/clear` entre tareas no relacionadas; `/compact` con instrucciones de enfoque; sección "Compact instructions" en CLAUDE.md.
  - Elegir modelo: Sonnet para la mayoría, Opus para razonamiento complejo, `model: haiku` en subagentes simples.
  - MCP: las definiciones de herramientas están diferidas por defecto; preferir CLIs (`gh`, `aws`...) a servidores MCP; desactivar servidores sin uso con `/mcp`.
  - Plugins de inteligencia de código para lenguajes tipados (menos lecturas de archivos).
  - Hooks de preprocesado: ejemplo oficial de PreToolUse que recorta la salida de `npm test`/`pytest`/`go test` a las últimas 100 líneas.
  - Mover instrucciones específicas de CLAUDE.md a skills (se cargan bajo demanda). Objetivo: CLAUDE.md por debajo de 200 líneas.
  - Esfuerzo: bajar `/effort` o limitar `MAX_THINKING_TOKENS` (solo en modelos con presupuesto fijo). En Opus 5.5, Sonnet 5.5, Haiku 5.5 y Fable no se puede desactivar el razonamiento.
  - Delegar operaciones verbosas a subagentes (el subagente consume tokens propios).
  - Prompts específicos, modo plan, corregir pronto con Esc o `/rewind`, dar objetivos de verificación.
- Los equipos de agentes usan ~7x más tokens que una sesión normal con teammates en modo plan. [D]
- Tokens en segundo plano: `/recap`, compactación en reposo (`idleCompaction`), sugerencias de prompt, tareas programadas `/loop`, mensajes entre sesiones y check-ins de `/goal` envían el contexto completo aunque no escribas. `CLAUDE_CODE_GOAL_CHECKIN_MINUTES=0` desactiva los check-ins. [D]
- Por qué sube el uso en sesiones largas: cada petición reenvía toda la conversación; el primer mensaje tras una pausa mayor que el TTL de caché la reprocesa entera; `/compact` es en sí una petición grande. [D]

### 2.2 Buenas prácticas oficiales: lo que ya no hace falta
Fuente: https://code.claude.com/docs/en/best-practices.md (secciones "Keep CLAUDE.md short", "Keep cost and context down", "What you can stop doing"; leída 24-11-2026).

- CLAUDE.md: solo lo que Claude no puede deducir del código (comandos de verificación, trampas, decisiones fuera del repo, cosas corregidas dos veces). No describir la arquitectura. [D]
- Si una regla no admite excepciones, hacerla hook o regla de denegación, no una línea de CLAUDE.md. [D]
- Mitos que la propia documentación desmonta [D]:
  - "Gestiona el contexto de forma agresiva": con ventana de 1M y compactación automática rara vez te quedas sin contexto; `/clear` sigue valiendo por coste y foco.
  - "Usa subagentes para proteger el contexto": cada subagente cuesta tokens extra; valen para paralelismo, ruido y revisión independiente.
  - "think hard / sé exhaustivo": el control correcto es el esfuerzo (`/effort`).
  - Poner IMPORTANTE o MAYÚSCULAS: hace que se aplique la regla en exceso.
- Tras dos correcciones fallidas, `/clear` y un prompt mejor, en vez de una tercera corrección. [D]

### 2.3 Caché de prompts en Claude Code
Fuentes: https://code.claude.com/docs/en/prompt-caching.md y https://platform.claude.com/docs/en/build-with-claude/prompt-caching (leídas 24-11-2026).

- TTL en Claude Code: suscripción dentro del plan, 1 hora para la conversación principal; clave API, nube o créditos de uso, 5 minutos. Subagentes, compactación, workflows y títulos: 5 minutos salvo que lo cambies. Controles: `promptCacheTtl` / `CLAUDE_CODE_PROMPT_CACHE_TTL` y `subagentPromptCacheTtl` / `CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL` (v2.1.242+). [D]
- Precios de caché (API): escritura 5 min = 1,25x, escritura 1 h = 2x, lectura = 0,1x del precio base; en Opus 5.5 y Sonnet 5.5 la lectura es 0,05x. [D] Fuente: https://platform.claude.com/docs/en/about-claude/pricing
- Jerarquía del prefijo: herramientas, luego sistema, luego mensajes; un cambio invalida ese nivel y los siguientes. [D]
- Acciones que INVALIDAN la caché [D]: cambiar de modelo (`/model`, `opusplan` al entrar/salir de plan, skills con `model:` distinto), cambiar el esfuerzo (en la mayoría de modelos; en Opus 5.5, Sonnet 5.5 y Haiku 5.5 no con API o suscripción), activar fast mode, conectar/quitar un servidor MCP sin tool search, denegar una herramienta entera sin tool search, compactar, acumular muchas imágenes, actualizar Claude Code.
- Acciones que MANTIENEN la caché [D]: editar archivos, editar CLAUDE.md a mitad de sesión (se recarga con `/clear`, `/compact` o reinicio), cambiar el modo de permisos, cambiar el estilo de salida, invocar skills y comandos, `/recap`, `/rewind`, lanzar un subagente. Los plugins con skills, comandos, agentes y hooks se añaden al final sin invalidar.
- Los subagentes no leen la caché del padre (prefijos distintos); un `fork` sí. [D]
- Compactación: usa un "fork seguro para caché"; con la caché caliente cuesta una fracción, tras una pausa larga se reprocesa todo. Mejor compactar en un corte natural que dejar que se dispare a media tarea. [D]
- Lecciones del equipo de Claude Code (30-04-2026): ordenar de estático a dinámico, actualizar por mensajes y no por el prompt de sistema, no cambiar de modelo a mitad de sesión (cambiar con un subagente), no añadir ni quitar herramientas (modo plan como herramienta, `defer_loading` para MCP), vigilar la tasa de aciertos como una métrica de disponibilidad. [D] https://claude.dev/blog/lessons-from-building-claude-code-prompt-caching-is-everything/
- Mínimos cacheables: 512 tokens en Opus 5.5, Sonnet 5.5, Haiku 5.5; 1.024 en Sonnet 5 y 4.6; 4.096 en Opus 4.5/4.6 y Haiku 4.5. [D] (relevante solo si se usa la API directamente)

### 2.4 `/compact`, auto-compact y contexto
Fuentes: https://code.claude.com/docs/en/context-window.md y https://code.claude.com/docs/en/model-config.md.

- Qué sobrevive a la compactación: CLAUDE.md raíz y reglas sin `paths`, memoria automática, descripciones de skills, hasta 5 archivos leídos (los que pasan de 5.000 tokens vuelven como referencia), cuerpos de skills invocadas con tope de 5.000 tokens por skill y 25.000 en total. Las reglas con `paths:` y los CLAUDE.md anidados se resumen y se recargan bajo demanda. [D]
- Consecuencia de diseño: poner lo más importante al principio de `SKILL.md`, porque el truncado conserva el inicio. [D]
- Ventana de auto-compact: `/autocompact 500k` o `--autocompact`, ajuste `autoCompactWindow` o variable `CLAUDE_CODE_AUTO_COMPACT_WINDOW`; mínimo 100K. Por defecto los modelos con 1M compactan a ~967K. [D]
- `CLAUDE_CODE_DISABLE_1M_CONTEXT=1` fuerza ventana de 200K. [D]
- Contexto de ejemplo "antes de escribir nada" (cifras ilustrativas de la documentación): sistema 4.200, memoria 680, entorno 280, nombres MCP 120, descripciones de skills 450, CLAUDE.md global 320 y de proyecto 1.800 tokens. [D] Para cifras reales, `/context`.
- Edición de contexto en la API (beta, `context-management-2025-06-27`): `clear_tool_uses_20250919` (disparo por defecto 100.000 tokens, conserva las 3 últimas) y `clear_thinking_20251015`; invalida la caché en el punto de borrado, por eso existe `clear_at_least`. Para conversaciones largas recomiendan compactación en servidor como estrategia principal. [D] https://platform.claude.com/docs/en/build-with-claude/context-editing

### 2.5 Subagentes, modelo y esfuerzo
Fuentes: https://code.claude.com/docs/en/sub-agents.md y https://code.claude.com/docs/en/model-config.md.

- Cada subagente tiene su propia ventana; solo vuelve el resumen. Cuenta contra los mismos límites de uso. Los subagentes personalizados que Claude lanza arrancan en segundo plano por defecto. Límite de 20 simultáneos y 3 niveles de anidamiento. [D]
- Campo `model`: `sonnet`, `opus`, `haiku`, `fable`, ID completo o `inherit`. Precedencia: parámetro por invocación, campo `model` de la definición, variable `CLAUDE_CODE_SUBAGENT_MODEL`, modelo de la conversación. `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1` (v2.1.257+) impone un único modelo a todos. [D]
- ALERTA de coste: el subagente integrado Explore usa Opus (alias `opus`) con suscripción, Console o gateway; solo `CLAUDE_CODE_SUBAGENT_MODEL` no cambia a Explore. Para abaratarlo hay que definir un subagente propio llamado `Explore` con `model: haiku`. [D]
- Explore y Plan no cargan CLAUDE.md ni git status; el resto sí (se puede evitar con `omitClaudeMd: true`). Descripciones de subagentes personalizados: aviso al pasar de 15.000 tokens combinados. [D]
- Campos útiles de frontmatter: `tools` / `disallowedTools`, `effort` (low a max), `memory` (carga las primeras 200 líneas o 25 KB de MEMORY.md), `skills` (inyecta el contenido completo de hasta 32 skills al arrancar: ojo, cuesta tokens). [D]
- Esfuerzo por defecto: `medium` en Opus 5.5, Sonnet 5.5, Haiku 5.5 y Fable 5.2; `high` en Opus 5, Sonnet 5 y Opus 4.8; `xhigh` en Opus 4.7. Un nivel por modelo; `max` solo de sesión salvo variable. [D]
- Precios (API, USD por millón de tokens, entrada/salida) [D] https://platform.claude.com/docs/en/about-claude/pricing:
  - Opus 5.5: 4 / 20; Sonnet 5.5: 2 / 10; Haiku 5.5: 0,10 / 0,50 (hasta 100K de prompt; por encima 0,50 / 2,50); Fable 5.2: 8 / 40.
  - La salida cuesta 5 veces la entrada en todos los modelos de esa tabla.
  - Tokenizador de modelos 4.7 y posteriores: ~30% más tokens para el mismo texto. Importa al medir ahorros comparando versiones.
  - Batch API: 50% de descuento (no aplica al uso interactivo de Claude Code).

### 2.6 MCP y herramientas diferidas
Fuente: https://code.claude.com/docs/en/mcp.md (secciones "Scale with MCP tool search" y límites de salida; leídas en la parte descargada).

- Tool search activo por defecto: solo nombres de herramientas e instrucciones de servidor entran en contexto al inicio; los esquemas se cargan bajo demanda. `ENABLE_TOOL_SEARCH=auto` o `auto:N` activa el modo por umbral (por defecto 10% de la ventana); `false` lo desactiva. `alwaysLoad: true` por servidor fuerza carga completa. [D]
- Límite de salida de herramientas MCP: aviso a 10.000 tokens, máximo por defecto 25.000 (`MAX_MCP_OUTPUT_TOKENS`); resultados de texto de más de 50.000 caracteres se guardan en archivo. [D]
- Descripciones de herramientas e instrucciones de servidor: tope 4.096 caracteres cargadas por adelantado y 16.384 cargadas por búsqueda (`CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH`). [D]
- Cambiar herramientas a mitad de sesión rompe la caché cuando tool search está desactivado. [D]

### 2.7 Skills y su peso en contexto
Fuente: https://code.claude.com/docs/en/skills.md (primeros 100.000 caracteres; la sección del presupuesto del listado no se leyó).

- Cada skill del listado añade su descripción al contexto en cada turno; descripción más `when_to_use` truncadas a 1.536 caracteres. El cuerpo solo carga al invocarse y permanece en la conversación. [D]
- `disable-model-invocation: true`: la descripción NO entra en contexto (solo invocación manual). `skillOverrides` permite `name-only` o `off`. [D]
- Mantener `SKILL.md` por debajo de 500 líneas y mover referencias a archivos de apoyo. [D]
- `model:` y `effort:` en el frontmatter se aplican solo a ese turno; el cambio de modelo rompe la caché de ese turno. `context: fork` ejecuta la skill en un subagente. [D]

### 2.8 Tareas en segundo plano
- Las tareas programadas de sesión, los check-ins de goals y los mensajes entre sesiones reenvían el contexto completo cuando la sesión está inactiva. Los comandos en segundo plano y subagentes siguen tras la compactación. [D] https://code.claude.com/docs/en/costs
- Hook oficial de ejemplo: se puede reescribir el comando con `updatedInput` en un PreToolUse (técnica que usan RTK y similares). [D]

---

## 3. Inventario de proyectos públicos (estado a 24-11-2026)

Las estrellas y descargas proceden de capturas de página del 24-11-2026; las páginas no mostraban fecha de la última confirmación en muchos casos. Todos los ahorros son autodeclarados salvo indicación.

### 3.1 Estilo de respuesta: familia "caveman"
| Dato | Detalle |
| --- | --- |
| Proyecto | JuliusBrussee/caveman. https://github.com/JuliusBrussee/caveman |
| Qué hace | Skill/plugin que hace las respuestas telegráficas; el código, rutas y errores quedan literales. Ahora incluye un proxy y modos de lectura reducida, enrutado automático de modelo, "blocks" y mantener la caché caliente. |
| Técnica | Reglas de estilo de salida (ASD-STE100), compresión de logs/JSON/CSV antes de leerlos, enrutado por modelo y esfuerzo. |
| Ahorro declarado | Cifras antiguas de ~65% (medio, rango 22-87%) en reseñas de terceros. El README actual es más modesto: `/caveman` ~3% más corto que "Answer concisely" y `/ultracave` ~35% más corto (n=10 preguntas, no repetido); 33,2% menos entrada por sesión en 6 tareas sintéticas. [D] |
| Ahorro verificado | Ninguno independiente. Un análisis de terceros lo estima en ~4% de una sesión completa de 100K, y otro reporta 15-25% real. [D, secundario] https://dev.to/andrew-ooo/caveman-review-the-claude-code-skill-that-cuts-65-of-tokens-2boe |
| Licencia | Apache-2.0 con archivo MIT presente; nombre y logo como marca. |
| Riesgos | Las reglas añaden ~1.160 tokens de entrada por petición. Telemetría activada por defecto (se desactiva con `caveman telemetry off` o `DO_NOT_TRACK=1`). Instaladores `curl | bash`. La parte "Auto" envía prompts y contexto a su nube. Producto de pago asociado. Calidad: el propio README cita que reescribir los prompts empeora las respuestas y por eso no los toca. |
| Forks | Shawnchee/caveman-skill, vadbosh/caveman y otros: sin verificar. |

Técnica clave que sí interesa: reglas de estilo concisas con código intacto. Dato clave en contra: el README admite que la ganancia sobre "sé conciso" es de ~3%.

### 3.2 CLAUDE.md "token-efficient"
- drona23/claude-token-efficient: un único CLAUDE.md que prohíbe aperturas aduladoras, resúmenes finales, repetir la pregunta y sugerencias no pedidas. Licencia MIT. Declara ~63% menos tokens de salida. InfoWorld (31-03-2026) informa de que no hay medición independiente, que el autor reconoce "con poco uso cuesta más de lo que ahorra" (el archivo se paga como entrada en cada mensaje) y que analistas esperan ahorros de una cifra en empresas. [D] https://www.infoworld.com/article/4152333/a-github-tinkerer-teaches-claude-to-talk-less-and-that-may-matter-more-than-it-seems.html
- Riesgo de calidad: se discute que pedir "ahorra tokens" puede producir análisis más superficiales. [D, secundario] (resultado de búsqueda; sin fuente primaria leída).

### 3.3 Compresores de salida de comandos
**RTK (Rust Token Killer)**, https://github.com/rtk-ai/rtk
- Qué hace: proxy de CLI; un hook PreToolUse reescribe `git status` como `rtk git status` y filtra la salida de más de 100 comandos. La salida cruda queda en archivo y hay `rtk bypass`. [D]
- Ahorro declarado: 60-90% en comandos habituales (ejemplo `cargo test` 94,2%); el propio README avisa de que cortar la salida no reduce el coste total en el mismo porcentaje; tokens estimados como bytes/4. Un tercero cita "hasta ~50%". [D]
- Licencia: binario `rtk` Apache-2.0 pero incluye `rtk-engine` bajo BUSL-1.1 (código disponible, con restricciones); existe una build `rtk-oss` solo Apache-2.0. [D]
- Actividad: ~87,7K estrellas, 945 issues abiertas (captura 24-11-2026). [D]
- Seguridad y fiabilidad (importante para un paquete propio) [D]:
  - CVE-2026-54555 / GHSA-7gxq-fvfc-g327: antes de la 0.42.2 un comando con prefijo permitido (p. ej. `git`) podía ocultar un segundo comando tras construcciones de shell no separadas; el hook devolvía `allow` y se ejecutaba sin confirmación. Publicado 23-06-2026, corregido en 0.42.2. https://api.osv.dev/v1/vulns/CVE-2026-54555
  - CVE-2026-55249: inyección de shell en el plugin OpenClaw (según agregadores; no verifiqué la versión corregida). https://www.rapid7.com/db/vulnerabilities/cve-2026-55249/
  - Issue #640 (auditoría de seguridad, cerrada como "not planned" el 20-09-2026): el código de salida podía ser 0 aunque `cargo test` fallase (el mantenedor indica que se arregló); el hook auto-aprueba lo que reescribe (clasificado informativo). https://github.com/rtk-ai/rtk/issues/640
  - Issue #582: un usuario afirma un aumento de coste del 18% porque la salida comprimida obliga a Claude a generar más; cifra sin verificar y el propio informe dice estar parcialmente generado con Claude. https://github.com/rtk-ai/rtk/issues/582
  - Existe otro paquete `rtk` no relacionado en crates.io (colisión de nombre).

**context-mode**, https://github.com/mksglu/context-mode
- Qué hace: plugin local para varios agentes; hooks interceptan lecturas, WebFetch y curl grandes y los redirigen a un sandbox (`ctx_execute`); la salida completa se indexa en SQLite FTS5 y se consulta por búsqueda. [D]
- Ahorro declarado: mediana de 99,4% de bytes de salida ahorrados sobre 36 filas de 10 KB o más (medido por el autor el 01-11-2026; los tokens son estimaciones a 4 bytes por token; las búsquedas ahorran menos, 77,2%). [D]
- Licencia: Elastic License 2.0 (código disponible, no OSI). [D]
- Riesgos: el código ejecutado por `ctx_execute` corre en tu máquina con red y tu entorno; hay producto de pago aparte; requiere Node 24.15 o superior. [D]
- Lo que no se mide: cuántas veces el modelo tiene que volver a pedir información (coste oculto).

### 3.4 Gestión de contexto y memoria
- **claude-mem** (thedotmack/claude-mem), 119,4K estrellas, Apache-2.0. Hooks en nueve eventos que lanzan un servicio local (Bun) con un agente "observador" que resume la actividad y la inyecta como índice en sesiones futuras (herramientas `search`, `timeline`, `get_observations`). El README no afirma un ahorro medido: dice que las filas del índice son ~50-100 tokens frente a 500-1.000 y que no es un ahorro de extremo a extremo; además avisa de que puede consumir "hasta un 100% más de uso de tu plan" con el observador de pago. Riesgos: la actividad de herramientas (lecturas de archivos, salidas) va a un modelo observador; analítica activada por defecto. https://github.com/thedotmack/claude-mem [D]
- **token-optimizer** (alexgreensh), ~3,1K estrellas, licencia PolyForm Noncommercial 1.0.0 (restringe uso comercial). Audita "ghost tokens", devuelve diferencias en relecturas, comprime salida de Bash, guarda y restaura checkpoints alrededor de la compactación. El propio README reconoce que de 24,8M de tokens "ahorrados", 14,97M son estimados y que no se ha hecho un estudio de calidad de extremo a extremo. https://github.com/alexgreensh/token-optimizer [D]
- **Skills sueltas en skills.sh**: `token-efficiency` (delphine-l), `token-optimizer` (varios autores), `skill-optimizer` (jnlei), `optimize-claude-md` (jamie-bitflight), `token-optimization` (claude-dev-suite): son guías o auditores pequeños; no revisé su contenido ni sus instalaciones. https://skills.sh/delphine-l/claude_global/token-efficiency [S]
- **Mem0**: reporta pasar de 13.700 a 445 tokens de memoria con su integración (cifra del proveedor). https://mem0.ai/blog/how-mem0-cut-claude-code-s-memory-footprint-by-97 [D, no verificado]

### 3.5 Monitores de uso
- **ccusage** (ryoppippi/ccusage), MIT, ~19,6K estrellas. Informes diarios, semanales, mensuales, por sesión y por bloques de 5 horas a partir de los archivos locales de 20 CLIs de agentes; salida JSON; `ccusage statusline` (beta). Telemetría opcional: como máximo un ping diario con versión, SO, arquitectura y un ID aleatorio; se desactiva con `ccusage telemetry disable` o `DO_NOT_TRACK=1`. Es una herramienta de medida, no reduce nada, pero es lo que hace falta para verificar cualquier otro ahorro. https://github.com/ryoppippi/ccusage [D]
- **Oficial**: `/usage` (con `Prompt cache (main)`, desglose por skills/subagentes/plugins/MCP y recomendaciones), `/context`, `/insights`, el objeto `prompt_cache` en la línea de estado y la exportación OpenTelemetry. https://code.claude.com/docs/en/costs [D]

### 3.6 Lo que no encontré
- No encontré un benchmark independiente y reproducible que compare varias de estas herramientas en la misma carga de trabajo. [D: ausencia tras las búsquedas hechas]
- No pude confirmar la fecha de la última versión de RTK, caveman, context-mode ni claude-mem (las páginas no la mostraban). [S]
- "headroom" no devolvió resultados relevantes. [D]

---

## 4. Técnicas ordenadas por ahorro esperado x riesgo de perder calidad

Escala de ahorro esperado (de la factura o del uso del plan): alto, medio, bajo. Riesgo de calidad: nulo, bajo, medio, alto. Los porcentajes son estimaciones mías [E] salvo cuando cito una fuente.

Base del razonamiento: en el ejemplo oficial de `/usage` (Sonnet 4.6: 1,2K entrada, 5,3K salida, 940K lectura de caché, 50K escritura de caché, 0,55 USD) salen aproximadamente 14% salida, 51% lectura de caché y 34% escritura de caché [E, cálculo propio con los precios publicados]. Es un solo ejemplo, no un promedio; conviene medir la propia distribución con `/usage` y ccusage.

| # | Técnica | Ahorro esperado | Riesgo de calidad | Evidencia |
| --- | --- | --- | --- | --- |
| 1 | No cambiar de modelo, esfuerzo, herramientas ni servidores MCP a mitad de tarea; mantener la caché caliente | Alto | Nulo | [D] prompt-caching oficial |
| 2 | `/clear` entre tareas sin relación (incluido `/clear` tras 2 correcciones fallidas) | Alto | Nulo | [D] costs y best-practices |
| 3 | Elegir modelo y esfuerzo por tarea (Sonnet o Haiku para rutina; Opus para diseño); `opusplan` con cuidado porque cada cambio rompe la caché | Alto | Bajo-medio | [D] model-config; [E] magnitud |
| 4 | Subagentes de lectura/exploración con `model: haiku` y redefinir `Explore` (por defecto Opus con suscripción) | Medio-alto | Bajo | [D] sub-agents |
| 5 | CLAUDE.md corto (por debajo de 200 líneas), solo lo no deducible; mover flujos específicos a skills | Medio (se paga en cada turno, aunque con caché a 0,05-0,1x) | Nulo | [D] costs |
| 6 | Skills con descripción corta, `disable-model-invocation: true` en las que solo se usan a mano, cuerpo menor de 500 líneas | Medio-bajo | Nulo | [D] skills |
| 7 | Hooks de filtrado propios y sencillos (recortar a las últimas N líneas, filtrar `ERROR`, preferir `grep` a leer el archivo) | Medio (según salida de comandos) | Bajo-medio: puede ocultar el contexto necesario | [D] ejemplo oficial en costs; [E] |
| 8 | Lectura parcial: leer con rango de líneas o buscar antes de abrir, no releer archivos ya leídos | Medio | Bajo | [E] sin cifra oficial; principio apoyado en [D] "prompts específicos" |
| 9 | Compactación enfocada y en momentos naturales (`/compact` con instrucciones, ventana de auto-compact menor para sesiones muy largas) | Medio | Bajo (se pierde detalle del historial) | [D] context-window |
| 10 | Desactivar servidores MCP sin uso, preferir CLIs, mantener tool search activo | Medio con muchos servidores | Nulo | [D] mcp, costs |
| 11 | Revisar tareas en segundo plano (loops, goals, mensajes entre sesiones, idle compaction) | Variable, alto si hay loops | Nulo | [D] costs |
| 12 | Estilo de respuesta conciso (reglas breves, sin relleno) | Bajo (~3-10% de la salida, que es una fracción del coste) [E] | Medio si se comprime demasiado | [D] README de caveman reconoce ~3% sobre "sé conciso" |
| 13 | Compresores de salida de terceros (RTK, context-mode) | Medio-alto en tareas con mucha salida de comandos [E] | Medio: errores perdidos, relecturas, y riesgo de seguridad por hooks | [D] issues y CVE |
| 14 | Memorias entre sesiones (claude-mem, similares) | Dudoso; puede aumentar el uso | Medio | [D] README de claude-mem |
| 15 | Bajar esfuerzo / limitar `MAX_THINKING_TOKENS` en todas las tareas | Medio | Medio-alto en tareas difíciles | [D] costs: el razonamiento se factura como salida |

Lectura práctica: las filas 1 a 6 y 10 a 11 dan el mayor retorno con riesgo nulo o bajo y casi todas son hábitos o configuración, no software. Un paquete propio de skills puede convertirlas en instrucciones accionables y en comprobaciones (auditoría de configuración, lista de verificación antes de cambiar de modelo, plantilla de CLAUDE.md). Las filas 7 y 8 son las únicas donde un hook propio aporta ahorro medible, y deben diseñarse con la regla de "ante la duda, no filtrar y pasar la salida completa".

---

## 5. Lo que NO funciona o es mito

1. **Comprimir el idioma hasta perder claridad ("modo cavernícola")**: ahorra poco (~3% sobre "sé conciso" según el propio README) y la salida es solo una fracción del coste. Para una persona que exige respuestas completas en español es un mal intercambio. No lo recomiendo por defecto; si se ofrece, solo como modo opcional que no toque el código ni los textos que ve la persona. [D+E]
2. **"Cuanto más corto, mejor calidad"**: la evidencia académica es mixta. Hay trabajos con mejoras con restricción de longitud (p. ej. LLaMA2-70b en GSM8K, de 36,01% a 41,07% con límite de 100 palabras) y otros donde los límites estrictos hunden a los modelos de razonamiento; un trabajo de 2026 concluye que el recordatorio de concisión reduce algo la calidad. Depende del modelo y la tarea. [D] https://arxiv.org/abs/2407.19825 , https://arxiv.org/pdf/2504.14350
3. **Los porcentajes de los README son ahorros de factura**: no lo son. Son ahorros sobre una parte (salida de comandos, bytes de un tipo de archivo) con estimaciones de bytes/4 y pruebas del propio autor. El README de RTK dice expresamente que cortar la salida no corta el coste total en la misma proporción. [D]
4. **"Un CLAUDE.md larguísimo con todas las reglas garantiza cumplimiento"**: la documentación oficial indica lo contrario (archivo corto, y lo que no admite excepciones va a hooks o reglas de denegación). [D]
5. **Las skills inflan el contexto**: solo cargan descripciones (con tope de 1.536 caracteres cada una); el cuerpo carga al invocarse. El coste real viene de muchas descripciones largas o de skills precargadas en subagentes. [D]
6. **Los subagentes siempre ahorran**: no. Cada uno envía sus propias peticiones, no leen la caché del padre, arrancan con 5 minutos de TTL y pueden ser más lentos. Valen para ruido, paralelismo y revisión independiente. [D]
7. **Cambiar a un modelo más barato a mitad de sesión ahorra**: puede salir más caro, porque cada modelo tiene su caché y se reprocesa todo el contexto. La propia guía del equipo de Claude Code lo dice y propone cambiar mediante un subagente. [D]
8. **Instalar cuantos más optimizadores, mejor**: los hooks se acumulan en cada llamada a herramienta, y varios intervienen la misma salida; además cada uno es superficie de ataque. Sin evidencia de que se sumen sus ahorros. [E]
9. **Las ventanas de contexto grandes eliminan la necesidad de limpiar**: el contexto se reenvía y se cobra en cada petición (a precio de caché mientras esté caliente, completo cuando expira). `/clear` sigue siendo la medida de más valor. [D]
10. **Desactivar el razonamiento para ahorrar**: en Opus 5.5, Sonnet 5.5, Haiku 5.5 y Fable no se puede desactivar. El control es el esfuerzo. [D]

---

## 6. Oportunidades

- **Auditoría de configuración**: ninguna herramienta pública que he visto audita de forma integrada CLAUDE.md, descripciones de skills, servidores MCP, subagentes sin modelo definido, variables de TTL y tareas en segundo plano a partir de lo que la documentación oficial recomienda. `/usage` ya recomienda cosas y `/context` sugiere optimizaciones, así que el hueco es el de una lista de comprobación ejecutable y local, con explicación y sin telemetría. [E, basado en que solo vi token-optimizer como equivalente, y con licencia no comercial]
- **Guía de caché**: las reglas de qué rompe la caché son extensas y poco conocidas; una skill que avise antes de acciones costosas (cambio de modelo, de esfuerzo, activar fast mode, `/compact` tras una pausa larga) tiene valor y riesgo cero. Ya existe un hook `PreModelSwitch` oficial para confirmar el cambio. [D] https://code.claude.com/docs/en/prompt-caching.md
- **Redefinir `Explore` con `model: haiku`** y fijar `CLAUDE_CODE_SUBAGENT_MODEL`: ahorro inmediato y sin código. [D]
- **TTL de subagentes**: con suscripción, el TTL por defecto de subagentes es de 5 minutos; `subagentPromptCacheTtl` a `1h` puede ayudar en flujos largos con pausas (coste de escritura 2x), por probar con medición. [D+S]
- **Modelos más baratos**: Sonnet 5 pasó a ser precio estándar de 2/10 USD (el aumento previsto del 1-09-2026 no se produjo) y Haiku 5.5 cuesta 0,10/0,50 USD por millón. Cambia la relación coste/calidad de los subagentes de tareas simples. [D] https://platform.claude.com/docs/en/about-claude/pricing
- **Medición**: `/usage` ahora muestra tasa de aciertos de caché (v2.1.251+), y existe el objeto `prompt_cache` para la línea de estado. Un monitor propio de caché en la línea de estado es posible con datos oficiales. [D]
- **Licencias**: varios de los proyectos populares tienen licencias con restricciones (BUSL-1.1 en el motor de RTK, Elastic 2.0 en context-mode, PolyForm Noncommercial en token-optimizer). Un paquete propio con licencia permisiva (MIT/Apache-2.0) es diferenciador. [D]

---

## 7. Alertas

1. **Seguridad de hooks de terceros**: un hook que reescribe comandos puede auto-aprobarlos. RTK tuvo un CVE por esto (corregido en 0.42.2, publicado 23-06-2026) y un issue sobre códigos de salida. Cualquier hook propio debe: no devolver nunca `allow` por sí mismo (dejar el flujo de permisos intacto), no reescribir comandos que contengan `;`, `&&`, `||`, `|`, `$(`, comillas invertidas o redirecciones, y pasar la salida completa ante cualquier duda. [D+E]
2. **Instaladores `curl | bash`** (caveman, RTK) y plugins que descargan binarios: ejecutan código sin revisar. Para el paquete propio, no instalar nada externo. [D]
3. **Telemetría activada por defecto** en caveman y claude-mem; ccusage envía un ping diario salvo que se desactive. [D]
4. **Envío de contexto a terceros**: la función "Auto" de caveman envía prompts y resultados de herramientas a su nube; claude-mem envía la actividad a un modelo observador; context-mode tiene un gateway de pago que registra sesiones. [D]
5. **Memoria o compresión que cuestan más de lo que ahorran**: claude-mem avisa de hasta un 100% más de uso con el observador de pago; el issue #582 de RTK afirma +18% de coste (sin verificar). [D]
6. **Nombres y versiones que cambian**: los alias `opus`, `sonnet`, `haiku` y `fable` apuntan a versiones distintas según la versión de Claude Code y el proveedor; la documentación cita v2.1.321 como la actual en el historial de versiones. Cualquier cifra de este informe puede caducar en semanas. [D]
7. **Explore con Opus por defecto** con suscripción: coste oculto si se lanzan muchas exploraciones. [D]
8. **El tokenizador de 4.7 en adelante genera ~30% más tokens** para el mismo texto: las comparaciones entre versiones de modelo no son directas. [D]
9. **Los skills con `skills:` en subagentes** inyectan el contenido completo de cada skill al arrancar. [D]
10. **Información con riesgo de estar desfasada**: las estrellas y cifras de los repos cambian a diario y varias reseñas de terceros que cité (por ejemplo la cifra de ~65% de caveman) corresponden a versiones anteriores del README.

---

## 8. Lo que no pude confirmar

- Fechas de las últimas versiones o commits de RTK, caveman, context-mode, claude-mem, token-optimizer (las páginas no las mostraban).
- Qué hooks concretos instala el plugin de caveman en Claude Code (el README no lo detalla; remite a INSTALL.md y SECURITY.md, que no leí).
- Si CVE-2026-55249 (plugin OpenClaw de RTK) tiene versión corregida; solo vi agregadores.
- El contenido real de las skills de skills.sh que cito (no las descargué ni las revisé).
- La sección del presupuesto del listado de skills (variable o porcentaje) por quedar fuera del tramo de página que leí; mirar en https://code.claude.com/docs/en/skills.md.
- Un benchmark independiente que compare estas herramientas en la misma carga de trabajo.
- Cuánto del uso real de la persona es salida frente a caché: se mide con `/usage` y ccusage en sus propias sesiones.

---

## 9. Implicaciones para el diseño del paquete propio (propuesta, a decidir por el equipo)

Basadas en lo anterior; no es lo que se me encargó investigar, pero lo condensa para quien decida.

1. Priorizar skills de **diagnóstico y buenas prácticas medibles** (filas 1 a 6, 10 y 11 de la tabla) antes que compresores: auditoría de configuración, guía de caché con aviso previo a acciones que la rompen, plantilla de CLAUDE.md corto, higiene de skills y de MCP, definición de subagentes con modelo barato, higiene de tareas en segundo plano.
2. Estilo de respuesta conciso **opcional y que preserve la claridad y el idioma**: reglas de relleno cero (sin adulación, sin repetir la pregunta) pero respuestas completas en español; nunca comprimir el contenido que la persona debe entender.
3. Si se incluye algún hook de filtrado: propio, de pocas líneas, solo para casos seguros (salida de tests, logs), sin tocar permisos, sin dependencias externas y con salida completa disponible en archivo.
4. Medir antes y después con `/usage` (línea `Prompt cache (main)`) y ccusage; no publicar porcentajes de ahorro que no hayamos medido.
5. Licencia permisiva y sin telemetría.

---

## Supuestos sin verificar

- Que las cifras de estrellas, descargas y versiones capturadas el 24-11-2026 siguen vigentes en los próximos días.
- Que el reparto de coste del ejemplo oficial (14% salida / 51% lectura de caché / 34% escritura de caché) se parece al de las sesiones reales de la persona.
- Que `subagentPromptCacheTtl=1h` compensa el coste de escritura 2x en sus flujos.
- Que las páginas que WebFetch resumió (resumidas por un modelo pequeño) reflejan fielmente el texto original; las cifras clave (CVE, precios, TTL) las contrasté con una segunda fuente cuando fue posible (OSV para el CVE).

## Fuentes

Oficiales de Anthropic (leídas 24-11-2026):
- https://code.claude.com/docs/en/costs
- https://code.claude.com/docs/en/prompt-caching.md
- https://code.claude.com/docs/en/context-window.md
- https://code.claude.com/docs/en/model-config.md
- https://code.claude.com/docs/en/sub-agents.md
- https://code.claude.com/docs/en/mcp.md
- https://code.claude.com/docs/en/skills.md
- https://code.claude.com/docs/en/best-practices.md
- https://platform.claude.com/docs/en/build-with-claude/prompt-caching
- https://platform.claude.com/docs/en/about-claude/pricing
- https://platform.claude.com/docs/en/build-with-claude/context-editing
- https://claude.dev/blog/lessons-from-building-claude-code-prompt-caching-is-everything/ (Thariq Shihipar, 30-04-2026)

Proyectos y análisis de terceros:
- https://github.com/JuliusBrussee/caveman y https://raw.githubusercontent.com/JuliusBrussee/caveman/main/README.md
- https://dev.to/andrew-ooo/caveman-review-the-claude-code-skill-that-cuts-65-of-tokens-2boe
- https://github.com/rtk-ai/rtk , https://github.com/rtk-ai/rtk/issues/640 , https://github.com/rtk-ai/rtk/issues/582
- https://api.osv.dev/v1/vulns/CVE-2026-54555 , https://www.rapid7.com/db/vulnerabilities/cve-2026-55249/
- https://github.com/mksglu/context-mode
- https://github.com/thedotmack/claude-mem
- https://github.com/alexgreensh/token-optimizer
- https://github.com/ryoppippi/ccusage
- https://github.com/drona23/claude-token-efficient y https://www.infoworld.com/article/4152333/a-github-tinkerer-teaches-claude-to-talk-less-and-that-may-matter-more-than-it-seems.html (31-03-2026)
- https://skills.sh/delphine-l/claude_global/token-efficiency y otras skills listadas en skills.sh (no revisadas en detalle)
- https://mem0.ai/blog/how-mem0-cut-claude-code-s-memory-footprint-by-97
- https://arxiv.org/abs/2407.19825 y https://arxiv.org/pdf/2504.14350 (efecto de límites de longitud sobre la calidad; solo resultados de búsqueda y resúmenes)
