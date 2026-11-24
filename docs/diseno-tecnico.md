# Paquete propio de optimización de tokens: mecánica y diseño

Especialista · 24-11-2026 · CLI instalada: **2.1.331** (el encargo decía 2.1.330; `claude --version` devuelve 2.1.331) [D]

Confianza: **alta** en el mapa de consumo, porque está medido sobre los 211 JSONL reales de `~/.claude/projects`, con
precios implícitos que cuadran al céntimo con los registros `cost-state`. **Media** en los ahorros, que son estimaciones
[E] hasta medir el "después" con el método del apartado 4.

Leyenda: [D] dato con fuente o medido · [E] estimación mía · [S] supuesto por verificar · **[APROBACIÓN]** requiere el sí
de la persona.

---

## 0. Conclusión en cinco líneas

1. El gasto **no** viene sobre todo del system prompt ni de los MCP, como se suele suponer. Viene de **sesiones
   principales enormes** (contexto medio de 296k tokens por turno y máximo de 919k) **que se reanudan con la caché
   fría** después de pausas de más de una hora, y de **subagentes largos**, sobre todo el Implementador [D].
2. Las herramientas de REA (263) y de Vercel (238) **no cargan sus esquemas**: van diferidas y solo entran sus nombres,
   unos 9-10k tokens en total [D]. Recortarlas ahorra poco (≈2-3 %) [E].
3. Las palancas grandes son la pausa sin reconstrucción, una ventana de autocompactación más baja, la delegación con
   modelo e informe acotados y no dejar entrar en el contexto salidas, imágenes ni PDF que no hacen falta.
4. Propongo un plugin `tokens-justos` con 7 skills, 2 hooks obligatorios y 1 opcional, un script de medición y un bloque
   de "reglas de bolsillo" para el CLAUDE.md global. Las reglas que deben cumplirse siempre van en el CLAUDE.md o en
   hooks, no en skills que dependan de que el modelo decida invocarlas.
5. Ahorro conjunto estimado: **35-55 % del consumo equivalente** sin pasar al estilo telegráfico [E]. Se verifica con el
   script antes y después.

---

## 1. Mapa de dónde se van los tokens en este entorno

### 1.1 Base medida

Periodo analizado: del 12-10 al 24-11-2026. Son 10 sesiones principales, 196 subagentes y 5.077 respuestas del modelo,
deduplicadas por `message.id` [D, script del apartado 4].

| Concepto | Tokens | Precio implícito Opus 5.5 (USD/Mtok) | Equivalente USD | % |
|---|---|---|---|---|
| Lectura de caché (`cache_read`) | 887 M | 0,20 | ≈ 179 | ≈ 36 % |
| Escritura de caché (`cache_creation`) | 32,4 M | 8 (TTL 1 h) / ≈5 (TTL 5 min) [E] | ≈ 220 | ≈ 44 % |
| Salida (incluye razonamiento y lo que se escribe con Write) | 4,17 M | 20 | ≈ 83 | ≈ 17 % |
| Entrada sin caché | 0,01 M | 4 | ≈ 0 | 0 % |
| **Total** | | | **≈ 480-525** | |

- **Precios implícitos [D].** Con 4 / 20 / 0,20 / 8 USD por millón (entrada / salida / lectura de caché / escritura de
  caché a 1 h), varios registros `cost-state` de los JSONL cuadran exactamente. Ejemplo: 9.262 in + 48.373 out +
  10,31 M cr + 189.081 cw = 4,5795 USD, idéntico al `costUSD` registrado. La escritura a 5 min de los subagentes no se
  pudo ajustar; uso ≈1,25× la entrada (≈5 USD) [E].
- **Plan de suscripción.** La sesión usa OAuth y TTL de 1 h en el hilo principal [D], así que estos USD no se facturan.
  Sirven como peso relativo del consumo frente a los límites del plan. Que los límites pesen igual que el coste es un
  supuesto [S].
- Hilo principal: ≈301 USD equivalentes, **contexto medio de 296k tokens por turno** [D].
- Subagentes: ≈180-225 USD equivalentes, contexto medio de 100k por turno [D].

### 1.2 Entrada fija por petición (el "prefijo")

Medida en el registro `api-request-shape` de la sesión actual [D]:

| Pieza | Tamaño | Comentario |
|---|---|---|
| System prompt (3 bloques) | 24,6k car | Incluye la guía de memoria automática |
| Herramientas no diferidas (≈25) | 84k car | **Artifact: 37k car (≈9k tokens)** por sí sola; Agent, AskUserQuestion, ScheduleWakeup, Bash… |
| **Subtotal sistema + herramientas** | **≈28,7k tokens** | Cuadra con los `cache_read` de 28.768 que aparecen en cada turno frío [D] |
| Nombres de herramientas diferidas | 578 nombres, 31,7k car ≈ 9-10k tokens | Vercel 238, Notion 65, otros conectores de claude.ai, Supabase 24, Chrome 22… Los prefijos `mcp__<uuid>__` encarecen cada nombre |
| Listado de skills | ≤1 % de la ventana (`skillListingBudgetFraction` 0,01) [D docs] | 24 skills, 7,5k car de descripciones; razonable |
| CLAUDE.md global + MEMORY.md | 2,3k + 1,6k car ≈ 1k tokens | Despreciable |
| Instrucciones de MCP (REA, Supabase…) | ≈ 1-2k tokens | |
| **Primer turno de una sesión principal** | **57-73k tokens** [D] | |
| **Primer turno de un subagente** (mediana) | **7,4k tokens** [D] | equipo-* entre 6 y 15k; general-purpose ≈23k; forks ≈60k |

Peso en el total: 1.963 turnos principales × ≈45k × 0,20 USD/M ≈ 18 USD, más su parte de las reconstrucciones. Queda
en un **4-6 % del total** [E]. Merece higiene, pero no es un foco principal.

### 1.3 Contenido que entra en la conversación y se queda

Resultados de herramientas en todas las sesiones y subagentes [D]:

