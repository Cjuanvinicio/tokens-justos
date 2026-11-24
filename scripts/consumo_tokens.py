#!/usr/bin/env python3
"""consumo-tokens: suma el consumo de tokens de Claude Code a partir de los JSONL locales.

Solo lectura, solo biblioteca estándar, sin red.

Uso:
  consumo_tokens.py [RAIZ] [--desde AAAA-MM-DD] [--hasta AAAA-MM-DD] [--dias N]
                    [--proyecto SUBCADENA] [--sesion ID] [--agentes] [--herramientas]
                    [--roturas] [--umbral-rotura N] [--precios precios.json] [--json]

RAIZ por defecto: ~/.claude/projects

Reglas de cálculo:
- Una respuesta del modelo puede ocupar varias líneas (un bloque por línea): se deduplica por
  message.id (o requestId) y se queda el último registro de usage de ese id.
- Todo JSONL bajo <proyecto>/<sesion>/ (subagents/agent-*.jsonl) es un subagente y se atribuye
  a su sesión padre; su tipo sale de agent-*.meta.json (agentType).
- contexto de un turno = input + cache_creation + cache_read.
- Rotura de caché = turno que reescribe más de --umbral-rotura tokens (40k) y más de lo que lee.
- Escrituras de caché separadas en 1 h y 5 min con usage.cache_creation.ephemeral_*.
- Coste estimado solo con --precios archivo.json:
  {"modelo-o-prefijo": {"in": 4, "out": 20, "cw": 8, "cw5": 5, "cr": 0.2}} en USD por millón.
  "cw" es la escritura a 1 h y "cw5" la de 5 min (si falta, 1,25 x "in"). La clave "*" vale
  para cualquier modelo sin precio propio.
- Indicadores normalizados por 100 prompts humanos del hilo principal (método antes/después).
"""
import argparse
import collections
import datetime as dt
import json
import os
import sys

VERSION = 1
CAMPOS = ("turnos", "input", "cache_write", "cache_write_1h", "cache_write_5m", "cache_read", "output")


def num(d, k):
    v = (d or {}).get(k) or 0
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def vacio():
    d = {k: 0 for k in CAMPOS}
    d["contexto_max"] = 0
    d["contexto_suma"] = 0
    return d


def total(x):
    return x["input"] + x["cache_write"] + x["cache_read"] + x["output"]


def fecha_iso(ts):
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None


def clase_herramienta(nombre, entrada):
    """Nombre legible de la herramienta; Read se separa en texto, imagen y PDF."""
    nombre = nombre or "?"
    if nombre.startswith("mcp__"):
        partes = nombre.split("__")
        return "mcp:" + (partes[1][:12] if len(partes) > 1 else "?") + "/" + partes[-1]
    if nombre == "Read":
        ruta = str((entrada or {}).get("file_path") or "").lower()
        if ruta.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
            return "Read(imagen)"
        if ruta.endswith(".pdf"):
            return "Read(pdf)"
    return nombre


def es_prompt_humano(d):
    """Mensaje escrito por la persona (no resultado de herramienta ni meta)."""
    if d.get("isMeta") or d.get("isSidechain"):
        return False
    origen = d.get("origin") or {}
    if isinstance(origen, dict) and origen.get("kind"):
        return origen.get("kind") == "human"
    if d.get("turnOrigin"):
        return d.get("turnOrigin") == "human"
    c = (d.get("message") or {}).get("content")
    if isinstance(c, str):
        return True
    if isinstance(c, list):
        return any(isinstance(b, dict) and b.get("type") == "text" for b in c) and not any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in c)
    return False


