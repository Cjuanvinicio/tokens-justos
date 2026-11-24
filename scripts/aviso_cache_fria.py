#!/usr/bin/env python3
"""Hook de tokens-justos: aviso de caché fría al volver de una pausa (UserPromptSubmit y SessionStart).

Qué hace:
- Mira el último turno del modelo en el transcript (o los campos oficiales de SessionStart al
  reanudar) y, si la pausa supera el TTL de la caché y el contexto es grande, avisa a la persona
  de cuánto va a reescribir y de sus opciones.
- Modo "avisar" (por defecto): mensaje visible para la persona y una nota breve para Claude.
  No bloquea nada.
- Modo "bloquear-una-vez" (opcional, lo decide la persona): retiene el primer mensaje tras la
  pausa, una sola vez por pausa; reenviarlo continúa. No toca permisos de herramientas.
- Modo "off": no hace nada.

Garantías: nunca aprueba ni deniega permisos, falla en abierto (cualquier error = salir 0 sin
salida) y solo usa la biblioteca estándar.

Configuración (opción del plugin o variable de entorno):
  aviso_cache            / TOKENS_JUSTOS_AVISO_CACHE     avisar | bloquear-una-vez | off
  umbral_contexto_k      / TOKENS_JUSTOS_UMBRAL_CONTEXTO_K  150 (miles de tokens)
  ttl_cache_min          / TOKENS_JUSTOS_TTL_MIN            60 (1 h con suscripción; 5 con API)
"""
import json
import os
import stat
import sys
import tempfile
import time
from datetime import datetime

MARGEN_MIN = 2            # avisar un poco antes de que caduque del todo
VENTANA_REENVIO_S = 15 * 60
MAX_LECTURA = 64 * 1024 * 1024


def opcion(nombre, env, defecto):
    """Variable de entorno (para una sesión) > opción del plugin (/config) > valor por defecto."""
    v = os.environ.get(env)
    if v in (None, ""):
        v = os.environ.get("CLAUDE_PLUGIN_OPTION_" + nombre.upper())
    return defecto if v in (None, "") else str(v).strip()


def numero(nombre, env, defecto):
    try:
        return float(opcion(nombre, env, defecto))
    except ValueError:
        return float(defecto)


def dir_privado(ruta):
    """Crea (0700) o acepta un directorio solo si es nuestro, no es un enlace y nadie más puede escribir.

    Evita que otro usuario de la máquina prepare /tmp/tokens-justos-<uid> o un enlace simbólico.
    """
    os.makedirs(ruta, mode=0o700, exist_ok=True)
    st = os.lstat(ruta)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
        raise OSError("directorio no fiable: %s" % ruta)
    return ruta


