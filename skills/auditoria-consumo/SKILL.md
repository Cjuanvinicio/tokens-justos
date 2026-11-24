---
name: auditoria-consumo
description: Auditoría del consumo de tokens de Claude Code a partir de los JSONL locales, comparada con la línea base. Solo se invoca a mano.
argument-hint: "[desde AAAA-MM-DD] [hasta AAAA-MM-DD]"
disable-model-invocation: true
context: fork
model: sonnet
effort: medium
allowed-tools:
  - "Bash(python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/consumo_tokens.py *)"
  - Read
  - "Write(~/equipo/consumo/**)"
---

# Auditoría de consumo

Argumentos: `$ARGUMENTS` (desde y hasta, opcionales). Sin argumentos, usa los últimos 14 días.

1. Ejecuta el script (solo lectura, sin red):

   ```
   python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/consumo_tokens.py --agentes --roturas --herramientas --precios ${CLAUDE_PLUGIN_ROOT}/scripts/precios-referencia.json --desde <desde> [--hasta <hasta>]
   ```

   Si no hay "desde", usa `--dias 14` en su lugar. Para comparar números exactos, repite con `--json`
   y redirige a un archivo del scratchpad; no vuelques el JSON en el contexto.
2. Compara con la línea base: `~/equipo/consumo/linea-base.json` si existe; si no, el
   `linea-base-*.json` más reciente de `${CLAUDE_PLUGIN_ROOT}/docs/`. Compara el bloque
   `indicadores`, que está normalizado por 100 prompts de la persona:
   - reescritura tras pausas de 60 min o más;
   - contexto medio y lectura de caché por turno del hilo principal;
   - coste o tokens por ejecución de cada tipo de subagente;
   - salida por turno;
   - caracteres medios por Read y Bash, y proporción de lecturas con rango.
3. Escribe `~/equipo/consumo/AAAA-MM-DD.md` (crea la carpeta si no existe) con:
   - los 5 focos de consumo del periodo, con su peso;
   - la variación de cada indicador frente a la línea base;
   - una recomendación concreta para el siguiente periodo;
   - una nota de método: los USD son una estimación con precios implícitos, no facturación, y un
     periodo con menos trabajo no es un ahorro (por eso se normaliza por prompts).
4. Devuelve como máximo 15 líneas con lo más relevante y la ruta del informe.

Si la persona pega la salida de `/usage`, contrasta la línea `Prompt cache (main)` con las roturas
que detecta el script.