def leer(path, desde, hasta):
    """Lee un JSONL y devuelve mensajes deduplicados, compactaciones, herramientas y prompts."""
    r = {
        "msgs": {},                       # id -> (modelo, usage, timestamp)
        "compact": [],                    # (trigger, preTokens)
        "herr_chars": collections.Counter(),
        "herr_n": collections.Counter(),
        "read_rango": 0,                  # Read de texto con offset/limit
        "read_texto": 0,
        "prompts": 0,
    }
    tool_uses = {}                        # tool_use_id -> clase
    try:
        fh = open(path, encoding="utf-8", errors="replace")
    except OSError:
        return r
    with fh:
        for line in fh:
            try:
                d = json.loads(line)
            except Exception:
                continue
            if not isinstance(d, dict):
                continue
            ts = str(d.get("timestamp") or "")
            dia = ts[:10]
            if dia and ((desde and dia < desde) or (hasta and dia > hasta)):
                continue
            t = d.get("type")
            if t == "assistant":
                m = d.get("message") or {}
                u = m.get("usage")
                modelo = m.get("model") or "?"
                key = m.get("id") or d.get("requestId") or d.get("uuid")
                if isinstance(u, dict) and key and modelo != "<synthetic>":
                    r["msgs"][key] = (modelo, u, ts)
                for b in m.get("content") or []:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        entrada = b.get("input") if isinstance(b.get("input"), dict) else {}
                        clase = clase_herramienta(b.get("name"), entrada)
                        tool_uses[b.get("id")] = clase
                        if clase == "Read":
                            r["read_texto"] += 1
                            if any(k in entrada for k in ("offset", "limit", "pages")):
                                r["read_rango"] += 1
            elif t == "user":
                c = (d.get("message") or {}).get("content")
                if isinstance(c, list):
                    for b in c:
                        if isinstance(b, dict) and b.get("type") == "tool_result":
                            clase = tool_uses.get(b.get("tool_use_id"), "?")
                            r["herr_chars"][clase] += len(json.dumps(b.get("content"), ensure_ascii=False))
                            r["herr_n"][clase] += 1
                if es_prompt_humano(d):
                    r["prompts"] += 1
            elif t == "system" and d.get("subtype") == "compact_boundary":
                cm = d.get("compactMetadata") or {}
                r["compact"].append((cm.get("trigger"), cm.get("preTokens")))
    return r


def roturas(msgs, umbral):
    """Turnos que reescriben en caché más de `umbral` tokens y más de lo que leen."""
    out, prev = [], None
    for modelo, u, ts in sorted(msgs.values(), key=lambda x: x[2]):
        cw, cr = num(u, "cache_creation_input_tokens"), num(u, "cache_read_input_tokens")
        t = fecha_iso(ts) if ts else None
        if prev is not None and cw > umbral and cw > cr:
            pausa = round((t - prev).total_seconds() / 60) if t else -1
            out.append({"momento": ts[:16], "modelo": modelo, "reescribe": cw, "pausa_min": pausa})
        prev = t or prev
    return out


def sumar(destinos, msgs):
    for modelo, u, _ts in msgs.values():
        i, cw, cr, o = (num(u, "input_tokens"), num(u, "cache_creation_input_tokens"),
                        num(u, "cache_read_input_tokens"), num(u, "output_tokens"))
        cc = u.get("cache_creation") if isinstance(u.get("cache_creation"), dict) else {}
        w1h, w5m = num(cc, "ephemeral_1h_input_tokens"), num(cc, "ephemeral_5m_input_tokens")
        if w1h + w5m != cw:          # sin desglose o incompleto: lo que falte se asigna a 1 h
            w5m = min(w5m, cw)
            w1h = cw - w5m
        ctx = i + cw + cr
        for a in destinos(modelo):
            a["turnos"] += 1
            a["input"] += i
            a["cache_write"] += cw
            a["cache_write_1h"] += w1h
            a["cache_write_5m"] += w5m
            a["cache_read"] += cr
            a["output"] += o
            a["contexto_suma"] += ctx
            a["contexto_max"] = max(a["contexto_max"], ctx)


def precio_de(precios, modelo):
    if not precios:
        return None
    if modelo in precios:
        return precios[modelo]
    for k in sorted(precios, key=len, reverse=True):
        if k != "*" and not k.startswith("_") and modelo.startswith(k):
            return precios[k]
    return precios.get("*")