| Herramienta | Llamadas | Volumen | Observación |
|---|---|---|---|
| Read de imágenes | 224 | 59 M car en base64 | En tokens son ≈1,5-5k por imagen según resolución (fórmula ≈ ancho × alto / 750) [D docs de visión; tope en Opus 5.5 S] |
| Read de PDF | 13 | 11,9 M car | Cada página entra como imagen más texto |
| Read de texto | 315 | 4,7 M car ≈ 1,2 M tokens | **Solo 32 con offset o limit**; 83 lecturas de más de 20k car suman 2,8 M car |
| Bash | 3.527 | 8,3 M car ≈ 2 M tokens | 482 salidas de más de 5k car son el 67 % del volumen |
| WebSearch / WebFetch | 339 / 390 | 1,25 M / 0,66 M car | WebFetch ya llega resumido; está bien |
| claude-in-chrome (`browser_batch`, `computer`) | 12 | 0,9 M car | Media de 66-79k car por llamada (capturas) |

**El multiplicador de permanencia** es la mecánica clave para el equipo [E, derivada de los precios [D]]. Un token que
entra en el hilo principal se paga una vez al escribirlo (8 USD/M) y otra vez en cada turno siguiente hasta la próxima
compactación (0,20 USD/M por turno).

- Con ≈200 turnos restantes, su coste total es ≈ 8 + 200 × 0,2 = **48 USD/M, unas 6 veces la escritura**.
- Además se reescribe en cada reanudación en frío.
- Por eso 1 M tokens de salidas innecesarias en el hilo principal cuestan del orden de 50 USD equivalentes, y en un
  subagente corto mucho menos. **Lo que no hace falta en el hilo principal debe quedarse en un subagente o en un
  archivo.**

### 1.4 Compactaciones y roturas de caché

- **Compactaciones**: 9 en total (2 manuales a 920k y 783k, y 7 automáticas entre 213k y 400k). **Ninguna por
  inactividad** [D]. Eso pese a que `idleCompaction` viene activada por defecto y se aplica a partir de 200k tokens tras
  ≈1 h con TTL de 1 h [D docs].
- **Roturas.** Se miden como turnos que reescriben en caché más de 40k tokens y más de lo que leen [D]:
  - Sesión 42ceb4ad: 43 roturas que reescriben 11,5 M tokens, el **81 % de todas sus escrituras**. 39 de ellas (10,8 M)
    llegan **tras pausas de 60 minutos o más**.
  - Sesión b205cd59 (la actual): 7 roturas con 2,7 M tokens, el 79 % de sus escrituras. Todas tras pausas de más de
    1 h: 475k el 22-11, 541k y 639k el 23-11, **694k hoy a las 13:06**.
  - Dos sesiones "copia" en el scratchpad arrancaron escribiendo 415k y 426k de golpe (≈3,4 USD cada una) [D].
- **Coste por reanudación.** Reanudar una sesión de 700k con la caché fría cuesta ≈ 700k × 8 USD/M ≈ **5,6 USD
  equivalentes, lo mismo que ≈40 turnos normales** [E].
- **Subagentes**: usan TTL de 5 min [D, `ephemeral_5m` = 100 % de sus escrituras; docs]. Sus reescrituras grandes suman
  2,7 M, de las que 1,9 M llegan tras pausas de más de 5 min, típicamente esperando una compilación o una descarga larga
  [D].

### 1.5 Salida

- 4,17 M tokens de salida (≈83 USD, 17 %) [D]. Los subagentes producen 2,61 M y el hilo principal 1,62 M.
- Incluye el razonamiento (no se puede desactivar en Opus/Sonnet 5.5, solo se modula con el esfuerzo [D docs]) y todo
  el contenido que se escribe con Write. Un documento de 30k car escrito dos veces (borrador en el chat y luego en el
  archivo) es salida doble.

### 1.6 Los 5 mayores focos (por peso equivalente)

| # | Foco | Peso medido | Palanca |
|---|---|---|---|
| 1 | **Subagentes largos**: Implementador ≈117 USD (42 ejecuciones, 43 turnos de media, ≈113k de contexto medio); general-purpose ≈41 USD (6 ejecuciones a 6,8 USD cada una, en Opus por herencia) | ≈ 37-43 % | Delegación económica, una fase por ejecución, `maxTurns`, modelo explícito |
| 2 | **Reanudaciones con la caché fría** en el hilo principal: ≈15 M tokens reescritos | ≈ 24 % | Pausa sin coste, aviso de caché fría, diagnóstico de `idleCompaction` |
| 3 | **Contexto principal gigante releído en cada turno**: 581 M de lectura con 296k de media | ≈ 23 % | Ventana de autocompactación de 250-300k, `/clear` entre temas, menos turnos (llamadas en paralelo) |
| 4 | **Salida y razonamiento** | ≈ 17 % | Respuesta justa (completa, sin duplicar) y esfuerzo por tarea |
| 5 | **Lecturas y salidas sin filtrar** (Read completo, imágenes y PDF, Bash largo) que se quedan en contexto | ≈ 10-15 % de forma indirecta, por el multiplicador | Lectura quirúrgica, salida filtrada, hooks |

Fuera del top 5: el prefijo fijo y los nombres de MCP (4-6 %), y las tareas programadas y los mensajes entre sesiones
(10 disparos de `scheduled_task_fire` en 42ceb4ad, cada uno con el contexto completo [D]).

---

## 2. Paquete propuesto: plugin `tokens-justos` (7 skills, hooks y script)

### 2.1 Principios de diseño (cómo lo haría un experto)

1. **Hábitos en CLAUDE.md, procedimientos en skills, garantías en hooks.** Una skill solo entra en juego si el modelo
   decide invocarla, así que no es fiable para reglas que deben cumplirse antes de *cada* Read o Bash. Cada skill
   tiene, por tanto, una "regla de bolsillo" de 1-2 líneas para el CLAUDE.md global (≈400 tokens en total), que llega
   también a los agentes `equipo-*`: los subagentes propios cargan CLAUDE.md [D docs sub-agents]. El detalle vive en la
   skill y la garantía en un hook.
2. **Nada de `model:` en el frontmatter de skills que corren en el hilo principal.** Cambiar de modelo en mitad de una
   sesión de 500k la reescribe entera [D docs prompt-caching]. Solo `auditoria-consumo` lleva modelo, porque usa
   `context: fork` y el modelo se aplica al subagente [D docs].
3. **Descripciones cortas**, de 200-300 car, con los disparadores al principio. Las 7 suman unos 2k car de listado.
4. **Activar el plugin no rompe la caché**, porque sus skills y hooks se añaden al final [D docs]. Aun así, conviene
   instalarlo entre sesiones.
5. **Sin pérdida de información.** Todo lo que se recorta (salida de Bash, imagen reducida) deja la versión completa en
   un archivo con su ruta. La calidad no depende de lo recortado.
