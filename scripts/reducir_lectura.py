#!/usr/bin/env python3
"""Hook de tokens-justos: reduce imágenes grandes antes de que Read las meta en el contexto (PreToolUse, Read).

Qué hace:
- Si Read va a abrir una imagen (png, jpg, jpeg, gif, webp) con el lado mayor por encima del umbral
  (1,25 x imagen_lado_max; 1600 px por defecto), crea con PIL una copia a imagen_lado_max (1280 px)
  en el scratchpad de la sesión y devuelve updatedInput con esa ruta. El original no se toca.
- Añade una nota para Claude con la ruta del original. Si Claude vuelve a pedir la misma imagen
  original en los 15 minutos siguientes, pasa sin reducir (vía de escape para el detalle fino).
- No reduce si: TOKENS_JUSTOS_HIRES=1, la opción reducir_imagenes está desactivada, la ruta tiene
  una carpeta "diseno" o "design", o el nombre contiene "hires".
- PDF: no hace nada. Read ya exige "pages" en los PDF de más de 10 páginas.

Garantías: no devuelve permissionDecision (el flujo de permisos queda intacto), falla en abierto
(sin PIL o ante cualquier error, sale 0 sin salida y Read lee el original) y no usa red.
"""
import hashlib
import json
import os
import sys
import tempfile
import time

EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp")
VENTANA_REPETIR_S = 15 * 60


def opcion(nombre, env, defecto):
    """Variable de entorno (para una sesión) > opción del plugin (/config) > valor por defecto."""
    v = os.environ.get(env)
    if v in (None, ""):
        v = os.environ.get("CLAUDE_PLUGIN_OPTION_" + nombre.upper())
    return defecto if v in (None, "") else str(v).strip()


def activo(v):
    return str(v).strip().lower() in ("1", "true", "si", "sí", "yes", "on")


def dir_salida(data):
    scratch = data.get("scratchpad_dir")
    base = scratch if scratch and os.path.isdir(scratch) else os.path.join(
        tempfile.gettempdir(), "tokens-justos-%d" % os.getuid())
    d = os.path.join(base, "tokens-justos", "imagenes")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def dir_estado():
    base = os.environ.get("TOKENS_JUSTOS_STATE") or os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(
        tempfile.gettempdir(), "tokens-justos-%d" % os.getuid())
    os.makedirs(base, mode=0o700, exist_ok=True)
    return base


def repetida(ruta_original, sesion):
    """True si esta imagen ya se redujo hace poco en esta sesión (segunda petición = quiere el original)."""
    f = os.path.join(dir_estado(), "imagenes_reducidas.json")
    try:
        with open(f, encoding="utf-8") as fh:
            est = json.load(fh)
    except Exception:
        est = {}
    ahora = time.time()
    est = {k: v for k, v in est.items() if isinstance(v, (int, float)) and ahora - v < VENTANA_REPETIR_S}
    clave = sesion + "|" + ruta_original
    if clave in est:
        est.pop(clave)
        resultado = True
    else:
        est[clave] = ahora
        resultado = False
    tmp = f + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(est, fh)
    os.replace(tmp, f)
    return resultado


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict) or data.get("tool_name") != "Read":
        return 0
    entrada = data.get("tool_input")
    if not isinstance(entrada, dict):
        return 0
    ruta = entrada.get("file_path")
    if not isinstance(ruta, str) or not ruta.lower().endswith(EXT) or not os.path.isfile(ruta):
        return 0
    if activo(os.environ.get("TOKENS_JUSTOS_HIRES", "0")):
        return 0
    if not activo(opcion("reducir_imagenes", "TOKENS_JUSTOS_REDUCIR_IMAGENES", "true")):
        return 0
    partes = [p.lower() for p in ruta.split(os.sep)]
    if any(p in ("diseno", "diseño", "design") for p in partes[:-1]) or "hires" in partes[-1]:
        return 0
    try:
        lado = int(float(opcion("imagen_lado_max", "TOKENS_JUSTOS_IMAGEN_LADO_MAX", "1280")))
    except ValueError:
        lado = 1280
    lado = max(256, lado)

    try:
        from PIL import Image          # opcional: sin PIL no se reduce nada
    except Exception:
        return 0

    with Image.open(ruta) as im:
        ancho, alto = im.size
        if max(ancho, alto) <= lado * 1.25:
            return 0
        if repetida(os.path.realpath(ruta), str(data.get("session_id") or "?")):
            return 0
        st = os.stat(ruta)
        h = hashlib.sha1(("%s|%d|%d|%d" % (os.path.realpath(ruta), st.st_mtime_ns, st.st_size, lado))
                         .encode()).hexdigest()[:10]
        base = os.path.splitext(os.path.basename(ruta))[0][:60]
        es_jpeg = im.format == "JPEG"
        destino = os.path.join(dir_salida(data), "%s-%s-%d.%s" % (base, h, lado, "jpg" if es_jpeg else "png"))
        if not os.path.isfile(destino):
            im.seek(0)
            copia = im.copy()
            copia.thumbnail((lado, lado), Image.LANCZOS)
            if es_jpeg:
                copia.convert("RGB").save(destino + ".tmp", "JPEG", quality=85, optimize=True)
            else:
                if copia.mode not in ("RGB", "RGBA", "L", "LA"):
                    copia = copia.convert("RGBA")
                copia.save(destino + ".tmp", "PNG", optimize=True)
            os.replace(destino + ".tmp", destino)
        with Image.open(destino) as red:
            nuevo = red.size

    nueva_entrada = dict(entrada)
    nueva_entrada["file_path"] = destino
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "updatedInput": nueva_entrada,
        "additionalContext": (
            "[tokens-justos] Imagen reducida de %dx%d a %dx%d para ahorrar contexto. Original intacto: %s. "
            "Si necesitas detalle fino, vuelve a leer esa ruta original y pasará sin reducir."
            % (ancho, alto, nuevo[0], nuevo[1], ruta)),
    }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:          # falla en abierto: Read lee el original
        print("tokens-justos reducir_lectura: %s" % e, file=sys.stderr)
        sys.exit(0)