def escribir_json(ruta, datos):
    """Escritura atómica con temporal único 0600 (sin carreras entre sesiones paralelas)."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(ruta), prefix=".tj-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(datos, fh)
        os.replace(tmp, ruta)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def dir_estado():
    base = os.environ.get("TOKENS_JUSTOS_STATE") or os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(
        tempfile.gettempdir(), "tokens-justos-%d" % os.getuid())
    return dir_privado(base)


def cargar_estado():
    ruta = os.path.join(dir_estado(), "aviso_cache.json")
    try:
        with open(ruta, encoding="utf-8") as fh:
            est = json.load(fh)
    except Exception:
        est = {}
    limite = time.time() - 7 * 86400
    return ruta, {k: v for k, v in est.items() if isinstance(v, dict) and v.get("t", 0) > limite}


def guardar_estado(ruta, est):
    escribir_json(ruta, est)


def ultimo_turno(transcript):
    """Devuelve (timestamp_iso, contexto) del último turno del modelo con usage, o None.

    Si después del último turno hay una compactación, devuelve None (el contexto ya es pequeño).
    Lee el archivo desde el final por bloques crecientes para no cargar transcripts enormes.
    """
    try:
        tam = os.path.getsize(transcript)
    except OSError:
        return None
    bloque = 2 * 1024 * 1024
    with open(transcript, "rb") as fh:
        while True:
            ini = max(0, tam - bloque)
            fh.seek(ini)
            datos = fh.read(tam - ini)
            lineas = datos.split(b"\n")
            if ini > 0:
                lineas = lineas[1:]          # la primera puede estar cortada
            for raw in reversed(lineas):
                raw = raw.strip()
                if not raw.startswith(b"{"):
                    continue
                if b'"compact_boundary"' not in raw and b'"usage"' not in raw:
                    continue
                try:
                    d = json.loads(raw)
                except Exception:
                    continue
                if d.get("type") == "system" and d.get("subtype") == "compact_boundary":
                    return None
                if d.get("type") != "assistant" or d.get("isSidechain"):
                    continue
                m = d.get("message") or {}
                u = m.get("usage")
                if not isinstance(u, dict) or m.get("model") == "<synthetic>":
                    continue
                ctx = sum(int(u.get(k) or 0) for k in
                          ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                return d.get("timestamp") or "", ctx
            if ini == 0 or bloque >= MAX_LECTURA:
                return None
            bloque = min(bloque * 4, MAX_LECTURA)   # tope real: 2+8+32+64 MB en el peor caso


def segundos_desde(ts):
    t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return time.time() - t.timestamp()


def mensaje(pausa_min, ctx, usd=None):
    k = round(ctx / 1000)
    coste = " (≈%.2f USD equivalentes)" % usd if isinstance(usd, (int, float)) else ""
    return (
        "tokens-justos: la caché de esta conversación ha caducado (pausa de %d min). "
        "El próximo mensaje reescribe ≈%dk tokens de contexto%s, lo mismo que ≈20-40 turnos "
        "con la caché caliente. Opciones: 1) /compact <qué conservar> para seguir con un contexto "
        "pequeño; 2) sesión nueva leyendo el traspaso, si lo hay; 3) continuar tal cual."
        % (pausa_min, k, coste))


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(data, dict):
        return 0
    modo = opcion("aviso_cache", "TOKENS_JUSTOS_AVISO_CACHE", "avisar").lower()
    if modo in ("off", "no", "false", "0"):
        return 0
    umbral = numero("umbral_contexto_k", "TOKENS_JUSTOS_UMBRAL_CONTEXTO_K", 150) * 1000
    ttl = numero("ttl_cache_min", "TOKENS_JUSTOS_TTL_MIN", 60)
    limite_s = max(1.0, ttl - MARGEN_MIN) * 60 if ttl > 5 else ttl * 60
    evento = data.get("hook_event_name") or ""
    sesion = str(data.get("session_id") or "?")

    if evento == "SessionStart":
        # Campos oficiales al reanudar (v2.1.251+): no hace falta leer el transcript.
        if not data.get("prompt_cache_likely_expired"):
            return 0
        ctx = int(data.get("context_tokens") or 0)
        if ctx < umbral:
            return 0
        pausa_min = int((data.get("seconds_since_last_response") or 0) // 60)
        ruta, est = cargar_estado()
        est["ss:" + sesion] = {"t": time.time()}
        guardar_estado(ruta, est)
        print(json.dumps({"systemMessage": mensaje(pausa_min, ctx, data.get("estimated_cache_write_usd"))},
                         ensure_ascii=False))
        return 0

    if evento != "UserPromptSubmit":
        return 0
    transcript = data.get("transcript_path")
    if not transcript:
        return 0
    ultimo = ultimo_turno(transcript)
    if not ultimo or not ultimo[0]:
        return 0
    ts, ctx = ultimo
    pausa_s = segundos_desde(ts)
    if pausa_s < limite_s or ctx < umbral:
        return 0

    ruta, est = cargar_estado()
    clave = sesion + "|" + ts
    previo = est.get(clave)
    if previo:
        return 0                      # ya avisado (o ya retenido y reenviado): dejar pasar
    ss = est.get("ss:" + sesion)
    avisado_al_reanudar = bool(ss and time.time() - ss.get("t", 0) < VENTANA_REENVIO_S)
    est[clave] = {"t": time.time(), "modo": modo}
    guardar_estado(ruta, est)

    texto = mensaje(int(pausa_s // 60), ctx)
    if modo == "bloquear-una-vez" and not avisado_al_reanudar:
        print(json.dumps({"decision": "block",
                          "reason": texto + " Para continuar tal cual, reenvía el mismo mensaje."},
                         ensure_ascii=False))
        return 0
    salida = {"hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": (
            "[tokens-justos] Este turno reescribe la caché (≈%dk tokens tras %d min de pausa). "
            "Si la persona cambia de tema o la sesión es muy grande, recuérdale en una sola línea al final "
            "que /compact <foco> ahora abarata los turnos siguientes; no lo repitas."
            % (round(ctx / 1000), int(pausa_s // 60)))}}
    if not avisado_al_reanudar:
        salida["systemMessage"] = texto
    print(json.dumps(salida, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:          # falla en abierto: nunca bloquear por un error propio
        print("tokens-justos aviso_cache_fria: %s" % e, file=sys.stderr)
        sys.exit(0)