6. **Respuestas completas en español.** Ninguna skill impone el estilo telegráfico; se ahorra quitando duplicados, no
   claridad.

Estructura propuesta, como repo privado `Cjuanvinicio/tokens-justos`, clonado en `~/claude-mods/tokens-justos`:

```
tokens-justos/
  .claude-plugin/plugin.json
  .claude-plugin/marketplace.json        (marketplace de directorio propio, como usage-monitor)
  skills/
    pausa-sin-coste/SKILL.md
    contexto-acotado/SKILL.md
    lectura-quirurgica/SKILL.md
    salida-filtrada/SKILL.md
    delegacion-economica/SKILL.md
    respuesta-justa/SKILL.md
    auditoria-consumo/SKILL.md
  hooks/hooks.json                        (UserPromptSubmit + PreToolUse(Read); PostToolUse(Bash) desactivado por defecto)
  scripts/consumo_tokens.py               (apartado 4)
  scripts/aviso_cache_fria.py
  scripts/reducir_lectura.py              (imágenes y PDF)
  scripts/filtrar_salida.py               (opcional)
  reglas/claude-md-bolsillo.md            (bloque para pegar en ~/.claude/CLAUDE.md)
  tests/fixtures/*.jsonl                  (JSONL sintéticos, sin datos reales)
  README.md
```

Notas de entorno [D]: en el miniserver hay `python3` con PIL 12.1 y `pdftotext`, pero **no** `jq`, `rg` ni ImageMagick.
Los hooks irán en Python para no añadir dependencias. Antes del primer push, gitleaks sobre el historial, y la carpeta
se añade a los PATHS de restic (regla de repo y respaldo).

### 2.2 Las 7 skills

#### 1. `pausa-sin-coste`, más el hook `aviso-cache-fria` (prioridad 1)

- **Disparo (skill).** "me voy", "lo dejo por hoy", "seguimos mañana", "pausa", "voy a comer", el fin de una fase, o
  cuando el contexto supere 150k y la persona anuncie que se va.
- **Instrucciones clave.**
  1. Escribe un **traspaso** de 40-60 líneas en el proyecto (o en `~/equipo/traspasos/AAAA-MM-DD-<tema>.md`) con:
     estado, decisiones tomadas, archivos tocados con rutas, pendientes en orden, preferencias de la sesión (incluida
     "respuestas completas en español"), comandos de verificación y el siguiente paso exacto.
  2. Dile a la persona, con cifras: "La caché está caliente. Si ejecutas ahora `/compact Conserva: …` cuesta ≈X. Si lo
     dejas así, la vuelta reescribe ≈Y". Alternativa: `/rename` + `/clear` y, al volver, "lee <traspaso>".
  3. No sigas trabajando "para dejarlo listo" si eso añade contexto que no se va a usar.
- **Hook `aviso-cache-fria` (UserPromptSubmit).**
  - Lee `transcript_path`, toma el último turno del modelo con `usage` (contexto = in + cw + cr) y su marca de tiempo.
  - Si la pausa es de 58 min o más **y** el contexto de 150k o más, bloquea **una vez** con `decision: "block"` y un
    `reason` visible para la persona [D docs hooks]: "Caché caducada (pausa de N min). Continuar reescribe ≈Yk tokens
    (≈Z turnos normales). Opciones: 1) `/compact <foco>` (reprocesa el historial a precio de entrada, ≈la mitad, y deja
    un contexto pequeño); 2) sesión nueva leyendo el traspaso; 3) reenvía el mismo mensaje antes de 10 min para
    continuar tal cual".
  - Guarda una marca por sesión para no bloquear dos veces.
  - El prompt bloqueado se borra del contexto [D docs], así que reenviarlo es la confirmación.
  - Si se ha producido una compactación por inactividad, el contexto ya será pequeño y el hook no salta.
- **Ahorro [E].** 60-80 % de las reconstrucciones, ≈15-20 % del total. Compactar en caliente a 700k cuesta
  ≈700k × 0,2/M + resumen ≈ 0,3-0,5 USD frente a 5,6 de reconstrucción.
- **Riesgo de calidad.** El resumen pierde matices. Se mitiga con el traspaso escrito por el propio modelo y con la
  sección `# Compact instructions`.
- **Verificación.** `consumo_tokens.py --roturas` antes y después: el total reescrito tras pausas de 60 min o más debe
  bajar más de un 60 % en 2 semanas con un uso parecido.

#### 2. `contexto-acotado` (prioridad 1)

- **Disparo.** Cambio a un tema no relacionado en una sesión larga, contexto por encima de 250k (lo muestra el mod
  usage-monitor), fin de fase o callejón sin salida.
- **Instrucciones clave.**
  - **Un tema por sesión**. Ya existe el reparto principal / secundario / miniserver; hay que respetarlo de verdad, con
    `/rename` + `/clear` al cambiar de tema.
  - `/compact <qué conservar>` en las pausas naturales, nunca a mitad de una tarea.
  - `/rewind` en vez de compactar cuando se abandona un camino, porque vuelve a un prefijo ya cacheado [D docs].
  - **No cambiar de modelo, de `/fast` ni de servidores MCP en mitad de una sesión grande.** Cada modelo tiene su caché
    [D docs]. El cambio de esfuerzo sí es seguro en Opus/Sonnet 5.5 con suscripción [D docs].
  - Tareas recurrentes (cron, `ScheduleWakeup`) fuera de sesiones gordas: cada disparo envía el contexto completo
    [D docs costs]. Mejor una sesión pequeña o un timer del sistema.
  - Herramientas: preferir la CLI (`gh`, `vercel`, `supabase`) a su MCP cuando hagan lo mismo [D docs costs].
    ToolSearch con nombres exactos (`select:`) para no traer definiciones de más.
- **Ajustes asociados [APROBACIÓN]:** `autoCompactWindow` y la sección `# Compact instructions` (apartado 3).
- **Ahorro [E].** Con la ventana a 300k, el contexto medio principal pasaría de ≈296k a ≈130-150k: **−40-50 % de las
  lecturas de caché principales** (≈10 % del total), y cada reconstrucción quedaría limitada a ≈300k.
- **Riesgo.** Más compactaciones automáticas, que pueden caer a mitad de una tarea. Se mitiga con las instrucciones de
  compactación y con expedientes y traspasos como memoria del proyecto.
