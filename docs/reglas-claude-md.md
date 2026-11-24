# Reglas para el CLAUDE.md global (listas para pegar)

Las skills solo actúan si el modelo decide invocarlas, así que los hábitos que deben cumplirse en
**cada** Read, Bash o respuesta van en `~/.claude/CLAUDE.md`. Este bloque ocupa unos 400 tokens y
llega también a los agentes `equipo-*`, que cargan el CLAUDE.md. El detalle vive en las skills.

Pegarlo es decisión de la persona **[APROBACIÓN]**. Conviene hacerlo entre sesiones: el CLAUDE.md se
recarga tras `/clear`, `/compact` o al reiniciar, y editarlo no rompe la caché.

## 1. Bloque de reglas

Pegar al final de `~/.claude/CLAUDE.md`:

```markdown
## Economía de contexto (tokens-justos)

- Localiza antes de leer: búsqueda (Grep/Glob o grep -n) y luego Read con offset/limit; Read completo
  solo si el archivo tiene menos de 300 líneas o se va a reescribir entero. No releas lo que acabas de editar.
- Lanza en una misma ronda las llamadas independientes: cada ronda relee todo el contexto.
- Filtra las salidas largas (head, tail, grep, --quiet, --tail); nunca vuelques logs ni instaladores enteros.
- Imágenes y PDF solo si hacen falta; los PDF, con pdftotext o páginas acotadas.
- Delegación: model y effort explícitos siempre; subagente para lo voluminoso, inline para lo pequeño;
  encargos con rutas e informes de 15 líneas como máximo.
- Respuestas completas y claras en español, sin duplicar: lo que va a un archivo no se copia en el chat,
  no se recapitula lo ya dicho y se usa Edit en vez de Write para modificar archivos.
- No cambies de modelo ni de servidores MCP en mitad de una sesión grande.
- Si la persona se va o termina una fase con más de 150k de contexto, usa la skill pausa-sin-coste.
```

## 2. Instrucciones de compactación

Pegar también en `~/.claude/CLAUDE.md`, como sección propia de primer nivel (el nombre del
encabezado es el que reconoce Claude Code):

```markdown
# Compact instructions

Conserva: decisiones y su porqué, rutas de archivos tocados, pendientes en orden, aprobaciones dadas o
pendientes, preferencias de la persona (respuestas completas en español, commits sin atribución a Claude)
y el siguiente paso exacto.
Descarta: salidas de comandos, contenido de archivos ya guardados y búsquedas intermedias.
```

## 3. Cómo comprobar que funcionan

- Tras pegarlo, en una sesión nueva: `/context` debe mostrar unos 400 tokens más en la memoria (CLAUDE.md).
- A las dos semanas: `/tokens-justos:auditoria-consumo` y comparar `proporcion_lecturas_con_rango`,
  `chars_medios_bash` y `salida_por_turno` con la línea base (`docs/linea-base-2026-11-24.json`).
