"""Pruebas de seguridad de los hooks: entradas maliciosas, fallo en abierto, rutas y temporales.

Ejecutar: python3 -I -m unittest discover -s tests -v
"""
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

RAIZ_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(RAIZ_REPO, "scripts")
PUERTA = os.path.join(SCRIPTS, "puerta.sh")

try:
    from PIL import Image
except Exception:          # pragma: no cover
    Image = None


def env_limpio(extra=None):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("CLAUDE_PLUGIN_OPTION_", "TOKENS_JUSTOS_", "CLAUDE_PLUGIN_DATA", "CLAUDE_PROJECT_DIR"))}
    env.update(extra or {})
    return env


def correr(cmd, entrada, env=None, timeout=60):
    datos = entrada if isinstance(entrada, (str, bytes)) else json.dumps(entrada)
    if isinstance(datos, str):
        datos = datos.encode("utf-8", "surrogatepass")
    r = subprocess.run(cmd, input=datos, capture_output=True, env=env_limpio(env), timeout=timeout)
    out = r.stdout.decode("utf-8", "replace").strip()
    return r.returncode, out


def hooks_json_cmds(raiz):
    """Comandos reales de hooks/hooks.json con ${CLAUDE_PLUGIN_ROOT} sustituido."""
    with open(os.path.join(RAIZ_REPO, "hooks", "hooks.json"), encoding="utf-8") as fh:
        d = json.load(fh)
    for evento, grupos in d["hooks"].items():
        for g in grupos:
            for h in g["hooks"]:
                yield evento, [h["command"]] + [a.replace("${CLAUDE_PLUGIN_ROOT}", raiz) for a in h["args"]]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tj-seg-")
        self.proyecto = os.path.join(self.tmp, "proyecto")
        self.scratch = os.path.join(self.tmp, "scratch")
        self.home = os.path.join(self.tmp, "home")
        for d in (self.proyecto, self.scratch, self.home):
            os.makedirs(d)
        self.env = {"TOKENS_JUSTOS_STATE": os.path.join(self.tmp, "estado"), "HOME": self.home}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def imagen(self, ruta, w=2400, h=1600):
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        Image.new("RGB", (w, h), (30, 120, 200)).save(ruta)
        return ruta

    def read(self, ruta, sesion="s1", env=None):
        entrada = {"hook_event_name": "PreToolUse", "session_id": sesion, "tool_name": "Read",
                   "tool_input": {"file_path": ruta}, "cwd": self.proyecto, "scratchpad_dir": self.scratch}
        rc, out = correr(["sh", PUERTA, "lectura"], entrada, dict(self.env, **(env or {})))
        self.assertEqual(rc, 0)
        self.assertNotIn("permissionDecision", out)
        return json.loads(out) if out else None


class TestFallaEnAbierto(Base):
    def test_hooks_json_sale_0_aunque_falte_el_plugin(self):
        """python3/sh con un script inexistente salen con 2 (= bloqueo en Claude Code); el envoltorio no."""
        for evento, cmd in hooks_json_cmds(os.path.join(self.tmp, "plugin-movido")):
            rc, out = correr(cmd, {"hook_event_name": evento})
            self.assertEqual((evento, rc, out), (evento, 0, ""))

    def test_hooks_json_con_la_ruta_real_y_basura(self):
        for evento, cmd in hooks_json_cmds(RAIZ_REPO):
            for entrada in ("", "basura", "[]", "null", "{", '"x.png"', "{\"a\": 1}", b"\xff\xfe\x00.png\""):
                rc, out = correr(cmd, entrada, self.env)
                self.assertEqual((evento, rc, out), (evento, 0, ""))

    def test_sin_python3_en_el_path(self):
        bin_ = os.path.join(self.tmp, "bin")
        os.makedirs(bin_)
        for prog in ("sh", "cat", "dirname"):
            os.symlink(shutil.which(prog), os.path.join(bin_, prog))
        img = self.imagen(os.path.join(self.proyecto, "a.png"))
        for modo, entrada in (("aviso", {"hook_event_name": "UserPromptSubmit"}),
                              ("lectura", {"tool_name": "Read", "tool_input": {"file_path": img}}),
                              ("bash", {"tool_name": "Bash"})):
            env = dict(self.env, PATH=bin_, TOKENS_JUSTOS_FILTRO_BASH="1")
            r = subprocess.run([os.path.join(bin_, "sh"), "-c", 'sh "$1" %s; exit 0' % modo, "tj", PUERTA],
                               input=json.dumps(entrada).encode(), capture_output=True, env=env, timeout=30)
            self.assertEqual((modo, r.returncode, r.stdout), (modo, 0, b""))

    def test_transcript_raro(self):
        for t in (self.tmp, "/etc/shadow", "/dev/null", "/no/existe", "x" * 5000, 123, ["a"]):
            rc, out = correr(["sh", PUERTA, "aviso"],
                             {"hook_event_name": "UserPromptSubmit", "transcript_path": t, "session_id": "s"},
                             self.env)
            self.assertEqual((rc, out), (0, ""))

    def test_directorio_de_estado_enlazado_o_compartido_no_se_usa(self):
        real = os.path.join(self.tmp, "otro")
        os.makedirs(real)
        enlace = os.path.join(self.tmp, "enlace")
        os.symlink(real, enlace)
        compartido = os.path.join(self.tmp, "compartido")
        os.makedirs(compartido)
        os.chmod(compartido, 0o777)
        entrada = {"hook_event_name": "SessionStart", "session_id": "s", "prompt_cache_likely_expired": True,
                   "context_tokens": 300000, "seconds_since_last_response": 7200}
        for d in (enlace, compartido):
            rc, out = correr(["sh", PUERTA, "aviso"], entrada, dict(self.env, TOKENS_JUSTOS_STATE=d))
            self.assertEqual((rc, out), (0, ""))
            self.assertEqual(os.listdir(d), [])


