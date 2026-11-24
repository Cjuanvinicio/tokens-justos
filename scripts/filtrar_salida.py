#!/usr/bin/env python3
"""Hook opcional de tokens-justos: recorta salidas largas de Bash (PostToolUse, Bash).

DESACTIVADO por defecto. Se activa si la opción del plugin filtro_bash es true o si la variable
TOKENS_JUSTOS_FILTRO_BASH=1 (basta con una de las dos; ver docs/instalacion.md).

Qué hace, solo si stdout o stderr pasan de umbral_bash_chars (8000):
1. Guarda la salida completa en un archivo privado (0600) del scratchpad. Si no puede guardarla,
   no recorta nada.
2. Limpia sin perder información útil: códigos ANSI, barras de progreso con retorno de carro y
   líneas repetidas seguidas (se dejan una vez con "[xN]").
3. Si sigue siendo larga y el comando no es una lectura deliberada (cat, sed, head, tail, grep,
   diff, git diff/show, jq, awk...), conserva las 20 primeras líneas, las que contienen
   error/warn/fail/traceback/exception/denied/fatal (con la siguiente) y las 60 últimas.
4. Añade "[tokens-justos: N de M líneas omitidas; salida completa en <ruta>]".

Garantías: no cambia el comando ni su código de salida, no decide permisos, conserva el resto
de campos de la respuesta de Bash y falla en abierto (ante cualquier duda, Claude ve el original).
"""
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import time

# OSC acotado y sin ESC dentro: la versión sin límite era cuadrática (80k car. de "\x1b]" = 12 s).
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]{0,4096}(?:\x07|\x1b\\)")
SENAL = re.compile(r"error|warn|fail|traceback|exception|denied|fatal|panic|critical", re.I)
LECTURA = re.compile(r"^\s*(sudo\s+(-\S+\s+)*)?(cat|bat|sed|head|tail|less|more|grep|egrep|rg|awk|jq|diff|"
                     r"nl|cut|sort|uniq|column|xxd|od|strings|git\s+(diff|show|blame|log\s.*-p))\b")
PRIMERAS, ULTIMAS = 20, 60


def opcion(nombre, env, defecto):
    """Variable de entorno (para una sesión) > opción del plugin (/config) > valor por defecto."""
    v = os.environ.get(env)
    if v in (None, ""):
        v = os.environ.get("CLAUDE_PLUGIN_OPTION_" + nombre.upper())
    return defecto if v in (None, "") else str(v).strip()


def activo(v):
    return str(v).strip().lower() in ("1", "true", "si", "sí", "yes", "on")


def limpiar(texto):
    """ANSI fuera, progreso con \\r reducido a su último estado, repeticiones seguidas comprimidas."""
    texto = ANSI.sub("", texto)
    lineas = []
    for ln in texto.split("\n"):
        if "\r" in ln:
            trozos = [t for t in ln.split("\r") if t.strip()]
            ln = trozos[-1] if trozos else ""
        lineas.append(ln)
    out, prev, n = [], None, 0
    for ln in lineas:
        if ln == prev:
            n += 1
            continue
        if n > 1:
            out[-1] = out[-1] + "  [x%d]" % n
        out.append(ln)
        prev, n = ln, 1
    if n > 1:
        out[-1] = out[-1] + "  [x%d]" % n
    return out


def recortar(lineas):
    """Primeras, con señal (y la siguiente) y últimas. Devuelve (lineas, omitidas)."""
    total = len(lineas)
    if total <= PRIMERAS + ULTIMAS + 10:
        return lineas, 0
    keep = set(range(PRIMERAS)) | set(range(total - ULTIMAS, total))
    senal = [i for i in range(PRIMERAS, total - ULTIMAS) if SENAL.search(lineas[i])]
    for i in senal[-200:]:
        keep.update((i, i + 1))
    out, omitidas, hueco = [], 0, 0
    for i, ln in enumerate(lineas):
        if i in keep:
            if hueco:
                out.append("  [... %d líneas omitidas ...]" % hueco)
                hueco = 0
            out.append(ln)
        else:
            hueco += 1
            omitidas += 1
    return out, omitidas


def guardar(data, stdout, stderr, comando):
    scratch = data.get("scratchpad_dir")
    base = scratch if isinstance(scratch, str) and os.path.isdir(scratch) else os.path.join(
        tempfile.gettempdir(), "tokens-justos-%d" % os.getuid())
    d = os.path.join(base, "tokens-justos", "bash")
    os.makedirs(d, mode=0o700, exist_ok=True)
    st = os.lstat(d)                   # solo un directorio propio, no enlazado y no escribible por otros
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
        raise OSError("directorio no fiable: %s" % d)
    h = hashlib.sha1((str(data.get("tool_use_id")) + comando).encode()).hexdigest()[:8]
    ruta = os.path.join(d, "salida-%s-%s.txt" % (time.strftime("%Y%m%d-%H%M%S"), h))
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", errors="replace") as fh:
        fh.write("$ %s\n\n===== stdout =====\n%s\n\n===== stderr =====\n%s\n" % (comando, stdout, stderr))
    return ruta


def procesar(texto, deliberada, umbral):
    if len(texto) <= umbral:
        return texto, 0, texto.count("\n") + 1
    lineas = limpiar(texto)
    total = len(lineas)
    omitidas = 0
    if not deliberada and len("\n".join(lineas)) > umbral:
        lineas, omitidas = recortar(lineas)
    return "\n".join(lineas), omitidas, total


def main():
    if not (activo(os.environ.get("CLAUDE_PLUGIN_OPTION_FILTRO_BASH", ""))
            or activo(os.environ.get("TOKENS_JUSTOS_FILTRO_BASH", ""))):
        return 0
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict) or data.get("tool_name") != "Bash":
        return 0
    resp = data.get("tool_response")
    if not isinstance(resp, dict) or resp.get("isImage"):
        return 0
    stdout, stderr = resp.get("stdout"), resp.get("stderr")
    if not isinstance(stdout, str) or not isinstance(stderr, str):
        return 0
    try:
        umbral = max(2000, int(float(opcion("umbral_bash_chars", "TOKENS_JUSTOS_UMBRAL_BASH", "8000"))))
    except ValueError:
        umbral = 8000
    if len(stdout) <= umbral and len(stderr) <= umbral:
        return 0
    comando = str((data.get("tool_input") or {}).get("command") or "")
    deliberada = bool(LECTURA.match(comando)) and "|" not in comando

    nuevo_out, om_out, tot_out = procesar(stdout, deliberada, umbral)
    nuevo_err, om_err, tot_err = procesar(stderr, deliberada, umbral)
    if len(nuevo_out) + len(nuevo_err) > 0.8 * (len(stdout) + len(stderr)):
        return 0                       # ahorro pequeño: mejor no tocar
    ruta = guardar(data, stdout, stderr, comando)   # si falla, excepción y no se recorta
    nota = "[tokens-justos: %d de %d líneas omitidas%s; salida completa en %s]" % (
        om_out + om_err, tot_out + tot_err,
        "" if om_out + om_err else " (solo limpieza de progreso y repeticiones)", ruta)
    nueva = dict(resp)
    nueva["stdout"] = nuevo_out + ("\n" if nuevo_out and not nuevo_out.endswith("\n") else "") + nota
    nueva["stderr"] = nuevo_err
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": nueva}},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:          # falla en abierto: Claude ve la salida original
        print("tokens-justos filtrar_salida: %s" % e, file=sys.stderr)
        sys.exit(0)