def coste(x, pr):
    if not pr:
        return None
    cw5 = pr.get("cw5", 1.25 * pr.get("in", 0))
    return round((x["input"] * pr.get("in", 0) + x["output"] * pr.get("out", 0)
                  + x["cache_write_1h"] * pr.get("cw", 0) + x["cache_write_5m"] * cw5
                  + x["cache_read"] * pr.get("cr", 0)) / 1e6, 4)


def tipo_agente(jsonl):
    meta = jsonl[:-len(".jsonl")] + ".meta.json"
    try:
        with open(meta, encoding="utf-8") as fh:
            return json.load(fh).get("agentType") or "?"
    except Exception:
        return "?"


def recorrer(raiz):
    """Devuelve (ruta, proyecto, sesion, es_subagente) de cada JSONL."""
    if not os.path.isdir(raiz):
        return
    for proyecto in sorted(os.listdir(raiz)):
        pdir = os.path.join(raiz, proyecto)
        if not os.path.isdir(pdir):
            continue
        for nombre in sorted(os.listdir(pdir)):
            ruta = os.path.join(pdir, nombre)
            if nombre.endswith(".jsonl") and os.path.isfile(ruta):
                yield ruta, proyecto, nombre[:-6], False
            elif os.path.isdir(ruta):
                for base, _dirs, files in os.walk(ruta):
                    for f in sorted(files):
                        if f.endswith(".jsonl"):
                            yield os.path.join(base, f), proyecto, nombre, True


