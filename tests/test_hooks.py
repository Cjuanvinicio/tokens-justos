"""Tests de los hooks: se ejecutan como lo haría Claude Code, con el JSON del evento por stdin.

Ejecutar: python3 -I -m unittest discover -s tests -v
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

RAIZ_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RAIZ_REPO, "scripts")
PUERTA = os.path.join(SCRIPTS, "puerta.sh")
AVISO = os.path.join(SCRIPTS, "aviso_cache_fria.py")

try:
    from PIL import Image
except Exception:          # pragma: no cover
    Image = None


def lanzar(cmd, entrada, env_extra=None):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("CLAUDE_PLUGIN_OPTION_", "TOKENS_JUSTOS_", "CLAUDE_PLUGIN_DATA"))}
    env.update(env_extra or {})
    datos = entrada if isinstance(entrada, str) else json.dumps(entrada)
    r = subprocess.run(cmd, input=datos, capture_output=True, text=True, env=env, timeout=60)
    assert r.returncode == 0, "exit %d: %s" % (r.returncode, r.stderr)
    out = r.stdout.strip()
    assert "permissionDecision" not in out, "un hook nunca debe decidir permisos"
    return json.loads(out) if out else None


def ts_hace(minutos):
    t = datetime.now(timezone.utc) - timedelta(minutes=minutos)
    return t.isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tj-test-")
        self.estado = os.path.join(self.tmp, "estado")
        self.env = {"TOKENS_JUSTOS_STATE": self.estado}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestAvisoCacheFria(Base):
    def transcript(self, minutos, ctx, compactado=False, nombre="t.jsonl"):
        ruta = os.path.join(self.tmp, nombre)
        lineas = [
            {"type": "user", "timestamp": ts_hace(minutos + 1), "message": {"content": "hola"}},
            {"type": "assistant", "timestamp": ts_hace(minutos), "message": {
                "id": "m1", "model": "claude-opus-5-5",
                "usage": {"input_tokens": 1, "cache_creation_input_tokens": 1000,
                          "cache_read_input_tokens": ctx - 1001, "output_tokens": 50}}},
        ]
        if compactado:
            lineas.append({"type": "system", "subtype": "compact_boundary", "timestamp": ts_hace(minutos - 1)})
        with open(ruta, "w") as fh:
            for d in lineas:
                fh.write(json.dumps(d) + "\n")
        return ruta

    def ups(self, transcript, env=None, sesion="s1"):
        e = dict(self.env, **(env or {}))
        return lanzar([sys.executable, "-I", AVISO],
                      {"hook_event_name": "UserPromptSubmit", "session_id": sesion,
                       "transcript_path": transcript, "prompt": "seguimos"}, e)

    def test_avisa_una_vez_sin_bloquear(self):
        t = self.transcript(90, 300000)
        out = self.ups(t)
        self.assertNotIn("decision", out)
        self.assertIn("300k", out["systemMessage"])
        self.assertIn("pausa de 90 min", out["systemMessage"])
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertIn("additionalContext", out["hookSpecificOutput"])
        self.assertIsNone(self.ups(t))             # segunda vez: nada

    def test_bloquear_una_vez_y_reenviar_pasa(self):
        t = self.transcript(90, 300000)
        env = {"CLAUDE_PLUGIN_OPTION_AVISO_CACHE": "bloquear-una-vez"}
        out = self.ups(t, env)
        self.assertEqual(out["decision"], "block")
        self.assertIn("reenvía", out["reason"])
        self.assertIsNone(self.ups(t, env))        # reenvío: pasa

    def test_sin_aviso_si_pausa_corta_contexto_pequeno_o_compactado(self):
        self.assertIsNone(self.ups(self.transcript(30, 300000, nombre="a.jsonl")))
        self.assertIsNone(self.ups(self.transcript(90, 100000, nombre="b.jsonl")))
        self.assertIsNone(self.ups(self.transcript(90, 300000, compactado=True, nombre="c.jsonl")))

    def test_ttl_5_min_y_off(self):
        t = self.transcript(10, 300000)
        self.assertIsNone(self.ups(t, {"TOKENS_JUSTOS_AVISO_CACHE": "off"}))
        self.assertIsNotNone(self.ups(t, {"TOKENS_JUSTOS_TTL_MIN": "5"}))

    def test_session_start_reanudar(self):
        entrada = {"hook_event_name": "SessionStart", "source": "resume", "session_id": "s2",
                   "seconds_since_last_response": 5400, "context_tokens": 400000,
                   "prompt_cache_likely_expired": True, "estimated_cache_write_usd": 3.2}
        out = lanzar([sys.executable, "-I", AVISO], entrada, self.env)
        self.assertIn("400k", out["systemMessage"])
        self.assertIn("3.20 USD", out["systemMessage"])
        # El primer prompt tras reanudar no repite el aviso a la persona ni bloquea
        t = self.transcript(90, 400000)
        out2 = self.ups(t, {"CLAUDE_PLUGIN_OPTION_AVISO_CACHE": "bloquear-una-vez"}, sesion="s2")
        self.assertNotIn("decision", out2)
        self.assertNotIn("systemMessage", out2)
        entrada["prompt_cache_likely_expired"] = False
        self.assertIsNone(lanzar([sys.executable, "-I", AVISO], entrada, self.env))

    def test_falla_en_abierto(self):
        self.assertIsNone(lanzar([sys.executable, "-I", AVISO], "esto no es json", self.env))
        self.assertIsNone(self.ups(os.path.join(self.tmp, "no-existe.jsonl")))


@unittest.skipIf(Image is None, "PIL no disponible")
class TestReducirLectura(Base):
    def imagen(self, nombre, w, h, carpeta=None):
        d = os.path.join(self.tmp, carpeta) if carpeta else self.tmp
        os.makedirs(d, exist_ok=True)
        ruta = os.path.join(d, nombre)
        Image.new("RGB", (w, h), (30, 120, 200)).save(ruta)
        return ruta

    def read(self, ruta, env=None, extra=None):
        entrada = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Read",
                   "tool_input": dict({"file_path": ruta}, **(extra or {})),
                   "scratchpad_dir": self.tmp}
        return lanzar(["sh", PUERTA, "lectura"], entrada, dict(self.env, **(env or {})))

    def test_reduce_imagen_grande_y_segunda_lectura_pasa(self):
        ruta = self.imagen("captura.png", 2400, 1600)
        out = self.read(ruta)
        hso = out["hookSpecificOutput"]
        self.assertEqual(hso["hookEventName"], "PreToolUse")
        nueva = hso["updatedInput"]["file_path"]
        self.assertNotEqual(nueva, ruta)
        with Image.open(nueva) as im:
            self.assertEqual(im.size, (1280, 853))
        with Image.open(ruta) as im:
            self.assertEqual(im.size, (2400, 1600))    # original intacto
        self.assertIn(ruta, hso["additionalContext"])
        self.assertIsNone(self.read(ruta))             # segunda petición: original completo

    def test_conserva_otros_campos_de_entrada(self):
        ruta = self.imagen("foto.jpg", 3000, 2000)
        out = self.read(ruta, extra={"limit": 5})
        self.assertEqual(out["hookSpecificOutput"]["updatedInput"]["limit"], 5)
        self.assertTrue(out["hookSpecificOutput"]["updatedInput"]["file_path"].endswith(".jpg"))

    def test_no_reduce_en_casos_excluidos(self):
        self.assertIsNone(self.read(self.imagen("peque.png", 800, 600)))
        self.assertIsNone(self.read(self.imagen("plano.png", 2400, 1600, carpeta="diseno")))
        self.assertIsNone(self.read(self.imagen("logo-hires.png", 2400, 1600)))
        grande = self.imagen("otra.png", 2400, 1600)
        self.assertIsNone(self.read(grande, {"TOKENS_JUSTOS_HIRES": "1"}))
        self.assertIsNone(self.read(grande, {"CLAUDE_PLUGIN_OPTION_REDUCIR_IMAGENES": "false"}))

    def test_no_imagen_inexistente_o_roto(self):
        self.assertIsNone(self.read(os.path.join(self.tmp, "codigo.py")))
        self.assertIsNone(self.read(os.path.join(self.tmp, "no-existe.png")))
        falsa = os.path.join(self.tmp, "falsa.png")
        with open(falsa, "w") as fh:
            fh.write("no es una imagen")
        self.assertIsNone(self.read(falsa))            # PIL falla: pasa el original
        self.assertIsNone(lanzar(["sh", PUERTA, "lectura"], "basura", self.env))


class TestFiltrarSalida(Base):
    def salida_larga(self):
        lineas = ["paso %d de 5000: compilando módulo" % i for i in range(5000)]
        lineas[2500] = "ERROR: falta la dependencia libfoo"
        lineas.insert(100, "descargando 10%\r descargando 50%\r descargando 100%")
        return "\n".join(lineas)

    def bash(self, stdout, comando="make all", env=None, stderr="", extra=None):
        resp = dict({"stdout": stdout, "stderr": stderr, "interrupted": False, "isImage": False,
                     "returnCodeInterpretation": "ok"}, **(extra or {}))
        entrada = {"hook_event_name": "PostToolUse", "session_id": "s1", "tool_name": "Bash",
                   "tool_use_id": "toolu_1", "tool_input": {"command": comando},
                   "tool_response": resp, "scratchpad_dir": self.tmp}
        return lanzar(["sh", PUERTA, "bash"], entrada, dict(self.env, **(env or {})))

    def test_desactivado_por_defecto(self):
        self.assertIsNone(self.bash(self.salida_larga()))

    def test_recorta_conserva_errores_y_guarda_completa(self):
        original = self.salida_larga()
        out = self.bash(original, env={"TOKENS_JUSTOS_FILTRO_BASH": "1"})
        nueva = out["hookSpecificOutput"]["updatedToolOutput"]
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertLess(len(nueva["stdout"]), len(original) // 5)
        self.assertIn("ERROR: falta la dependencia libfoo", nueva["stdout"])
        self.assertIn("paso 4999", nueva["stdout"])
        self.assertEqual(nueva["returnCodeInterpretation"], "ok")      # forma intacta
        self.assertFalse(nueva["interrupted"])
        ruta = nueva["stdout"].rsplit("salida completa en ", 1)[1].rstrip("]")
        self.assertTrue(os.path.isfile(ruta))
        self.assertEqual(stat.S_IMODE(os.stat(ruta).st_mode), 0o600)
        with open(ruta, encoding="utf-8", newline="") as fh:
            self.assertTrue(original in fh.read(), "la salida guardada debe ser la original completa")

    def test_opcion_del_plugin_activa(self):
        out = self.bash(self.salida_larga(), env={"CLAUDE_PLUGIN_OPTION_FILTRO_BASH": "true"})
        self.assertIn("updatedToolOutput", out["hookSpecificOutput"])

    def test_lectura_deliberada_no_se_recorta(self):
        texto = "\n".join("línea distinta %d" % i for i in range(3000))
        self.assertIsNone(self.bash(texto, comando="cat registro.log", env={"TOKENS_JUSTOS_FILTRO_BASH": "1"}))

    def test_lectura_deliberada_solo_limpia_repeticiones(self):
        texto = "\n".join(["misma línea"] * 3000 + ["fin"])
        out = self.bash(texto, comando="cat registro.log", env={"TOKENS_JUSTOS_FILTRO_BASH": "1"})
        nueva = out["hookSpecificOutput"]["updatedToolOutput"]["stdout"]
        self.assertIn("misma línea  [x3000]", nueva)
        self.assertIn("solo limpieza", nueva)

    def test_salida_corta_imagen_o_entrada_rota(self):
        env = {"TOKENS_JUSTOS_FILTRO_BASH": "1"}
        self.assertIsNone(self.bash("ok\n", env=env))
        self.assertIsNone(self.bash(self.salida_larga(), env=env, extra={"isImage": True}))
        self.assertIsNone(lanzar(["sh", PUERTA, "bash"], "basura", dict(self.env, **env)))


class TestPuerta(unittest.TestCase):
    def test_modo_desconocido_sale_limpio(self):
        self.assertIsNone(lanzar(["sh", PUERTA, "otro"], "{}"))


if __name__ == "__main__":
    unittest.main()
