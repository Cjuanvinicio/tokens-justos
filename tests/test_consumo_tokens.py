"""Tests de scripts/consumo_tokens.py sobre un JSONL sintético (tests/fixtures/proyectos).

Ejecutar: python3 -I -m unittest discover -s tests -v
"""
import importlib.util
import json
import os
import subprocess
import sys
import unittest

RAIZ_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(RAIZ_REPO, "scripts", "consumo_tokens.py")
FIXTURES = os.path.join(RAIZ_REPO, "tests", "fixtures", "proyectos")
PRECIOS = os.path.join(RAIZ_REPO, "scripts", "precios-referencia.json")

spec = importlib.util.spec_from_file_location("consumo_tokens", SCRIPT)
ct = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ct)


def ejecutar(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, FIXTURES, *args], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return r.stdout


class TestConsumo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(PRECIOS, encoding="utf-8") as fh:
            precios = json.load(fh)
        cls.res = ct.analizar(FIXTURES, desde="2026-11-01", precios=precios)

    def test_dedup_y_totales_principal(self):
        p = self.res["principal"]
        # msg_1 aparece dos veces: cuenta una, con el último usage (output 150)
        self.assertEqual(p["turnos"], 3)
        self.assertEqual(p["input"], 6)
        self.assertEqual(p["cache_write"], 91000)
        self.assertEqual(p["cache_read"], 40000)
        self.assertEqual(p["output"], 650)
        self.assertEqual(p["contexto_max"], 70003)

    def test_sintetico_y_lineas_rotas_se_ignoran(self):
        self.assertNotIn("<synthetic>", self.res["modelos"])

    def test_filtro_de_fechas(self):
        sin_filtro = ct.analizar(FIXTURES)
        self.assertEqual(sin_filtro["principal"]["turnos"], 4)
        hasta = ct.analizar(FIXTURES, hasta="2026-10-31")
        self.assertEqual(hasta["principal"]["turnos"], 1)

    def test_subagentes_y_cache_5m(self):
        s = self.res["subagentes_total"]
        self.assertEqual(s["turnos"], 2)
        self.assertEqual(s["cache_write_5m"], 58000)
        self.assertEqual(s["cache_write_1h"], 0)
        ag = self.res["agentes"]["equipo-implementador"]
        self.assertEqual(ag["ejecuciones"], 1)
        sesion = next(iter(self.res["sesiones"].values()))
        self.assertEqual(sesion["n_subagentes"], 1)

    def test_roturas(self):
        r = self.res["roturas"]
        self.assertEqual(r["n"], 1)
        self.assertEqual(r["tokens"], 60000)
        self.assertEqual(r["tras_pausa_60"], 60000)
        sesion = next(iter(self.res["sesiones"].values()))
        self.assertEqual(sesion["roturas"][0]["pausa_min"], 89)
        self.assertEqual(r["subagentes"]["n"], 1)
        self.assertEqual(r["subagentes"]["tras_pausa_5"], 50000)

    def test_compactaciones_y_prompts(self):
        sesion = next(iter(self.res["sesiones"].values()))
        self.assertEqual(sesion["compactaciones"], [{"trigger": "auto", "preTokens": 31000}])
        self.assertEqual(self.res["indicadores"]["prompts_humanos"], 2)   # el isMeta no cuenta

    def test_herramientas(self):
        h = self.res["herramientas"]
        self.assertEqual(h["Read"]["llamadas"], 2)
        self.assertEqual(h["Read(imagen)"]["llamadas"], 1)
        self.assertEqual(h["Bash"]["chars"], 502)
        self.assertEqual(self.res["indicadores"]["lecturas_con_rango"], "1/2")

    def test_costes(self):
        c = self.res["coste_usd"]["por_modelo"]
        # opus: 6*4 + 650*20 + 91000*8 + 40000*0.2 = 749024 -> 0.749 USD
        self.assertAlmostEqual(c["claude-opus-5-5"], 0.749024, places=3)
        # sonnet: 5*2 + 120*10 + 58000*2.5 (5 min) + 1000*0.1 = 146310 -> 0.146 USD
        self.assertAlmostEqual(c["claude-sonnet-5-5"], 0.14631, places=3)
        self.assertAlmostEqual(self.res["coste_usd"]["por_ejecucion_agente"]["equipo-implementador"], 0.146, places=3)

    def test_precio_por_prefijo_y_comodin(self):
        precios = {"claude-opus-5": {"in": 1}, "*": {"in": 9}, "_nota": "x"}
        self.assertEqual(ct.precio_de(precios, "claude-opus-5-5")["in"], 1)
        self.assertEqual(ct.precio_de(precios, "otro-modelo")["in"], 9)

    def test_cli_tabla_y_json(self):
        tabla = ejecutar("--desde", "2026-11-01", "--agentes", "--roturas", "--herramientas")
        self.assertIn("Roturas de caché", tabla)
        self.assertIn("equipo-implementador", tabla)
        self.assertIn("Indicadores", tabla)
        d = json.loads(ejecutar("--desde", "2026-11-01", "--json"))
        self.assertEqual(d["principal"]["turnos"], 3)
        self.assertIn("indicadores", d)

    def test_raiz_inexistente(self):
        d = ct.analizar(os.path.join(FIXTURES, "no-existe"))
        self.assertEqual(d["principal"]["turnos"], 0)
        self.assertIsNone(d["indicadores"]["reescritura_tras_pausa_60_por_100_prompts"])


if __name__ == "__main__":
    unittest.main()