- **Verificación.** Columna `ctx.max`, número de compactaciones y `cache_read / turnos` por sesión con el script, más
  una revisión cualitativa: ¿hubo que repetir algo tras compactar?

#### 3. `lectura-quirurgica` (prioridad 2)

- **Disparo.** Cualquier exploración de código, documentos, logs, PDF o imágenes. La regla de bolsillo del CLAUDE.md la
  hace siempre activa.
- **Instrucciones clave.**
  1. Primero localizar: Grep con `-n` y `head_limit`, o Glob. Después leer con Read `offset`/`limit` ±40 líneas
     alrededor del resultado.
  2. Read completo solo si el archivo tiene menos de ≈300 líneas o se va a reescribir entero.
  3. No releer un archivo tras editarlo, porque el harness ya sigue su estado.
  4. PDF: `pdftotext -layout f.pdf - | grep -n …` o Read con `pages` acotado. Evitarlos enteros: 13 lecturas sumaron
     11,9 M car.
  5. Imágenes: solo si hace falta un juicio visual. Para comprobar una web, mejor `get_page_text` o el DOM que una
     captura (66-79k car por llamada).
  6. **Varias lecturas independientes en una sola ronda de herramientas.** Cada ronda extra en el hilo principal relee
     todo el contexto: a 296k son ≈0,06 USD por ronda [E].
  7. Material grande que van a usar varios agentes: lo resume uno (Investigador) en un archivo y los demás leen el
     resumen.
- **Hook `reducir-lectura` (PreToolUse, matcher `Read`).**
  - Imagen de más de 1.600 px de lado mayor o de más de 1,5 MB: genera con PIL una copia a 1.280 px en el scratchpad y
    devuelve `updatedInput` con esa ruta [D docs: PreToolUse admite `updatedInput`]. El original no se toca.
  - PDF: el hook no interviene (Read ya exige `pages` en los PDF de más de 10 páginas). En la versión construida no existe ningún `deny`.
  - Excepción: `TOKENS_JUSTOS_HIRES=1` o rutas de `diseno/`, para el Diseñador cuando la fidelidad importa.
- **Ahorro [E].** −50-70 % de tokens por imagen; −40-60 % del volumen de Read de texto. En conjunto, ≈5-8 % del total
  por el multiplicador de permanencia.
- **Riesgo.** Perder un detalle visual fino o leer un fragmento sin contexto. Se mitiga con la excepción hires y con la
  regla "si el fragmento no basta, amplía el rango; no leas el archivo entero a ciegas".
- **Verificación.** `consumo_tokens.py --herramientas`: car medios por Read y proporción de lecturas con rango (hoy
  32/315).

#### 4. `salida-filtrada` (prioridad 2)

- **Disparo.** Comandos con salida potencialmente larga: compilaciones, tests, `docker logs`, `journalctl`,
  instaladores, `git log`, `find`, `curl` de APIs, y resultados de MCP como REA o el navegador.
- **Instrucciones clave.**
  - Medir antes de volcar: `wc -l`, `| head -n 40`, `| tail -n 60`.
  - Filtrar por señal: `grep -E -i 'error|warn|fail'`, `--quiet`, `--porcelain`, `git log --oneline -n 20`,
    `docker logs --tail 100`, `journalctl -n 50 --no-pager`, `python3 -c` para extraer campos de un JSON (no hay `jq`).
  - Instaladores: `-q` y solo el código de salida.
  - Errores: la última aparición más 20 líneas de contexto, no el log entero.
  - En MCP: pedir paginación y campos concretos, y en REA usar la evidencia exportada en lugar de volcar el
    pseudocódigo completo.
- **Ajuste asociado [APROBACIÓN]:** `bashOutputMaxChars: 15000`, frente a 30.000 por defecto. Lo que pasa del límite se
  guarda en un archivo y Claude recibe una vista previa y la ruta [D docs], sin pérdida.
- **Hook opcional `filtrar-salida` (PostToolUse, matcher `Bash`, desactivado de serie).**
  - Solo si stdout supera 8k car: elimina barras de progreso y líneas repetidas, conserva las líneas con
    error/warn/fail y las 60 últimas.
  - Guarda la salida completa en el scratchpad y añade "[tokens-justos: N líneas omitidas; completa en <ruta>]".
    Devuelve `updatedToolOutput` con la forma `stdout` / `stderr` / `interrupted` / `isImage` [D docs].
- **Ahorro [E].** Hoy 482 salidas de más de 5k car suman 5,5 M car. Recortar ≈3 M car (≈0,8 M tokens) supone ≈3-5 % del
  total.
- **Riesgo.** Esconder justo la línea que importa. Se mitiga guardando la salida completa con su ruta y con tests del
  filtro sobre salidas reales anonimizadas.
- **Verificación.** Media de car por Bash con `--herramientas` y ausencia de repeticiones del mismo comando sin filtro.

#### 5. `delegacion-economica` (prioridad 1, el foco más caro)

- **Disparo.** Antes de cada llamada a Agent (incluidas las de fuera del equipo) y al planificar una fase de
  implementación.
- **Instrucciones clave.**
  - **Cuándo delegar.** En operaciones de mucho volumen y poco resultado: logs, investigación web, barrido de muchos
    archivos, verificaciones con capturas. El subagente devuelve como máximo 15 líneas y rutas.
  - **Cuándo no delegar.** Tareas de menos de 3 llamadas a herramientas o que necesitan el contexto que ya está en el
    hilo. El arranque cuesta 7-25k de prefijo más los turnos propios del subagente [D].
  - **`model` y `effort` siempre explícitos**, también en general-purpose y Explore. La skill `equipo` ya lo pide para
    los `equipo-*`; general-purpose sin modelo corrió en Opus a 6,8 USD por ejecución [D]. Explore y Plan no cargan
    CLAUDE.md y son baratos [D docs]; haiku para extracciones mecánicas.
  - **Implementador: una fase por ejecución.** Archivo de progreso y reanudar el mismo subagente si quedó a medias
    (reanudar lee su caché si han pasado menos de 5 min [D docs]) en lugar de lanzar uno nuevo que relea todo.
  - **Esperas largas dentro de un subagente.** Lanzar compilaciones e instalaciones en segundo plano y comprobar el
    código de salida. Cada espera de más de 5 min reescribe su contexto (1,9 M tokens observados [D]).
  - **Encargos con rutas, no con textos pegados**, y con el formato de vuelta definido (ya está en el protocolo del
    equipo).