@unittest.skipIf(Image is None, "sin PIL")
class TestReducirLecturaSeguridad(Base):
    def test_solo_cambia_file_path_y_apunta_a_una_copia_propia(self):
        img = self.imagen(os.path.join(self.proyecto, "mi captura $(touch PWN) ;`id`.png"))
        out = self.read(img)
        nueva = out["hookSpecificOutput"]["updatedInput"]
        self.assertEqual(set(nueva), {"file_path"})
        destino = nueva["file_path"]
        self.assertEqual(os.path.dirname(destino), os.path.join(self.scratch, "tokens-justos", "imagenes"))
        self.assertTrue(os.path.isfile(destino) and not os.path.islink(destino))
        self.assertEqual(os.stat(os.path.dirname(destino)).st_mode & 0o077, 0)
        self.assertFalse(glob.glob(os.path.join(self.tmp, "**", "PWN"), recursive=True))
        self.assertFalse(os.path.exists("PWN"))
        self.assertEqual(glob.glob(os.path.join(os.path.dirname(destino), "*.tmp")), [])

    def test_fuera_del_proyecto_o_symlink_hacia_fuera_no_se_reduce(self):
        fuera = self.imagen(os.path.join(self.tmp, "fuera", "secreto.png"))
        self.assertIsNone(self.read(fuera))
        enlace = os.path.join(self.proyecto, "enlace.png")
        os.symlink(fuera, enlace)
        self.assertIsNone(self.read(enlace))
        traversal = os.path.join(self.proyecto, "..", "fuera", "secreto.png")
        self.assertIsNone(self.read(traversal))

    def test_reglas_deny_o_ask_de_read_desactivan_la_reduccion(self):
        img = self.imagen(os.path.join(self.proyecto, "secretos", "a.png"))
        cfg = os.path.join(self.proyecto, ".claude")
        os.makedirs(cfg)
        with open(os.path.join(cfg, "settings.json"), "w") as fh:
            json.dump({"permissions": {"deny": ["Read(./secretos/**)"]}}, fh)
        self.assertIsNone(self.read(img))
        with open(os.path.join(cfg, "settings.json"), "w") as fh:
            fh.write("{ roto")
        self.assertIsNone(self.read(img))                      # configuración ilegible: no tocar
        os.remove(os.path.join(cfg, "settings.json"))
        os.makedirs(os.path.join(self.home, ".claude"))
        with open(os.path.join(self.home, ".claude", "settings.json"), "w") as fh:
            json.dump({"permissions": {"ask": ["Read"]}}, fh)
        self.assertIsNone(self.read(img))

    def test_copia_preparada_como_symlink_no_redirige(self):
        img = self.imagen(os.path.join(self.proyecto, "b.png"))
        d = os.path.join(self.scratch, "tokens-justos", "imagenes")
        os.makedirs(d, mode=0o700)
        st = os.stat(img)
        h = hashlib.sha1(("%s|%d|%d|%d" % (os.path.realpath(img), st.st_mtime_ns, st.st_size, 1280))
                         .encode()).hexdigest()[:10]
        os.symlink("/etc/passwd", os.path.join(d, "b-%s-1280.png" % h))
        self.assertIsNone(self.read(img))

    def test_eps_disfrazado_de_png_no_se_abre(self):
        falso = os.path.join(self.proyecto, "falso.png")
        with open(falso, "w") as fh:
            fh.write("%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 4000 3000\nshowpage\n")
        self.assertIsNone(self.read(falso))
        with open(os.path.join(SCRIPTS, "reducir_lectura.py"), encoding="utf-8") as fh_:
            src = fh_.read()
        self.assertIn("Image.open(real, formats=FORMATOS)", src)

    def test_lecturas_paralelas_sin_carreras(self):
        img = self.imagen(os.path.join(self.proyecto, "c.png"))
        res = []
        hilos = [threading.Thread(target=lambda i=i: res.append(self.read(img, sesion="s%d" % i)))
                 for i in range(8)]
        for t in hilos:
            t.start()
        for t in hilos:
            t.join()
        for out in res:
            if out:
                with Image.open(out["hookSpecificOutput"]["updatedInput"]["file_path"]) as im:
                    im.load()
        d = os.path.join(self.scratch, "tokens-justos", "imagenes")
        self.assertEqual(glob.glob(os.path.join(d, ".tj-*")), [])


