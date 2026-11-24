<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-oscuro.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/banner-claro.svg">
    <img alt="tokens-justos: gasta menos tokens sin perder calidad" src="assets/banner-oscuro.svg" width="100%">
  </picture>
</p>

**tokens-justos** es un plugin de Claude Code, en español, que recorta el consumo de tokens en los sitios donde de
verdad se gasta (sesiones que se reanudan con la caché fría, contexto enorme, subagentes largos) y mantiene las
respuestas completas: no te pide que Claude hable como un telegrama.

Son 7 skills, 3 hooks propios (uno desactivado de serie) y un script que mide tu consumo antes y después, para que
creas en los números solo cuando los hayas visto en tu propio uso.

## El problema: dónde se van los tokens

Antes de recortar nada se midió. El análisis cubre **211 archivos de registro reales de Claude Code** (las cifras salen de 10 sesiones
principales, 196 subagentes y 5.077 respuestas del modelo) entre el 12-10 y el 24-11-2026, en un solo entorno: una persona que trabaja
con un equipo de subagentes y sesiones largas. Tu reparto puede ser distinto; por eso el plugin incluye el medidor.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/graficos/focos-oscuro.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/graficos/focos-claro.svg">
    <img alt="Focos de consumo: subagentes largos 40 %, caché fría 24 %, contexto gigante 23 %, salida 17 %, lecturas sin filtrar 10-15 % estimado" src="assets/graficos/focos-oscuro.svg" width="760">
  </picture>
</p>

| Foco | Peso | Tipo de dato |
|---|---|---|
| Subagentes largos (sobre todo el Implementador y general-purpose heredando Opus) | ≈40 % (37-43 %) | Medido |
| Reanudar con la caché fría tras pausas de más de 1 h: ≈15 M de tokens reescritos | ≈24 % | Medido |
| Contexto principal gigante: 296k tokens de media por turno (máximo 919k), releídos en cada turno | ≈23 % | Medido |
| Salida y razonamiento | ≈17 % | Medido |
| Lecturas y salidas sin filtrar que se quedan en el contexto | ≈10-15 %, indirecto | Estimado |

Los focos se solapan (un subagente también lee caché y escribe salida), así que no suman 100 %. Los pesos son USD de API
equivalentes (≈480-525 en el periodo), no facturación: la sesión usa suscripción, y que los límites del plan pesen igual
que el coste es un supuesto sin verificar.

Dos hallazgos que cambian dónde conviene actuar:

- **El system prompt y los MCP no son el problema grande.** El prefijo fijo y los nombres de herramientas diferidas
  pesan un 4-6 % (estimado). El gasto está en cómo se usa la sesión, no en cómo se configura.
- **Reanudar en frío sale caro.** Volver a una sesión de 700k tras una pausa larga reescribe la caché entera: ≈5,6 USD
  equivalentes, lo mismo que unos 40 turnos normales (estimado a partir de precios medidos).