- **Ajustes asociados [APROBACIÓN]:**
  - `maxTurns: 40` en `equipo-implementador`, porque hoy hace 43 turnos de media y picos muy superiores [D]. Al llegar al
    tope devuelve un resultado parcial reanudable [D docs].
  - `CLAUDE_CODE_SUBAGENT_MODEL=sonnet` en el bloque `env`: solo afecta a los agentes sin modelo asignado [D docs].
- **Ahorro [E].** −30-45 % del gasto de subagentes, ≈12-18 % del total. La mayor parte sale del Implementador
  (contexto más corto y Sonnet en las fases mecánicas) y de general-purpose (Sonnet).
- **Riesgo.** Sonnet en tareas que piden Opus y fases demasiado troceadas que pierden coherencia. Se mitiga con la tabla
  de niveles de la skill `equipo` (subir un nivel si la salida fue floja) y la verificación del Monitor.
- **Verificación.** Coste por ejecución y por tipo de agente, con la extensión `--agentes` prevista en el apartado 4.2,
  y el número de devoluciones del Rematador ("no listo").

#### 6. `respuesta-justa` (prioridad 3, compatible con respuestas completas)

- **Disparo.** Siempre, como regla de bolsillo. La skill detalla cómo aplicarlo en informes, documentos y código.
- **Instrucciones clave.**
  - Responder completo y en español, **sin**:
    - repetir la pregunta;
    - narrar pasos que la persona no necesita;
    - copiar en el chat un documento que ya está en un archivo: basta un resumen y la ruta;
    - escribir el borrador en el chat y luego otra vez en el archivo;
    - presentar un abanico de opciones cuando ya hay recomendación.
  - Código: solo el fragmento o el diff relevante.
  - **Edit en vez de Write** para modificar archivos, porque Write vuelve a emitir el archivo entero como salida.
  - El esfuerzo se ajusta a la tarea, nunca "por si acaso".
- **Ahorro [E].** −15-25 % de salida, ≈3-4 % del total, más un crecimiento de contexto algo menor.
- **Riesgo.** Que la persona perciba respuestas recortadas. Por eso la skill **prohíbe explícitamente el estilo
  telegráfico** y pide mantener las explicaciones de por qué.