def analizar(raiz, desde=None, hasta=None, proyecto=None, sesion=None, umbral=40000, precios=None):
    sesiones = collections.OrderedDict()
    modelos = collections.defaultdict(vacio)
    agentes = collections.defaultdict(lambda: dict(vacio(), ejecuciones=0))
    agentes_mod = collections.defaultdict(vacio)        # (tipo, modelo) -> acumulado, para el coste
    principal, subag = vacio(), vacio()
    herr_chars, herr_n = collections.Counter(), collections.Counter()
    read_rango = read_texto = prompts = 0
    sub_rot = {"n": 0, "tokens": 0, "tras_pausa_5": 0}

    for ruta, proy, sid, es_sub in recorrer(raiz):
        if proyecto and proyecto not in proy:
            continue
        if sesion and not sid.startswith(sesion):
            continue
        r = leer(ruta, desde, hasta)
        if not r["msgs"]:
            continue
        herr_chars.update(r["herr_chars"])
        herr_n.update(r["herr_n"])
        read_rango += r["read_rango"]
        read_texto += r["read_texto"]
        s = sesiones.setdefault(sid, {"proyecto": proy, "principal": vacio(), "subagentes": vacio(),
                                      "n_subagentes": 0, "prompts": 0, "compactaciones": [], "roturas": []})
        if es_sub:
            tipo = tipo_agente(ruta)
            ag = agentes[tipo]
            ag["ejecuciones"] += 1
            sumar(lambda m: (s["subagentes"], subag, modelos[m], ag, agentes_mod[(tipo, m)]), r["msgs"])
            s["n_subagentes"] += 1
            for x in roturas(r["msgs"], umbral):
                sub_rot["n"] += 1
                sub_rot["tokens"] += x["reescribe"]
                if x["pausa_min"] >= 5:
                    sub_rot["tras_pausa_5"] += x["reescribe"]
        else:
            sumar(lambda m: (s["principal"], principal, modelos[m]), r["msgs"])
            s["prompts"] += r["prompts"]
            prompts += r["prompts"]
            s["compactaciones"] += [{"trigger": a, "preTokens": b} for a, b in r["compact"]]
            s["roturas"] += roturas(r["msgs"], umbral)

    todas = [x for s in sesiones.values() for x in s["roturas"]]
    rot = {
        "n": len(todas),
        "tokens": sum(x["reescribe"] for x in todas),
        "tras_pausa_60": sum(x["reescribe"] for x in todas if x["pausa_min"] >= 60),
        "subagentes": sub_rot,
    }
    herramientas = {k: {"llamadas": herr_n[k], "chars": herr_chars[k],
                        "media_chars": herr_chars[k] // max(1, herr_n[k])}
                    for k, _ in herr_chars.most_common()}

    por100 = lambda v: round(100 * v / prompts, 1) if prompts else None
    ind = {
        "prompts_humanos": prompts,
        "turnos_principal": principal["turnos"],
        "contexto_medio_principal": principal["contexto_suma"] // max(1, principal["turnos"]),
        "contexto_medio_subagentes": subag["contexto_suma"] // max(1, subag["turnos"]),
        "cache_read_por_turno_principal": principal["cache_read"] // max(1, principal["turnos"]),
        "salida_por_turno": (principal["output"] + subag["output"]) // max(1, principal["turnos"] + subag["turnos"]),
        "reescritura_tras_pausa_60_por_100_prompts": por100(rot["tras_pausa_60"]),
        "cache_write_por_100_prompts": por100(principal["cache_write"] + subag["cache_write"]),
        "tokens_totales_por_100_prompts": por100(total(principal) + total(subag)),
        "chars_medios_read_texto": herramientas.get("Read", {}).get("media_chars"),
        "chars_medios_bash": herramientas.get("Bash", {}).get("media_chars"),
        "lecturas_con_rango": f"{read_rango}/{read_texto}",
        "proporcion_lecturas_con_rango": round(read_rango / read_texto, 3) if read_texto else None,
        "subagentes_ejecuciones": sum(a["ejecuciones"] for a in agentes.values()),
    }

    res = {
        "version": VERSION,
        "generado": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "filtros": {"desde": desde, "hasta": hasta, "proyecto": proyecto, "sesion": sesion,
                    "umbral_rotura": umbral},
        "principal": principal, "subagentes_total": subag,
        "modelos": dict(modelos), "agentes": dict(agentes),
        "sesiones": sesiones, "herramientas": herramientas, "roturas": rot, "indicadores": ind,
    }
    if precios:
        cm = {m: coste(x, precio_de(precios, m)) for m, x in modelos.items()}
        res["coste_usd"] = {
            "nota": "estimación con los precios de --precios; no es facturación",
            "por_modelo": cm,
            "total": round(sum(v for v in cm.values() if v), 2),
        }
        por_agente = collections.Counter()
        for (t, m), x in agentes_mod.items():
            por_agente[t] += coste(x, precio_de(precios, m)) or 0
        res["coste_usd"]["por_ejecucion_agente"] = {
            t: round(por_agente[t] / max(1, a["ejecuciones"]), 3) for t, a in agentes.items()}
    return res


def imprimir(res, a):
    M = lambda n: f"{n / 1e6:8.2f}M"
    print(f"{'sesion':10} {'proyecto':20} {'turnos':>6} {'input':>9} {'c.write':>9} {'c.read':>9} "
          f"{'output':>9} {'ctx.max':>8} {'%sub':>5} {'nsub':>4} {'comp':>4} {'prompts':>7}")
    for sid, s in res["sesiones"].items():
        p, q = s["principal"], s["subagentes"]
        pct = 100 * total(q) / max(1, total(p) + total(q))
        print(f"{sid[:8]:10} {s['proyecto'][-20:]:20} {p['turnos'] + q['turnos']:6} "
              f"{M(p['input'] + q['input'])} {M(p['cache_write'] + q['cache_write'])} "
              f"{M(p['cache_read'] + q['cache_read'])} {M(p['output'] + q['output'])} "
              f"{p['contexto_max'] / 1e3:7.0f}k {pct:5.0f} {s['n_subagentes']:4} "
              f"{len(s['compactaciones']):4} {s['prompts']:7}")
    P, S = res["principal"], res["subagentes_total"]
    print(f"{'TOTAL':31} {P['turnos'] + S['turnos']:6} {M(P['input'] + S['input'])} "
          f"{M(P['cache_write'] + S['cache_write'])} {M(P['cache_read'] + S['cache_read'])} "
          f"{M(P['output'] + S['output'])}")

    cu = res.get("coste_usd", {}).get("por_modelo", {})
    print("\nPor modelo:")
    for m, x in sorted(res["modelos"].items(), key=lambda kv: -total(kv[1])):
        extra = f"  ~{cu[m]:.2f} USD" if cu.get(m) is not None else ""
        print(f"  {m:24} turnos {x['turnos']:6}  c.write {M(x['cache_write'])}  "
              f"c.read {M(x['cache_read'])}  output {M(x['output'])}{extra}")
    if "coste_usd" in res:
        print(f"  Total estimado: ~{res['coste_usd']['total']:.2f} USD (estimación, no facturación)")

    if a.agentes:
        print("\nPor tipo de subagente:")
        pe = res.get("coste_usd", {}).get("por_ejecucion_agente", {})
        for t, x in sorted(res["agentes"].items(), key=lambda kv: -total(kv[1])):
            n = max(1, x["ejecuciones"])
            extra = f"  ~{pe[t]:.2f} USD/ejec." if t in pe else ""
            print(f"  {t:26} ejec. {x['ejecuciones']:4}  turnos/ejec. {x['turnos'] / n:6.1f}  "
                  f"ctx.medio {x['contexto_suma'] / max(1, x['turnos']) / 1e3:6.0f}k  "
                  f"total {M(total(x))}{extra}")

    if a.roturas:
        print(f"\nRoturas de caché del hilo principal (reescritura > {res['filtros']['umbral_rotura'] // 1000}k):")
        for sid, s in res["sesiones"].items():
            for x in s["roturas"]:
                print(f"  {sid[:8]} {x['momento']} {x['modelo']:20} reescribe {x['reescribe'] / 1e3:7.0f}k"
                      f"  tras pausa de {x['pausa_min']} min")
        r = res["roturas"]
        print(f"  Total: {r['n']} roturas, {r['tokens'] / 1e6:.2f}M reescritos "
              f"({r['tras_pausa_60'] / 1e6:.2f}M tras pausas de 60 min o más)")
        sr = r["subagentes"]
        print(f"  Subagentes: {sr['n']} roturas, {sr['tokens'] / 1e6:.2f}M "
              f"({sr['tras_pausa_5'] / 1e6:.2f}M tras pausas de 5 min o más)")

    if a.herramientas:
        print("\nResultados de herramientas (caracteres que vuelven al contexto; ~4 car/token):")
        for k, v in list(res["herramientas"].items())[:20]:
            print(f"  {k:45} {v['llamadas']:6} llamadas  {v['chars'] / 1e6:7.2f}M car  media {v['media_chars']:7} car")

    print("\nIndicadores (antes/después):")
    for k, v in res["indicadores"].items():
        print(f"  {k:44} {v}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Consumo de tokens de Claude Code a partir de los JSONL locales.")
    ap.add_argument("raiz", nargs="?", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--desde", help="AAAA-MM-DD (incluido)")
    ap.add_argument("--hasta", help="AAAA-MM-DD (incluido)")
    ap.add_argument("--dias", type=int, help="últimos N días (ignora --desde)")
    ap.add_argument("--proyecto", help="subcadena del nombre de la carpeta del proyecto")
    ap.add_argument("--sesion", help="prefijo del id de sesión")
    ap.add_argument("--agentes", action="store_true", help="tabla por tipo de subagente")
    ap.add_argument("--herramientas", action="store_true", help="tamaño de resultados por herramienta")
    ap.add_argument("--roturas", action="store_true", help="reescrituras grandes de caché")
    ap.add_argument("--umbral-rotura", type=int, default=40000)
    ap.add_argument("--precios", help="JSON con precios por modelo en USD/Mtok")
    ap.add_argument("--json", action="store_true", help="salida JSON completa")
    a = ap.parse_args(argv)

    desde = a.desde
    if a.dias:
        desde = (dt.date.today() - dt.timedelta(days=a.dias)).isoformat()
    precios = None
    if a.precios:
        with open(a.precios, encoding="utf-8") as fh:
            precios = json.load(fh)
    res = analizar(a.raiz, desde, a.hasta, a.proyecto, a.sesion, a.umbral_rotura, precios)
    if a.json:
        json.dump(res, sys.stdout, indent=1, ensure_ascii=False)
        print()
    else:
        imprimir(res, a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
