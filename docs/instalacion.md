# Instalación, opciones y verificación de tokens-justos

Todo lo de esta página cambia la configuración de Claude Code de la persona: es **[APROBACIÓN]**.
Conviene hacerlo **entre sesiones**: activar el plugin no rompe la caché, pero así cada sesión
arranca ya con las skills y los hooks.

## 1. Requisitos

- Claude Code 2.1.331 o posterior (probado en 2.1.331). Las `options` de `userConfig` piden 2.1.271
  o posterior, y los campos de reanudación de `SessionStart`, 2.1.251 o posterior.
- `python3` (3.8 o posterior) y `sh`. Opcional: Pillow (PIL) para reducir imágenes; sin ella, ese
  hook no hace nada y Read lee el original.
- Sin red, sin binarios de terceros y sin dependencias que instalar.

## 2. Instalar

Desde la copia local del repositorio (es su propio marketplace):

```sh
claude plugin validate ~/proyectos/tokens-justos
claude plugin marketplace add ~/proyectos/tokens-justos
claude plugin install tokens-justos@tokens-justos
```

O desde GitHub (repositorio privado; usa las credenciales de `gh`/git):

```sh
claude plugin marketplace add Cjuanvinicio/tokens-justos
claude plugin install tokens-justos@tokens-justos
```

Después de cambiar el repositorio: `claude plugin update tokens-justos@tokens-justos` y reiniciar la
sesión. Para quitarlo: `claude plugin uninstall tokens-justos@tokens-justos`.

## 3. Qué se activa

| Pieza | Por defecto | Qué hace |
|---|---|---|
| 6 skills automáticas | Activas | Solo su descripción (≈1,4k caracteres en total) entra en el listado; el cuerpo se carga al usarlas |
| `auditoria-consumo` | Manual | `/tokens-justos:auditoria-consumo [desde] [hasta]`; corre en un subagente Sonnet y no ensucia el hilo |
| Aviso de caché fría (`UserPromptSubmit` y `SessionStart` al reanudar) | `avisar` | Mensaje para la persona si la pausa supera el TTL y el contexto pasa de 150k; no bloquea |
| Reducción de imágenes (`PreToolUse` de Read) | Activa | Copia a 1280 px en el scratchpad si la imagen pasa de 1600 px; el original no se toca |
| Filtro de Bash (`PostToolUse` de Bash) | **Desactivado** | Ver apartado 5 |

Ningún hook aprueba ni deniega permisos (no existe ningún `deny`, tampoco para PDF): solo avisan, añaden
contexto o sustituyen la copia de la imagen que se lee. La única excepción de comportamiento es el modo
opcional `bloquear-una-vez` (apartado 4), que retiene un mensaje una vez por pausa.

Si un hook falla (sin Python, sin PIL, JSON raro, error propio), sale con código 0 sin salida y
Claude Code sigue como si no existiera (`onFailure: "continue"`).

Todos los hooks entran por `sh -c 'sh "$1" <modo>; exit 0' tokens-justos .../scripts/puerta.sh`. El
envoltorio existe porque `python3 script-que-no-existe` y `sh script-que-no-existe` salen con código 2,
que Claude Code interpreta como bloqueo (rechazaría cada prompt y cada Read) si el plugin se mueve o
se borra a medias. Con el envoltorio, sin `python3` o sin los scripts, el hook sale 0 y no hace nada.

Límites de seguridad de la reducción de imágenes: Claude Code evalúa los permisos contra la ruta que
devuelve el hook (la copia del scratchpad), no contra la original. Por eso solo se reducen imágenes
cuyo destino real (symlinks resueltos) está dentro del proyecto (`cwd`, `CLAUDE_PROJECT_DIR`) o del
scratchpad, y no se reduce nada si alguna configuración (`~/.claude/settings*.json`,
`.claude/settings*.json` del proyecto o la gestionada) tiene reglas `deny`/`ask` de `Read` o no se
puede leer. PIL solo abre PNG, JPEG, GIF y WEBP (nunca EPS/PS, que llamarían a Ghostscript) y se
ignoran imágenes de más de 60 Mpx.

Archivos que escriben los hooks: estado (`aviso_cache.json`, `imagenes_reducidas.json`, solo rutas de
imagen, sesión y hora) en `CLAUDE_PLUGIN_DATA`; copias reducidas y salidas de Bash en el scratchpad.
Si falta el scratchpad o `CLAUDE_PLUGIN_DATA`, usan `/tmp/tokens-justos-<uid>` (0700; se rechaza si no
es del usuario, es un enlace o lo puede escribir otro), que no se limpia hasta que el sistema vacía
`/tmp`. Las escrituras son atómicas con temporales únicos 0600.

## 4. Opciones

Se cambian en `/config` (fila del plugin) o con `claude plugin configure tokens-justos@tokens-justos`.
Cada opción tiene también una variable de entorno equivalente, útil para una sola sesión.