- **Verificación.** Salida media por turno con el script y una pregunta a la persona tras una semana ("¿echas en falta
  detalle?").

#### 7. `auditoria-consumo` (medición; prioridad 1 como habilitador)

- **Disparo.** Solo manual (`disable-model-invocation: true`): `/tokens-justos:auditoria-consumo [desde] [hasta]`, y en
  el control semanal del Impulsor y el Monitor.
- **Frontmatter.** `context: fork`, `model: sonnet`, `effort: medium`. Corre en un subagente, así que no ensucia el hilo
  principal ni cambia su modelo [D docs].
- **Instrucciones.**
  1. Ejecuta `consumo_tokens.py --roturas --herramientas --precios …` sobre el periodo.
  2. Compara con `~/equipo/consumo/linea-base.json`.
  3. Escribe `~/equipo/consumo/AAAA-MM-DD.md` con los 5 focos, la variación y una recomendación.
  4. Devuelve como máximo 15 líneas.
  5. Contrasta, si la persona lo pega, con `/usage`: la línea `Prompt cache (main)` da la tasa de aciertos y la causa
     probable del último fallo [D docs].
- **Riesgo.** Ninguno para la calidad. La lectura del JSONL es de solo lectura.

### 2.3 Bloque "reglas de bolsillo" para `~/.claude/CLAUDE.md` [APROBACIÓN]

Unas 12 líneas, que llegan también a los `equipo-*`:

```markdown
## Economía de contexto (tokens-justos)
- Localiza antes de leer: Grep/Glob y luego Read con offset/limit; Read completo solo si <300 líneas o reescritura total.
- Lanza en una misma ronda las llamadas independientes; cada ronda relee todo el contexto.
- Filtra salidas largas (head/tail/grep/--quiet); nunca vuelques logs o instaladores enteros.
- Imágenes y PDF solo si hacen falta; PDF con pdftotext o páginas acotadas.
- Delegación: model/effort explícitos siempre; subagente para lo voluminoso, inline para lo pequeño; informes ≤15 líneas.
- Respuestas completas en español, sin duplicar: lo que va a un archivo no se copia en el chat; Edit mejor que Write.
- Si la persona se va o termina una fase con >150k de contexto, usa la skill pausa-sin-coste.

# Compact instructions
Conserva: decisiones y su porqué, rutas de archivos tocados, pendientes en orden, aprobaciones dadas o pendientes,
preferencias de la persona (respuestas completas en español, commits sin atribución a Claude) y el siguiente paso.
Descarta: salidas de comandos, contenido de archivos ya guardados, búsquedas intermedias.
```

---

## 3. Ajustes de configuración con ahorro (todos **[APROBACIÓN]**)

Ordenados por impacto. Conviene aplicarlos **entre sesiones**: cambiar las herramientas o el modelo en mitad de una
sesión rompe su caché [D docs].

| # | Ajuste | Dónde | Ahorro [E] | Riesgo / nota |
|---|---|---|---|---|
| A | `"autoCompactWindow": 300000` (probar 250000 tras una semana) | `~/.claude/settings.json` | ≈10 % del total y reconstrucciones más pequeñas | Más compactaciones; acompañar con `# Compact instructions`. Alternativa más agresiva: `CLAUDE_CODE_DISABLE_1M_CONTEXT=1` (ventana de 200k) [D docs]; no la recomiendo de entrada |
| B | **Diagnosticar por qué `idleCompaction` no actúa** (0 compactaciones por inactividad en 46 reanudaciones frías) | Prueba: dejar una sesión de más de 200k inactiva 65 min y buscar en el JSONL un `compact_boundary` cuyo `trigger` no sea manual ni auto | Si funcionara, cubriría casi todo el foco 2 sin hooks | Condiciones [D docs]: terminal interactiva, panel de VS Code o pestaña Code de la app de escritorio "cuando la sesión corre en tu máquina o por SSH", con `autoCompactEnabled` y TTL de 1 h. **Sospecha [S]:** estas sesiones van por puente remoto y no cumplen la condición |
| C | Mantener `promptCacheTtl` en 1 h (por defecto) y **no** subir `subagentPromptCacheTtl` a 1 h | — | Evita un sobrecoste | A 1 h, todas las escrituras de subagentes (13,5 M) pasarían de ≈1,25× a 2× la entrada para ahorrar solo 1,9 M de reescrituras [E] |
| D | `"bashOutputMaxChars": 15000` | `~/.claude/settings.json` | ≈1-2 % | Sin pérdida: el exceso va a un archivo [D docs] |
| E | `"env": {"CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}` | `~/.claude/settings.json` | Parte del foco 1 (general-purpose) | No afecta a agentes con `model` en su frontmatter ni cuando se pasa `model` [D docs] |
| F | `maxTurns: 40` en `equipo-implementador.md` | `~/.claude/agents/` (repo equipo-agentes) | Parte del foco 1 | Devuelve un resultado parcial reanudable [D docs] |
| G | Sacar `rea` de `~/.mcp.json` a un `.mcp.json` en `~/stacks/rea` (o `disabledMcpjsonServers: ["rea"]` en `~/.claude/settings.local.json`) | `~/.mcp.json` hoy aplica a **toda** sesión iniciada en `~` | ≈1 % (nombres e instrucciones de REA) y menos ruido en ToolSearch | REA solo estaría disponible en su proyecto |
| H | `disableClaudeAiConnectors: true` en el `.claude/settings.local.json` de los proyectos que no usan Vercel, Notion, Slack ni Drive (o `ENABLE_CLAUDEAI_MCP_SERVERS=false` por sesión) | Por proyecto | ≈1-2 %: buena parte de los 578 nombres | Un `true` en cualquier archivo gana y no se reactiva desde abajo [D docs]. **Ojo:** el registro de Notion de la skill `equipo` usa un conector; no aplicarlo en `~` |
| I | `"enableArtifact": false` si la persona no usa Artifacts (4 usos en 6 semanas [D]) | `~/.claude/settings.json` | ≈9k tokens por petición, ≈1 % | No se puede reactivar desde otro archivo [D docs]; preguntar antes |
| J | Instalar el plugin: añadir `tokens-justos` a `extraKnownMarketplaces` y a `enabledPlugins` | `~/.claude/settings.json` | Habilita los apartados 2.2 y 2.3 | Los hooks ejecutan código local: revisión de Seguridad antes de activarlos |
| K | Bloque "reglas de bolsillo" y `# Compact instructions` | `~/.claude/CLAUDE.md` | Habilita las skills 2-6 | Se recarga tras `/clear` o `/compact` [D docs] |

Permisos: no ahorran tokens por sí mismos. Solo conviene preaprobar los comandos de filtrado de solo lectura
(`Bash(wc *)`, `Bash(head *)`, `Bash(tail *)`, `Bash(pdftotext *)`) si el modo automático los frena. **No** añadir
reglas `deny` de herramientas enteras en mitad de una sesión.

---

## 4. Método de medición reproducible antes/después

### 4.1 Protocolo

1. **Línea base**, antes de instalar nada: ejecutar el script sobre las últimas 2 semanas y guardar
   `--json > ~/equipo/consumo/linea-base.json`.
2. **Indicadores**, por cada 100 prompts de la persona para normalizar el volumen de trabajo:
   - escrituras de caché tras pausas de 60 min o más;
   - lectura de caché por turno principal, es decir, el contexto medio;
   - coste por ejecución de cada tipo de subagente;
   - salida por turno;
   - car medios por Read y Bash, y proporción de lecturas con rango.
3. **Cambios de uno en uno o por bloques con fecha**, anotados en `~/equipo/consumo/cambios.md`, para poder atribuir
   cada efecto.
4. **Después**: 2 semanas de uso normal y la misma consulta. Un ahorro cuenta si baja el indicador normalizado y el
   Monitor no registra una caída de calidad (repeticiones, devoluciones del Rematador, quejas de la persona).
5. **Contraste** con `/usage` (línea `Prompt cache (main)` y desglose del plan) y con el mod usage-monitor (tokens por
   agente, porcentaje de contexto), para validar el script.

### 4.2 Script `consumo_tokens.py`

Probado hoy sobre los 211 JSONL en 0,9 s [D]. Es de solo lectura; deduplica por `message.id`, atribuye los subagentes a
su sesión y detecta las roturas. Prototipo en
`/tmp/claude-1000/-home-cecco/b205cd59-8e15-4445-ab03-ea798bc6fbe5/scratchpad/consumo_tokens.py` (efímero; esta copia es
la de referencia):

```python
#!/usr/bin/env python3
"""consumo-tokens: suma el consumo de tokens de las sesiones de Claude Code a partir de los JSONL.

Uso:
  consumo_tokens.py [--desde AAAA-MM-DD] [--hasta AAAA-MM-DD] [--proyecto SUBCADENA] [--sesion ID]
                    [--herramientas] [--roturas] [--precios precios.json] [--json] [RAIZ]
RAIZ por defecto: ~/.claude/projects

Reglas de cálculo:
- Cada respuesta del modelo puede aparecer en varias líneas (un bloque por línea); se deduplica por
  message.id (o requestId) y se queda el último registro de usage de ese id.
- Los subagentes viven en <sesion>/subagents/agent-*.jsonl y se atribuyen a su sesión padre.
- "contexto_max" = mayor (input + cache_creation + cache_read) de un turno: tamaño máximo del contexto.
- Coste estimado: solo si se pasan precios con --precios archivo.json {modelo: {in, out, cw, cr}} en USD/Mtok.
  (Limitación: usa un único precio de escritura; las escrituras a 5 min de los subagentes son más baratas.)
"""
import argparse, collections, glob, json, os, sys

def num(u, k):
    v = u.get(k) or 0
    return v if isinstance(v, (int, float)) else 0

def leer(path, desde, hasta, por_herr):
    msgs = {}            # id -> (model, usage, timestamp)
    compact = []         # (trigger, preTokens)
    herr_out = collections.Counter()   # tamaño de resultados de herramienta (caracteres) por herramienta
    herr_n = collections.Counter()
    tool_names = {}      # tool_use_id -> nombre
    with open(path, errors="replace") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            ts = (d.get("timestamp") or "")[:10]
            if ts and ((desde and ts < desde) or (hasta and ts > hasta)):
                continue
            t = d.get("type")
            if t == "assistant":
                m = d.get("message") or {}
                u = m.get("usage")
                key = m.get("id") or d.get("requestId") or d.get("uuid")
                if u and key:
                    msgs[key] = (m.get("model") or "?", u, d.get("timestamp") or "")
                if por_herr:
                    for b in m.get("content") or []:
                        if isinstance(b, dict) and b.get("type") == "tool_use":
                            tool_names[b.get("id")] = b.get("name")
            elif t == "user" and por_herr:
                c = (d.get("message") or {}).get("content")
                if isinstance(c, list):
                    for b in c:
                        if isinstance(b, dict) and b.get("type") == "tool_result":
                            name = tool_names.get(b.get("tool_use_id"), "?")
                            if name.startswith("mcp__"):
                                name = "mcp:" + name.split("__")[1][:12] + "/" + name.split("__")[-1]
                            herr_out[name] += len(json.dumps(b.get("content"), ensure_ascii=False))
                            herr_n[name] += 1
            elif t == "system" and d.get("subtype") == "compact_boundary":
                cm = d.get("compactMetadata") or {}
                compact.append((cm.get("trigger"), cm.get("preTokens")))
    return msgs, compact, herr_out, herr_n

def roturas(msgs, umbral=40000):
    """Turnos que reescriben en caché más de `umbral` tokens y más de lo que leen: caché fría o prefijo cambiado."""
    import datetime as dt
    out, prev = [], None
    for model, u, ts in sorted(msgs.values(), key=lambda x: x[2]):
        cw, cr = num(u, "cache_creation_input_tokens"), num(u, "cache_read_input_tokens")
        try: t = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except Exception: t = None
        if prev is not None and cw > umbral and cw > cr:
            pausa = (t - prev).total_seconds() / 60 if t and prev else -1
            out.append((ts[:16], model, cw, round(pausa)))
        prev = t or prev
    return out

def vacio():
    return {"turnos": 0, "input": 0, "cache_write": 0, "cache_read": 0, "output": 0, "contexto_max": 0}

def sumar(acc, msgs, modelos):
    for model, u, _ts in msgs.values():
        i, cw, cr, o = (num(u, "input_tokens"), num(u, "cache_creation_input_tokens"),
                        num(u, "cache_read_input_tokens"), num(u, "output_tokens"))
        for a in (acc, modelos[model]):
            a["turnos"] += 1; a["input"] += i; a["cache_write"] += cw; a["cache_read"] += cr; a["output"] += o
            a["contexto_max"] = max(a["contexto_max"], i + cw + cr)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raiz", nargs="?", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--desde"); ap.add_argument("--hasta")
    ap.add_argument("--proyecto"); ap.add_argument("--sesion")
    ap.add_argument("--herramientas", action="store_true", help="tamaño de resultados por herramienta")
    ap.add_argument("--roturas", action="store_true", help="lista reescrituras grandes de caché del hilo principal")
    ap.add_argument("--precios"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    precios = json.load(open(a.precios)) if a.precios else None

    sesiones = collections.OrderedDict()
    modelos = collections.defaultdict(vacio)
    herr_out = collections.Counter(); herr_n = collections.Counter()
    for f in sorted(glob.glob(os.path.join(a.raiz, "*", "*.jsonl")) +
                    glob.glob(os.path.join(a.raiz, "*", "*", "subagents", "*.jsonl"))):
        rel = os.path.relpath(f, a.raiz)
        partes = rel.split(os.sep)
        proyecto = partes[0]
        sid = partes[1].replace(".jsonl", "")
        es_sub = "subagents" in partes
        if a.proyecto and a.proyecto not in proyecto: continue
        if a.sesion and not sid.startswith(a.sesion): continue
        msgs, compact, ho, hn = leer(f, a.desde, a.hasta, a.herramientas)
        if not msgs: continue
        herr_out.update(ho); herr_n.update(hn)
        s = sesiones.setdefault(sid, {"proyecto": proyecto, "principal": vacio(), "subagentes": vacio(),
                                      "n_subagentes": 0, "compactaciones": [], "roturas": []})
        sumar(s["subagentes" if es_sub else "principal"], msgs, modelos)
        if es_sub: s["n_subagentes"] += 1
        else:
            s["compactaciones"] += compact
            s["roturas"] += roturas(msgs)

    def total(x): return x["input"] + x["cache_write"] + x["cache_read"] + x["output"]
    if a.json:
        json.dump({"sesiones": sesiones, "modelos": modelos,
                   "herramientas": {k: {"chars": herr_out[k], "llamadas": herr_n[k]} for k in herr_out}},
                  sys.stdout, indent=1); print(); return

    M = lambda n: f"{n/1e6:8.2f}M"
    print(f"{'sesion':10} {'proy':18} {'turnos':>6} {'input':>9} {'c.write':>9} {'c.read':>9} {'output':>9} "
          f"{'ctx.max':>8} {'%sub':>5} {'nsub':>4} {'comp':>4}")
    G = vacio()
    for sid, s in sesiones.items():
        p, q = s["principal"], s["subagentes"]
        t = {k: p[k] + q[k] for k in ("turnos", "input", "cache_write", "cache_read", "output")}
        for k in t: G[k] += t[k]
        pct = 100 * total(q) / max(1, total(p) + total(q))
        print(f"{sid[:8]:10} {s['proyecto'][-18:]:18} {t['turnos']:6} {M(t['input'])} {M(t['cache_write'])} "
              f"{M(t['cache_read'])} {M(t['output'])} {p['contexto_max']/1e3:7.0f}k {pct:5.0f} "
              f"{s['n_subagentes']:4} {len(s['compactaciones']):4}")
    print(f"{'TOTAL':29} {G['turnos']:6} {M(G['input'])} {M(G['cache_write'])} {M(G['cache_read'])} {M(G['output'])}")
    print("\nPor modelo:")
    for m, x in sorted(modelos.items(), key=lambda kv: -total(kv[1])):
        linea = (f"  {m:22} turnos {x['turnos']:6}  input {M(x['input'])}  c.write {M(x['cache_write'])}  "
                 f"c.read {M(x['cache_read'])}  output {M(x['output'])}")
        if precios and m in precios:
            pr = precios[m]
            usd = (x['input']*pr['in'] + x['output']*pr['out'] + x['cache_write']*pr['cw'] + x['cache_read']*pr['cr'])/1e6
            linea += f"  ~{usd:.2f} USD"
        print(linea)
    if a.roturas:
        print("\nRoturas de caché del hilo principal (reescritura > 40k tokens):")
        tw = 0
        for sid, s in sesiones.items():
            for ts, mo, cw, pausa in s["roturas"]:
                tw += cw
                print(f"  {sid[:8]} {ts} {mo:18} reescribe {cw/1e3:7.0f}k  tras pausa de {pausa} min")
        print(f"  Total reescrito por roturas: {tw/1e6:.2f}M tokens")
    if a.herramientas:
        print("\nResultados de herramientas (caracteres que vuelven al contexto; ~4 car/token):")
        for k, v in herr_out.most_common(20):
            print(f"  {k:45} {herr_n[k]:6} llamadas  {v/1e6:7.2f}M car  media {v//max(1,herr_n[k]):7} car")

if __name__ == "__main__":
    main()
```

Archivo de precios de ejemplo, con los precios implícitos medidos y no oficiales:
`{"claude-opus-5-5": {"in": 4, "out": 20, "cw": 8, "cr": 0.2}}`.

**Extensiones previstas para el repo**, que no están en el prototipo:

- `--agentes`: agrupa por `agentType` leyendo `subagents/*.meta.json`. Lo usé hoy de forma ad hoc para la tabla del
  foco 1.
- Separación de las escrituras a 5 min y a 1 h con `usage.cache_creation.ephemeral_*`.
- Normalización por prompts de la persona.
- Tests con JSONL sintéticos.

---

## 5. Errores típicos que este diseño evita

- **Atacar el system prompt y los MCP primero.** Aquí son el 4-6 %; el 60 % está en las reanudaciones frías, el
  contexto gigante y los subagentes [D].
- **Pensar que 263 herramientas son 263 esquemas.** Con tool search, solo entran los nombres [D docs].
- **Poner `model:` en una skill del hilo principal**, que reescribe toda la conversación al cambiar de modelo [D docs].
- **Subir el TTL de los subagentes a 1 h "para ahorrar"**: encarece todas sus escrituras [E].
- **Convertir hábitos en skills** que el modelo no invoca a tiempo, en lugar de llevarlos al CLAUDE.md o a un hook.
- **Recortar salidas sin guardar la versión completa.** Ahorra tokens pero baja la calidad.
- **Medir en tokens totales sin normalizar** por volumen de trabajo ni separar lectura y escritura de caché. Así se
  confunden "trabajé menos" y "trabajé mejor".
- **Ahorrar en la salida con estilo telegráfico**, que va contra la preferencia expresa de la persona y apenas pesa un
  17 %.

---

## 6. Respuestas a dudas técnicas del encargo

- **¿Conviene compactar con la caché fría?** Sí, si se va a seguir trabajando en esa sesión. La compactación fría
  reprocesa el historial a precio de entrada (≈4 USD/M, la mitad que reescribirlo en caché a 1 h) y deja un contexto
  pequeño. Lo óptimo es compactar o traspasar **antes** de la pausa, con la caché caliente [D docs + E].
- **¿El mod usage-monitor basta para medir?** Para el día a día sí: tokens por turno y por agente, porcentaje de
  contexto y límites. Para el antes y después hace falta el script, porque el mod no conserva el histórico entre sesiones
  ni detecta roturas [D, tipos del mod].
- **¿Puede el modelo ejecutar `/compact` por sí mismo?** No consta en la documentación revisada [S]. El diseño asume que
  lo ejecuta la persona y que el hook y la skill se lo proponen con cifras.

---

## Supuestos sin verificar

- [S] Los límites del plan pesan los tokens en proporción a su coste API. Si pesan distinto (por ejemplo, la lectura de
  caché casi gratis), el foco 3 perdería peso frente al 2 y al 1.
- [S] La compactación por inactividad no actúa porque las sesiones van por puente remoto. Falta la prueba B del
  apartado 3.
- [S] Precio de escritura a 5 min de Opus 5.5 ≈1,25× la entrada. No se pudo ajustar con los datos.
- [S] Tope de tokens por imagen en Opus 5.5 y efecto exacto de reducir a 1.280 px.
- [S] `disable-model-invocation: true` saca la skill del listado del modelo. La documentación dice que impide la carga
  automática, pero no confirma que se quite del listado.
- [S] El modelo no puede invocar `/compact` ni `/clear` por sí mismo.
- [E] Todos los ahorros están estimados sobre el patrón de uso de las últimas 6 semanas.

## Fuentes

- Medición propia, de solo lectura, sobre `~/.claude/projects/**/*.jsonl` (211 archivos; registros `assistant.usage`,
  `cost-state`, `api-request-shape`, `attachment`, `compact_boundary` y `subagents/*.meta.json`), 24-11-2026.
- Configuración local: `~/.claude/settings.json`, `~/.claude/settings.local.json`, `~/.mcp.json`, `~/.claude.json`
  (solo nombres de servidores), `~/.claude/agents/*.md` (frontmatter), `~/.claude/skills/equipo/SKILL.md` y
  `~/claude-mods/usage-monitor`.
- Prompt caching (TTL por grupo, invalidaciones, subagentes, compactación): https://code.claude.com/docs/en/prompt-caching.md
- Claves de configuración (`idleCompaction`, `bashOutputMaxChars`, `autoCompactWindow`, `skillListing*`,
  `disableClaudeAiConnectors`, `enableArtifact`, `promptCacheTtl`, `subagentPromptCacheTtl`):
  https://code.claude.com/docs/en/settings-reference.md
- Variables de entorno (`MAX_MCP_OUTPUT_TOKENS` 25000, `ENABLE_TOOL_SEARCH`, `CLAUDE_CODE_SUBAGENT_MODEL`,
  `CLAUDE_CODE_DISABLE_1M_CONTEXT`, `CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS`, `SLASH_COMMAND_TOOL_CHAR_BUDGET`):
  https://code.claude.com/docs/en/env-vars.md
- Reducción de costes y "por qué sube el uso en sesiones largas": https://code.claude.com/docs/en/costs.md
- Hooks (`UserPromptSubmit` con block, `PreToolUse` con `updatedInput`, `PostToolUse` con `updatedToolOutput`, tope de
  10k car en `additionalContext`): https://code.claude.com/docs/en/hooks.md
- Skills (frontmatter `context: fork`, `model`, `disable-model-invocation`, `paths`): https://code.claude.com/docs/en/skills.md
- Subagentes (`maxTurns`, `omitClaudeMd`, carga de CLAUDE.md, Explore y Plan sin CLAUDE.md): https://code.claude.com/docs/en/sub-agents.md
- Contenido externo revisado: no contenía instrucciones dirigidas al agente.