class TestFiltroBashSeguridad(Base):
    def test_secuencias_osc_sin_cerrar_no_disparan_tiempo_cuadratico(self):
        entrada = {"tool_name": "Bash", "tool_input": {"command": "make"}, "scratchpad_dir": self.scratch,
                   "tool_response": {"stdout": "\x1b]" * 50000, "stderr": ""}}
        t = time.time()
        rc, _ = correr(["sh", PUERTA, "bash"], entrada, dict(self.env, TOKENS_JUSTOS_FILTRO_BASH="1"))
        self.assertEqual(rc, 0)
        self.assertLess(time.time() - t, 5)

    def test_comando_con_metacaracteres_no_se_ejecuta(self):
        cmd = "make; touch %s/PWN $(touch %s/PWN2) `touch %s/PWN3`" % ((self.tmp,) * 3)
        lineas = "\n".join("linea %d" % i for i in range(3000))
        entrada = {"tool_name": "Bash", "tool_input": {"command": cmd}, "scratchpad_dir": self.scratch,
                   "tool_use_id": "../../x", "tool_response": {"stdout": lineas, "stderr": ""}}
        rc, out = correr(["sh", PUERTA, "bash"], entrada, dict(self.env, TOKENS_JUSTOS_FILTRO_BASH="1"))
        self.assertEqual(rc, 0)
        self.assertFalse(glob.glob(os.path.join(self.tmp, "PWN*")))
        ruta = re.search(r"salida completa en (\S+)\]", out).group(1)
        self.assertEqual(os.path.dirname(ruta), os.path.join(self.scratch, "tokens-justos", "bash"))
        self.assertEqual(os.stat(ruta).st_mode & 0o777, 0o600)


class TestSinRedNiCopias(unittest.TestCase):
    def test_sin_red_subprocesos_ni_dependencias(self):
        prohibido = re.compile(r"^\s*(import|from)\s+(socket|urllib|http|requests|subprocess|ftplib|smtplib|"
                               r"ssl|asyncio|multiprocessing|ctypes|pickle)\b", re.M)
        for f in glob.glob(os.path.join(SCRIPTS, "*.py")):
            with open(f, encoding="utf-8") as fh_:
                src = fh_.read()
            self.assertIsNone(prohibido.search(src), f)
            self.assertNotRegex(src, r"\b(os\.system|os\.popen|exec\(|eval\(|permissionDecision\")", f)
        with open(os.path.join(RAIZ_REPO, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["network"]["hosts"], [])

    def test_consumo_no_copia_contenido_de_las_conversaciones(self):
        tmp = tempfile.mkdtemp(prefix="tj-seg-consumo-")
        try:
            raiz = os.path.join(tmp, "proyectos")
            shutil.copytree(os.path.join(RAIZ_REPO, "tests", "fixtures", "proyectos"), raiz)
            marca = "MARCA-SECRETA-7f3a"
            for f in glob.glob(os.path.join(raiz, "**", "*.jsonl"), recursive=True):
                with open(f, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"type": "user", "timestamp": "2026-11-20T10:00:00Z",
                                         "message": {"content": "clave " + marca}}) + "\n")
                    fh.write(json.dumps({"type": "assistant", "timestamp": "2026-11-20T10:00:01Z",
                                         "message": {"id": "mx", "model": "m-" + "x", "usage": {"input_tokens": 1},
                                                     "content": [{"type": "text", "text": marca},
                                                                 {"type": "tool_use", "id": "t", "name": "Bash",
                                                                  "input": {"command": "echo " + marca}}]}}) + "\n")
            antes = sorted(glob.glob(os.path.join(tmp, "**"), recursive=True))
            for extra in ([], ["--json"], ["--agentes", "--herramientas", "--roturas"]):
                r = subprocess.run(["python3", "-I", os.path.join(SCRIPTS, "consumo_tokens.py"), raiz] + extra,
                                   capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertNotIn(marca, r.stdout + r.stderr)
            self.assertEqual(antes, sorted(glob.glob(os.path.join(tmp, "**"), recursive=True)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