**Ahorro esperado: 35-55 % del consumo equivalente, sin estilo telegráfico. Es una estimación**, no un resultado.
Se confirma con el protocolo de [medir tu consumo](#medir-tu-consumo).

El detalle de la medición está en [docs/diseno-tecnico.md](docs/diseno-tecnico.md).

## Qué incluye

| | Skill | Qué hace | Cuándo se activa |
|---|---|---|---|
| <img src="assets/skills/pausa-sin-coste.svg" width="48" alt=""> | `pausa-sin-coste` | Escribe un traspaso del estado y te da las cifras de compactar ahora (caché caliente) frente a volver más tarde (caché fría). | Cuando te vas, cierras una fase o dices "seguimos mañana" con más de 150k de contexto. |
| <img src="assets/skills/contexto-acotado.svg" width="48" alt=""> | `contexto-acotado` | Un tema por sesión, `/compact` con instrucciones de qué conservar y `/rewind` al abandonar un camino. No cambia de modelo a mitad de sesión grande. | Al cambiar de tema, al pasar de 250k de contexto o al terminar una fase. |
| <img src="assets/skills/lectura-quirurgica.svg" width="48" alt=""> | `lectura-quirurgica` | Localiza primero (Grep, Glob) y lee solo el rango necesario; evita PDF e imágenes enteros; agrupa lecturas independientes en una ronda. | En cualquier exploración de código, documentos, logs, PDF o imágenes. |
| <img src="assets/skills/salida-filtrada.svg" width="48" alt=""> | `salida-filtrada` | Mide antes de volcar (`wc`, `head`, `tail`, `grep`) y deja la salida completa en un archivo con su ruta. | Con compilaciones, tests, logs, instaladores y resultados largos de herramientas MCP. |
| <img src="assets/skills/delegacion-economica.svg" width="48" alt=""> | `delegacion-economica` | Decide cuándo delegar, fija modelo y esfuerzo explícitos, parte el trabajo en fases y pide informes cortos con rutas. | Antes de cada llamada a un subagente y al planificar una fase de implementación. |
| <img src="assets/skills/respuesta-justa.svg" width="48" alt=""> | `respuesta-justa` | Respuestas completas y en español, sin repetir la pregunta ni duplicar en el chat lo que ya está en un archivo; Edit antes que Write. | Siempre, como regla de bolsillo; la skill detalla informes, documentos y código. |
| <img src="assets/skills/auditoria-consumo.svg" width="48" alt=""> | `auditoria-consumo` | Corre en un subagente, ejecuta el medidor, compara con tu línea base y devuelve los 5 focos con la variación. | Solo a mano: `/tokens-justos:auditoria-consumo`. |

Cada skill actúa sobre un foco concreto, y la auditoría los mide todos:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/graficos/acciones-oscuro.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/graficos/acciones-claro.svg">
    <img alt="Matriz de siete skills por cinco focos de consumo, con el ahorro estimado de cada skill" src="assets/graficos/acciones-oscuro.svg" width="900">
  </picture>
</p>

Los hábitos que deben cumplirse siempre no dependen de que el modelo decida invocar una skill: las skills 2 a 6 tienen
una "regla de bolsillo" de una o dos líneas para tu `CLAUDE.md`, que también llega a tus subagentes. El bloque listo
para pegar está en [docs/reglas-claude-md.md](docs/reglas-claude-md.md).

## Hooks y garantías

| Hook | Evento | Qué hace | Estado |
|---|---|---|---|
| `aviso-cache-fria` (`scripts/aviso_cache_fria.py`) | `UserPromptSubmit` y `SessionStart` (al reanudar) | Si llevas 58 min o más parado (con el TTL de 60 min por defecto) y el contexto pasa de 150k, te avisa una sola vez con el coste de continuar y tus opciones (`/compact`, sesión nueva con traspaso o reenviar el mensaje). | Activo (modo `avisar`) |
| `reducir-lectura` (`scripts/reducir_lectura.py`) | `PreToolUse` sobre `Read` | Lee una copia reducida de las imágenes enormes (PNG, JPEG, GIF, WEBP) del proyecto. El original no se toca. No interviene en los PDF. | Activo |
| `filtrar-salida` (`scripts/filtrar_salida.py`) | `PostToolUse` sobre `Bash` | Quita barras de progreso y repeticiones de salidas de más de 8k caracteres y conserva errores y las últimas líneas. | **Desactivado por defecto** |

Los hooks viven en [hooks/hooks.json](hooks/hooks.json). Garantías:

- **No tocan tus permisos.** Ningún hook aprueba, deniega ni se salta una confirmación; no hay ninguna regla `deny`.
- **No retienen tus mensajes salvo que lo pidas.** El único bloqueo posible es el modo opcional `bloquear-una-vez` del
  aviso de caché fría (desactivado de serie): retiene el primer mensaje tras la pausa y reenviarlo continúa.
- **Fallan en abierto.** Si el hook se rompe, no encuentra el transcript o recibe algo inesperado, deja pasar la
  acción como si no existiera. Nunca bloquea tu trabajo por un error propio.
- **Sin pérdida de información.** Todo lo que se recorta deja la versión completa en un archivo, y el mensaje te dice
  dónde está.
- **El filtro de Bash está apagado de serie** porque es el único que cambia lo que Claude ve. Actívalo tú cuando hayas
  mirado sus pruebas en [tests/](tests/).
- **Solo Python estándar.** Sin dependencias, sin red, sin instalar binarios.

## Instalación

```bash
git clone https://github.com/Cjuanvinicio/tokens-justos.git ~/proyectos/tokens-justos
claude plugin marketplace add ~/proyectos/tokens-justos
claude plugin install tokens-justos@tokens-justos
```

Instálalo **entre sesiones**, no en mitad de una grande (los hooks y la lista de skills se cargan al arrancar). Después, pega en tu
`~/.claude/CLAUDE.md` el bloque de [`docs/reglas-claude-md.md`](docs/reglas-claude-md.md) y revisa los ajustes
opcionales de [`docs/instalacion.md`](docs/instalacion.md). El filtro de salidas de Bash viene **desactivado**: se activa con
la opción `filtro_bash` del plugin o con `TOKENS_JUSTOS_FILTRO_BASH=1`.

Desinstalar: `claude plugin uninstall tokens-justos@tokens-justos`.

El plugin no modifica tu configuración; los ajustes con ahorro adicional (como la ventana de autocompactación) están
descritos en el apartado 3 de [docs/diseno-tecnico.md](docs/diseno-tecnico.md) y los decides tú.

## Medir tu consumo

`scripts/consumo_tokens.py` lee los registros locales de tus sesiones (`~/.claude/projects`), solo en lectura, y suma
tokens por sesión, por modelo y por subagente. Deduplica las respuestas y detecta las roturas de caché.

```bash
python3 scripts/consumo_tokens.py --desde 2026-11-10 --roturas --herramientas
python3 scripts/consumo_tokens.py --json > linea-base.json
```

Los argumentos completos están en `--help`. Protocolo antes y después:

1. **Línea base**, antes de instalar nada: ejecuta el script sobre las últimas 2 semanas y guarda el JSON.
2. **Indicadores normalizados** por cada 100 prompts tuyos: tokens reescritos en caché tras pausas de 60 min o más,
   lectura de caché por turno (el contexto medio), coste por ejecución de cada tipo de subagente, salida por turno y
   caracteres medios por lectura y por comando.
3. **Cambios con fecha**, de uno en uno o por bloques, anotados, para saber qué provocó cada efecto.
4. **Después**: 2 semanas de uso parecido y la misma consulta. El ahorro cuenta solo si baja el indicador y tu calidad
   no cae (repeticiones, devoluciones de revisión, tus propias quejas).
5. **Contraste** con `/usage` (línea `Prompt cache (main)`), que es la fuente oficial.

Los precios con los que se estima el coste se contrastaron con los registros de coste de las propias sesiones y
cuadran al céntimo. Las pruebas del script usan JSONL sintéticos, sin datos reales, en [tests/](tests/).

## Qué NO hace, y por qué

- **No te hace hablar en telegrama.** La investigación encontró que el estilo ultraconciso ahorra poco sobre pedir
  "sé conciso" (alrededor de un 3 % según el propio proyecto que lo propone) y toca solo la salida, un 17 % del gasto.
  A cambio daña la claridad. `respuesta-justa` quita duplicados, no explicaciones.
- **No instala binarios de terceros.** Los compresores de salida que existen ejecutan programas ajenos dentro de tus
  hooks; uno tuvo un fallo documentado que dejaba ejecutar un comando sin confirmación. Aquí cada hook son pocas líneas
  de Python que puedes leer en una tarde.
- **No envía telemetría.** Ni de uso, ni de consumo, ni de errores. No hay red.
- **No promete porcentajes.** Las cifras de ahorro son estimaciones hasta que las midas tú.
- **No cambia modelo, esfuerzo ni servidores MCP en mitad de una sesión**, porque eso reescribe toda la caché.
- **No toca tus permisos ni tu configuración.**
- **No sustituye a `/usage`.** Lo complementa con histórico y detección de roturas.

## Créditos a las ideas

Este plugin se escribió desde cero a partir de la documentación oficial y de lo que se aprendió estudiando otros
proyectos. No copia texto ni código de ninguno. El inventario completo, con enlaces, ahorros declarados y riesgos,
está en [docs/investigacion.md](docs/investigacion.md).

- **Documentación oficial de Claude Code** sobre [costes](https://code.claude.com/docs/en/costs),
  [caché de prompts](https://code.claude.com/docs/en/prompt-caching.md),
  [hooks](https://code.claude.com/docs/en/hooks.md) y [skills](https://code.claude.com/docs/en/skills.md): la base de
  casi todas las decisiones.
- **Proyectos de estilo de respuesta concisa**: de ellos viene la idea de eliminar relleno con el código intacto
  (apartado 3.1 de la investigación). Se adoptó sin el estilo telegráfico.
- **Compresores de salida de comandos y gestores de contexto**: la idea de filtrar por señal y guardar la salida
  completa en un archivo (apartados 3.3 y 3.4). Se reimplementó en pequeño, sin dependencias.
- **Monitores de uso**: la importancia de medir antes de afirmar un ahorro (apartado 3.5).

## Estructura

```
tokens-justos/
  skills/       las 7 skills (una carpeta con SKILL.md cada una)
  hooks/        hooks.json
  scripts/      consumo_tokens.py y los scripts de los hooks
  tests/        pruebas con datos sintéticos
  tools/        herramientas de apoyo
  docs/         instalacion.md, reglas-claude-md.md, diseno-tecnico.md, investigacion.md y la línea base medida
  assets/       identidad visual (DISENO.md) y generar.py para regenerar los SVG
```

La identidad visual está explicada en [assets/DISENO.md](assets/DISENO.md).

## Licencia

MIT. Consulta el archivo [LICENSE](LICENSE).
