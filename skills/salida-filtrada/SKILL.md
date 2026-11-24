---
name: salida-filtrada
description: Úsala antes de comandos con salida potencialmente larga (builds, tests, instaladores, docker logs, journalctl, git log, find, curl a APIs) o de herramientas MCP que devuelven mucho texto. Mide, filtra por señal y guarda lo completo en un archivo.
---

# Salida filtrada

Unas pocas salidas largas suman la mayor parte del volumen de Bash, y lo que entra en el contexto se
queda ahí y se relee en cada turno. La regla: que entre la señal y quede a mano el resto.

## Recetas

| Caso | En vez de | Usa |
|---|---|---|
| Tamaño desconocido | `comando` | `comando > /ruta/salida.txt 2>&1; echo "exit=$?"; wc -l /ruta/salida.txt` y luego `head`, `tail` o `grep` sobre el archivo |
| Tests y builds | salida completa | `--quiet` o `-q`, y `2>&1 \| tail -n 60`; ante un fallo, `grep -n -E 'FAIL\|Error' -A 15 \| head -n 80` |
| Instaladores (`apt`, `pip`, `npm`) | salida completa | `-q` y solo el código de salida; si falla, las 40 últimas líneas |
| Logs de servicios | `docker logs x` | `docker logs --tail 100 x`, `journalctl -u x -n 50 --no-pager` |
| Git | `git log`, `git status` | `git log --oneline -n 20`, `git status --porcelain`, `git diff --stat` antes de `git diff` |
| Búsquedas | `find /` | `find <ruta> -name ... \| head -n 50` |
| JSON de APIs | volcar la respuesta | `python3 -c` para extraer los campos que importan (no hay `jq`) |
| Error | el log entero | la última aparición con 20 líneas de contexto |

Guarda las salidas completas en el scratchpad de la sesión o en la carpeta del proyecto, nunca en
`/tmp` suelto, y menciona la ruta si la persona puede necesitarla.

## Herramientas MCP

- Pide paginación y solo los campos necesarios.
- En REA, exporta la evidencia y cita lo relevante en lugar de volcar el pseudocódigo entero.
- En el navegador, mejor el texto de la página o el DOM que capturas.

## No filtres a ciegas

Si recortar puede esconder justo la línea que importa (un diff que vas a revisar, un archivo de
configuración), lee el rango concreto en lugar de recortar. Ahorrar tokens no justifica decidir con
información incompleta.

El hook opcional `filtrar_salida` (desactivado por defecto) aplica estas reglas de forma automática y
deja siempre la salida completa en un archivo.