| Opción | Variable | Valor por defecto | Para qué |
|---|---|---|---|
| `aviso_cache` | `TOKENS_JUSTOS_AVISO_CACHE` | `avisar` | `avisar`, `bloquear-una-vez` u `off` |
| `umbral_contexto_k` | `TOKENS_JUSTOS_UMBRAL_CONTEXTO_K` | 150 | Contexto mínimo (miles de tokens) para avisar |
| `ttl_cache_min` | `TOKENS_JUSTOS_TTL_MIN` | 60 | TTL del hilo principal: 60 con suscripción, 5 con clave de API |
| `reducir_imagenes` | `TOKENS_JUSTOS_REDUCIR_IMAGENES` | `true` | Reducción de imágenes grandes |
| `imagen_lado_max` | `TOKENS_JUSTOS_IMAGEN_LADO_MAX` | 1280 | Lado mayor de la copia reducida |
| `filtro_bash` | `TOKENS_JUSTOS_FILTRO_BASH` | `false` | Filtro de salidas largas de Bash |
| `umbral_bash_chars` | `TOKENS_JUSTOS_UMBRAL_BASH` | 8000 | Tamaño a partir del cual se filtra |

Si la variable de entorno está puesta, manda sobre la opción del plugin (sirve para probar algo en
una sola sesión). En `filtro_bash` basta con que una de las dos esté activa.

Vías de escape para imágenes: `TOKENS_JUSTOS_HIRES=1`, rutas con una carpeta `diseno` o `design`,
nombres que contienen `hires`, o volver a pedir la misma imagen original antes de 15 minutos.

### Modo `bloquear-una-vez` del aviso de caché

Retiene el primer mensaje tras una pausa larga con mucho contexto y muestra las opciones
(`/compact <foco>`, sesión nueva con traspaso, o continuar). Reenviar el mismo mensaje continúa; solo
ocurre una vez por pausa. Es lo que más ahorra, porque el aviso normal llega cuando el mensaje ya ha
salido. Bloquear un mensaje de la persona es una decisión suya: por eso viene desactivado.

## 5. Activar el filtro de Bash (opcional)

1. `/config` y poner `filtro_bash` a `true`; o, para probarlo en una sola sesión, arrancar con
   `TOKENS_JUSTOS_FILTRO_BASH=1 claude`. Para dejarlo fijo sin `/config`, añadir
   `"TOKENS_JUSTOS_FILTRO_BASH": "1"` al bloque `env` de `~/.claude/settings.json`.
2. Qué hace con salidas de más de 8000 caracteres:
   - guarda la salida completa en `<scratchpad>/tokens-justos/bash/salida-*.txt` con permisos 0600;
     si no puede guardarla, no recorta;
   - quita códigos ANSI, barras de progreso y líneas repetidas seguidas;
   - salvo en lecturas deliberadas (`cat`, `sed`, `head`, `tail`, `grep`, `diff`, `git diff`,
     `git show`, `jq`, `awk`...), conserva las 20 primeras líneas, las que tienen
     error/warn/fail/traceback/exception/denied/fatal y las 60 últimas;
   - termina con `[tokens-justos: N de M líneas omitidas; salida completa en <ruta>]`.
3. No cambia el comando ni su código de salida y conserva el resto de campos de la respuesta.
4. Cuando está desactivado, la puerta en `sh` sale sin arrancar Python (coste ≈1 ms por llamada).

Las salidas guardadas pueden contener datos sensibles, igual que el propio transcript: viven en el
scratchpad de la sesión, que es privado y se limpia con él.

## 6. Verificar tras instalar

1. `claude plugin list` debe mostrar `tokens-justos@tokens-justos` activo.
2. En una sesión nueva, `/context` debe listar las 6 skills automáticas (la manual no aparece).
3. Imagen: pedir a Claude que lea una captura de más de 1600 px; la respuesta del hook menciona
   "Imagen reducida de ... a ...". **Comprobación pendiente [S]:** en modo auto, la documentación
   avisa de que un `updatedInput` sin `permissionDecision` puede provocar una denegación ("a hook
   changed this call's input after auto mode reviewed it"). Si pasa, Claude repite la lectura, la
   segunda pasa sin reducir y no se rompe nada, pero no hay ahorro; en ese caso, poner
   `reducir_imagenes` a `false`.
4. Caché fría: en la primera vuelta tras más de 1 h con más de 150k de contexto debe aparecer el
   aviso "tokens-justos: la caché de esta conversación ha caducado...".
5. Medición: `tools/medir-linea-base.sh 14 ~/equipo/consumo/medicion-AAAA-MM-DD.json` a las dos
   semanas y comparar el bloque `indicadores` con `docs/linea-base-2026-11-24.json`, o ejecutar
   `/tokens-justos:auditoria-consumo`.

## 7. Pruebas del repositorio

```sh
cd ~/proyectos/tokens-justos
for f in scripts/*.py tests/*.py; do python3 -I -m py_compile "$f"; done
python3 -I -m unittest discover -s tests -v
claude plugin validate --strict .
```
