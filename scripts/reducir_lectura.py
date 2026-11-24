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
- Seguridad: Claude Code evalúa los permisos contra la ruta que devuelve el hook (la copia), no
  contra la original. Para no abrir un atajo a los permisos solo reduce imágenes cuyo destino real
  (symlinks resueltos) está dentro del proyecto (cwd, CLAUDE_PROJECT_DIR) o del scratchpad, y no
  reduce nada si hay reglas deny/ask de Read en la configuración. PIL solo abre PNG, JPEG, GIF y
  WEBP (nunca EPS/PS, que llamarían a Ghostscript) y se descartan imágenes de más de 60 Mpx.

Garantías: no devuelve permissionDecision (el flujo de permisos queda intacto), falla en abierto
(sin PIL o ante cualquier error, sale 0 sin salida y Read lee el original) y no usa red.
"""
import hashlib
import json
import os
import stat
import sys
import tempfile
import time

EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp")
VENTANA_REPETIR_S = 15 * 60
FORMATOS = ("PNG", "JPEG", "GIF", "WEBP")   # PIL no prueba otros decodificadores (EPS -> Ghostscript)
MAX_PIXELES = 60_000_000                    # bombas de descompresión y memoria en el miniserver


def opcion(nombre, env, defecto):
    """Variable de entorno (para una sesión) > opción del plugin (/config) > valor por defecto."""
    v = os.environ.get(env)
    if v in (None, ""):
        v = os.environ.get("CLAUDE_PLUGIN_OPTION_" + nombre.upper())
    return defecto if v in (None, "") else str(v).strip()


def activo(v):
    return str(v).strip().lower() in ("1", "true", "si", "sí", "yes", "on")


def dir_privado(ruta):
    """Crea (0700) o acepta un directorio solo si es nuestro, no es un enlace y nadie más puede escribir."""
    os.makedirs(ruta, mode=0o700, exist_ok=True)
    st = os.lstat(ruta)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
        raise OSError("directorio no fiable: %s" % ruta)
    return ruta


def temporal(d, suf):
    """Temporal único 0600 en d (sin carreras entre lecturas paralelas)."""
    return tempfile.mkstemp(dir=d, prefix=".tj-", suffix=suf)


def borrar(ruta):
    try:
        os.unlink(ruta)
    except OSError:
        pass


def dir_salida(data):
    scratch = data.get("scratchpad_dir")
    base = scratch if isinstance(scratch, str) and os.path.isdir(scratch) else os.path.join(
        tempfile.gettempdir(), "tokens-justos-%d" % os.getuid())
    return dir_privado(os.path.join(base, "tokens-justos", "imagenes"))


def dir_estado():
    base = os.environ.get("TOKENS_JUSTOS_STATE") or os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(
        tempfile.gettempdir(), "tokens-justos-%d" % os.getuid())
    return dir_privado(base)


def dentro(real, raiz):
    if not isinstance(raiz, str) or not raiz:
        return False
    raiz = os.path.realpath(raiz)
    try:
        return os.path.commonpath([real, raiz]) == raiz
    except ValueError:
        return False


def raices(data):
    return [data.get("cwd"), os.environ.get("CLAUDE_PROJECT_DIR"), data.get("scratchpad_dir")]


def hay_reglas_read(data):
    """True si alguna configuración tiene reglas deny/ask de Read (o no se puede leer): no reducir.

    La copia reducida vive en el scratchpad, así que esas reglas no se aplicarían a ella.
    """
    archivos = [os.path.expanduser("~/.claude/settings.json"), os.path.expanduser("~/.claude/settings.local.json"),
                "/etc/claude-code/managed-settings.json"]
    for r in raices(data)[:2]:
        if isinstance(r, str) and r:
            archivos += [os.path.join(r, ".claude", "settings.json"), os.path.join(r, ".claude", "settings.local.json")]
    for f in archivos:
        try:
            with open(f, encoding="utf-8") as fh:
                cfg = json.load(fh)
        except FileNotFoundError:
            continue
        except Exception:
            return True                     # ante la duda, no tocar la lectura
        perm = cfg.get("permissions") if isinstance(cfg, dict) else None
        if not isinstance(perm, dict):
            continue
        for clave in ("deny", "ask"):
            reglas = perm.get(clave) or []
            if not isinstance(reglas, list) or any(str(x).strip().startswith("Read") for x in reglas):
                return True
    return False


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
    fd, tmp = temporal(os.path.dirname(f), ".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(est, fh)
        os.replace(tmp, f)
    except BaseException:
        borrar(tmp)
        raise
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
    real = os.path.realpath(ruta)
    if not any(dentro(real, r) for r in raices(data)) or hay_reglas_read(data):
        return 0                       # fuera del proyecto o con reglas de Read: lectura normal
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

    with Image.open(real, formats=FORMATOS) as im:
        ancho, alto = im.size
        if max(ancho, alto) <= lado * 1.25 or ancho * alto > MAX_PIXELES:
            return 0
        if repetida(real, str(data.get("session_id") or "?")):
            return 0
        st = os.stat(real)
        h = hashlib.sha1(("%s|%d|%d|%d" % (real, st.st_mtime_ns, st.st_size, lado))
                         .encode()).hexdigest()[:10]
        base = os.path.splitext(os.path.basename(ruta))[0][:60]
        es_jpeg = im.format == "JPEG"
        d = dir_salida(data)
        destino = os.path.join(d, "%s-%s-%d.%s" % (base, h, lado, "jpg" if es_jpeg else "png"))
        if os.path.dirname(destino) != d:
            return 0
        if os.path.lexists(destino) and (os.path.islink(destino) or not os.path.isfile(destino)):
            return 0                   # algo raro en el sitio de la copia: no redirigir la lectura
        if not os.path.isfile(destino):
            im.seek(0)
            copia = im.copy()
            copia.thumbnail((lado, lado), Image.LANCZOS)
            fd, tmp = temporal(d, ".tmp")
            try:
                with os.fdopen(fd, "wb") as fh:
                    if es_jpeg:
                        copia.convert("RGB").save(fh, "JPEG", quality=85, optimize=True)
                    else:
                        if copia.mode not in ("RGB", "RGBA", "L", "LA"):
                            copia = copia.convert("RGBA")
                        copia.save(fh, "PNG", optimize=True)
                os.replace(tmp, destino)
            except BaseException:
                borrar(tmp)
                raise
        with Image.open(destino, formats=("PNG", "JPEG")) as red:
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
