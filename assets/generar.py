#!/usr/bin/env python3
"""Genera todos los SVG de identidad de tokens-justos a partir de una sola paleta.

Uso:  python3 -I assets/generar.py        (desde la raíz del repo)
Escribe: assets/logo.svg, logo-icono.svg, banner-*.svg, skills/*.svg, graficos/*.svg
Valida cada SVG con xml.etree y comprueba el contraste de los pares de texto (WCAG AA).
"""
import math
import os
import sys
import xml.etree.ElementTree as ET

RAIZ = os.path.dirname(os.path.abspath(__file__))
FUENTE = "'Segoe UI','Helvetica Neue',Roboto,'Noto Sans','DejaVu Sans',Arial,sans-serif"

# ---------------------------------------------------------------- paleta ---
# ambar = consumo (lo que se gasta); agua = justo (lo que queda tras ajustar)
OSCURO = dict(
    fondo="#0F191C", superficie="#16252A", filete="#2B4047", texto="#E8F0F1", suave="#9FB5BA",
    ambar="#F2B84B", agua="#58C9B0", apagado="#6C8A92",
)
CLARO = dict(
    fondo="#F5F8F8", superficie="#FFFFFF", filete="#C5D3D6", texto="#11262B", suave="#44606A",
    ambar="#8A5A00", agua="#0B6B5D", apagado="#7B939A",
)
# La placa de los iconos y del logo es siempre oscura: se ve igual en cualquier fondo.
PLACA = dict(fondo="#131F23", filete="#2B4047", ambar="#F2B84B", agua="#58C9B0", apagado="#6C8A92",
             texto="#E8F0F1", suave="#9FB5BA")


def luminancia(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contraste(a, b):
    la, lb = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def escribir(ruta, contenido):
    ruta = os.path.join(RAIZ, ruta)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    ET.fromstring(contenido)  # falla si no es XML válido
    if "<script" in contenido or "href=\"http" in contenido or "url(http" in contenido:
        raise SystemExit("SVG con script o recurso externo: " + ruta)
    with open(ruta, "w", encoding="utf-8") as fh:
        fh.write(contenido)
    kb = len(contenido.encode()) / 1024
    if kb >= 40:
        raise SystemExit(f"{ruta} pesa {kb:.1f} KB (límite 40)")
    return kb


def svg(w, h, cuerpo, titulo, desc, extra=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-labelledby="t d">\n<title id="t">{titulo}</title>\n<desc id="d">{desc}</desc>\n'
            f'{extra}{cuerpo}</svg>\n')


def n(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


# ------------------------------------------------------- hilo que se estrecha ---
def hilo(p, x0, x1, x2, yc, sep, cuantas, grosor, uid, op_min=0.35, ancho_final=None, punto=True):
    """Líneas que entran separadas en x0, convergen en x1 y siguen juntas hasta x2.
    Ámbar (consumo) a agua (justo) con un degradado compartido."""
    ancho_final = ancho_final or grosor * 1.8
    g = (f'<defs><linearGradient id="{uid}" gradientUnits="userSpaceOnUse" x1="{n(x0)}" y1="0" x2="{n(x1 + 20)}" y2="0">'
         f'<stop offset="0" stop-color="{p["ambar"]}" stop-opacity="0"/>'
         f'<stop offset="0.14" stop-color="{p["ambar"]}"/>'
         f'<stop offset="0.72" stop-color="{p["ambar"]}"/>'
         f'<stop offset="1" stop-color="{p["agua"]}"/></linearGradient></defs>')
    mitad = (cuantas - 1) / 2
    paths = []
    k = x1 - x0
    for i in range(cuantas):
        y = yc + (i - mitad) * sep
        d = abs(i - mitad) / mitad if mitad else 0
        op = 1 - (1 - op_min) * d
        paths.append(f'<path d="M{n(x0)} {n(y)}C{n(x0 + k * .46)} {n(y)} {n(x1 - k * .42)} {n(yc)} {n(x1)} {n(yc)}" '
                     f'stroke="url(#{uid})" stroke-width="{n(grosor)}" opacity="{n(op * 100 / 100)}" fill="none" stroke-linecap="round"/>')
    final = (f'<path d="M{n(x1)} {n(yc)}H{n(x2)}" stroke="{p["agua"]}" stroke-width="{n(ancho_final)}" '
             f'stroke-linecap="round" fill="none"/>')
    if punto:
        final += (f'<circle cx="{n(x2)}" cy="{n(yc)}" r="{n(ancho_final * 1.5)}" fill="{p["agua"]}"/>')
    return g + "<g>" + "".join(paths) + "</g>" + final


# ------------------------------------------------------------------- logo ---
def marca(p, x, y, s, uid):
    """Marca cuadrada de 128 unidades escalada a s, esquina (x,y)."""
    k = s / 128
    cuerpo = hilo(p, 20, 74, 104, 64, 13, 5, 4.2, uid, op_min=0.45, ancho_final=6.5)
    return f'<g transform="translate({n(x)} {n(y)}) scale({n(k)})">{cuerpo}</g>'


def logo_icono():
    p = PLACA
    cuerpo = (f'<rect width="128" height="128" rx="28" fill="{p["fondo"]}"/>'
              f'<rect x=".5" y=".5" width="127" height="127" rx="27.5" fill="none" stroke="{p["filete"]}"/>'
              + hilo(p, 20, 74, 104, 64, 13, 5, 4.2, "gl", op_min=0.45, ancho_final=6.5))
    return svg(128, 128, cuerpo, "tokens-justos", "Cinco hilos ámbar que se estrechan hasta una sola línea verde agua.")


def logo():
    p = PLACA
    cuerpo = (f'<rect width="500" height="128" rx="28" fill="{p["fondo"]}"/>'
              f'<rect x=".5" y=".5" width="499" height="127" rx="27.5" fill="none" stroke="{p["filete"]}"/>'
              + marca(p, 14, 0, 128, "gl2") +
              f'<text x="150" y="70" font-family="{FUENTE}" font-size="40" font-weight="700" letter-spacing="-0.8" fill="{p["texto"]}">tokens-justos</text>'
              f'<text x="151" y="98" font-family="{FUENTE}" font-size="18" fill="{p["suave"]}">plugin de Claude Code</text>')
    return svg(500, 128, cuerpo, "tokens-justos, plugin de Claude Code",
               "Marca de hilos ámbar que se estrechan hasta una línea verde agua, con el nombre del proyecto.")


# ----------------------------------------------------------------- banner ---
def banner(p, modo):
    W, H = 1280, 320
    regla = []
    for i in range(0, 143):
        x = 72 + i * 8
        alto = 14 if i % 10 == 0 else (9 if i % 5 == 0 else 5)
        regla.append(f"M{x} 296v-{alto}")
    cuerpo = (f'<rect width="{W}" height="{H}" fill="{p["fondo"]}"/>'
              f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{p["filete"]}"/>'
              f'<path d="{"".join(regla)}" stroke="{p["filete"]}" stroke-width="1.5" fill="none"/>'
              + hilo(p, 720, 1030, 1196, 150, 16, 11, 2.8, "gb" + modo, op_min=0.3, ancho_final=5)
              + f'<text x="72" y="148" font-family="{FUENTE}" font-size="60" font-weight="700" letter-spacing="-1.4" fill="{p["texto"]}">tokens-justos</text>'
              f'<text x="74" y="196" font-family="{FUENTE}" font-size="26" fill="{p["suave"]}">Gasta menos tokens sin perder calidad.</text>'
              f'<text x="74" y="236" font-family="{FUENTE}" font-size="19" fill="{p["suave"]}">Plugin de Claude Code en español, con 7 skills y un medidor.</text>')
    return svg(W, H, cuerpo, "tokens-justos: gasta menos tokens sin perder calidad",
               "Hilos ámbar que se estrechan hasta una línea verde agua sobre una regla de medir.")


# ----------------------------------------------------------------- iconos ---
def trazo(c, w=3, relleno='fill="none"'):
    return f'stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" {relleno}'


def glifo_pausa(p):
    return (f'<circle cx="32" cy="32" r="18" {trazo(p["ambar"])} stroke-dasharray="86 27" transform="rotate(-62 32 32)"/>'
            f'<path d="M26.5 25v14M37.5 25v14" {trazo(p["agua"], 4.5)}/>')


def glifo_contexto(p):
    return (f'<path d="M15 24v-9h9M40 15h9v9M49 40v9h-9M24 49h-9v-9" {trazo(p["ambar"])}/>'
            f'<path d="M22 26h20M22 33h15M22 40h10" {trazo(p["agua"])}/>')


def glifo_lectura(p):
    a = p["apagado"]
    return (f'<path d="M20 15h24M20 22h20M20 49h22M20 42h16" {trazo(a, 2.5)}/>'
            f'<path d="M20 31h24M20 36.5h18" {trazo(p["agua"], 3.5)}/>'
            f'<path d="M13.5 27v14M50.5 27v14" {trazo(p["ambar"])}/>')


def glifo_salida(p):
    return (f'<path d="M14 14h36L37 32v12l-10-5V32Z" {trazo(p["ambar"], 3, 'fill="' + p["ambar"] + '" fill-opacity=".16"')}/>'
            f'<circle cx="32" cy="53" r="3.4" fill="{p["agua"]}"/>')


def glifo_delegacion(p):
    return (f'<circle cx="32" cy="17" r="6.5" fill="{p["ambar"]}"/>'
            f'<path d="M32 23.5V34M15 44v-4a6 6 0 0 1 6-6h22a6 6 0 0 1 6 6v4M32 34v10" {trazo(p["ambar"], 2.5)}/>'
            f'<circle cx="15" cy="49" r="4.3" {trazo(p["agua"], 2.8)}/>'
            f'<circle cx="32" cy="49" r="4.3" {trazo(p["agua"], 2.8)}/>'
            f'<circle cx="49" cy="49" r="4.3" {trazo(p["agua"], 2.8)}/>')


def glifo_respuesta(p):
    return (f'<path d="M20 13h24a6 6 0 0 1 6 6v13a6 6 0 0 1-6 6H28l-9 7v-7h-1a6 6 0 0 1-6-6V19a6 6 0 0 1 6-6Z" '
            f'{trazo(p["ambar"])} transform="translate(0 -1)"/>'
            f'<path d="M22 22h20M22 29h12" {trazo(p["agua"])}/>'
            f'<path d="M12 53h40M12 49.5v7M52 49.5v7" {trazo(p["agua"], 2.5)}/>')


def glifo_auditoria(p):
    cx, cy, r = 32, 42, 21
    marcas = []
    for ang in (180, 135, 90, 45, 0):
        a = math.radians(ang)
        marcas.append(f"M{n(cx + (r - 2) * math.cos(a))} {n(cy - (r - 2) * math.sin(a))}"
                      f"L{n(cx + (r - 8) * math.cos(a))} {n(cy - (r - 8) * math.sin(a))}")
    a = math.radians(52)
    return (f'<path d="M{cx - r} {cy}A{r} {r} 0 0 1 {cx + r} {cy}" {trazo(p["ambar"])}/>'
            f'<path d="{"".join(marcas)}" {trazo(p["ambar"], 2)}/>'
            f'<path d="M{cx} {cy}L{n(cx + 15 * math.cos(a))} {n(cy - 15 * math.sin(a))}" {trazo(p["agua"], 3.5)}/>'
            f'<circle cx="{cx}" cy="{cy}" r="4" fill="{p["agua"]}"/>'
            f'<path d="M14 53h36" {trazo(p["apagado"], 2.5)}/>')


SKILLS = {
    "pausa-sin-coste": (glifo_pausa, "Pausa sin coste", "Anillo con un hueco y dos barras de pausa: dejar la sesión sin reescribir la caché."),
    "contexto-acotado": (glifo_contexto, "Contexto acotado", "Cuatro esquinas que delimitan un área con líneas cada vez más cortas."),
    "lectura-quirurgica": (glifo_lectura, "Lectura quirúrgica", "Un documento con solo dos líneas resaltadas entre corchetes."),
    "salida-filtrada": (glifo_salida, "Salida filtrada", "Un embudo que deja pasar una sola gota verde agua."),
    "delegacion-economica": (glifo_delegacion, "Delegación económica", "Un nodo que reparte el trabajo a tres nodos pequeños."),
    "respuesta-justa": (glifo_respuesta, "Respuesta justa", "Un globo de diálogo con dos líneas y una cota que marca su medida justa."),
    "auditoria-consumo": (glifo_auditoria, "Auditoría de consumo", "Un indicador de aguja con escala: medir antes de recortar."),
}


def icono_cuerpo(clave):
    p = PLACA
    return (f'<rect width="64" height="64" rx="14" fill="{p["fondo"]}"/>'
            f'<rect x=".5" y=".5" width="63" height="63" rx="13.5" fill="none" stroke="{p["filete"]}"/>'
            + SKILLS[clave][0](p))


def icono(clave):
    _, nombre, desc = SKILLS[clave]
    return svg(64, 64, icono_cuerpo(clave), nombre, desc)


# ---------------------------------------------------------------- gráficos ---
def texto(x, y, s, tam, color, peso=400, anchor="start", extra=""):
    return (f'<text x="{n(x)}" y="{n(y)}" font-family="{FUENTE}" font-size="{tam}" font-weight="{peso}" '
            f'fill="{color}" text-anchor="{anchor}" {extra}>{s}</text>')


FOCOS = [
    ("Subagentes largos", "Implementador y general-purpose heredando Opus", 40, (37, 43), False),
    ("Caché fría al reanudar", "Pausas de más de 1 h en el hilo principal", 24, None, False),
    ("Contexto principal gigante", "296k tokens de media, releídos en cada turno", 23, None, False),
    ("Salida y razonamiento", "Lo que escribe el modelo, incluido Write", 17, None, False),
    ("Lecturas y salidas sin filtrar", "Indirecto y estimado: se quedan en el contexto", 12.5, (10, 15), True),
]
ETIQ = ["≈40 %", "≈24 %", "≈23 %", "≈17 %", "≈10-15 %"]


def grafico_focos(p, modo):
    W, H = 960, 596
    x0, esc = 450, 9.2
    top0, paso = 148, 66
    c = [f'<rect width="{W}" height="{H}" fill="{p["fondo"]}"/>',
         f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{p["filete"]}"/>',
         f'<defs><pattern id="ray{modo}" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
         f'<rect width="3" height="7" fill="{p["ambar"]}"/></pattern></defs>',
         texto(40, 58, "A dónde se van los tokens", 30, p["texto"], 700, extra='letter-spacing="-0.4"'),
         texto(40, 88, "Peso de cada foco en el consumo equivalente de un entorno real: 211 sesiones de Claude Code,", 16, p["suave"]),
         texto(40, 109, "del 12-10 al 24-11-2026.", 16, p["suave"])]
    base = top0 - 20
    fin = top0 + paso * 5 - 20
    for v in range(0, 51, 10):
        x = x0 + v * esc
        c.append(f'<path d="M{n(x)} {base}V{fin}" stroke="{p["filete"]}" stroke-width="1"/>')
        c.append(texto(x, fin + 24, f"{v} %", 14, p["suave"], anchor="middle"))
    for i, (nom, desc, val, rango, indirecto) in enumerate(FOCOS):
        top = top0 + i * paso
        cy = top + 14
        c.append(texto(40, top + 12, nom, 18, p["texto"], 600))
        c.append(texto(40, top + 34, desc, 14, p["suave"]))
        ancho = val * esc
        if indirecto:
            c.append(f'<rect x="{x0}" y="{cy - 12}" width="{n(ancho)}" height="24" rx="3" fill="url(#ray{modo})" '
                     f'stroke="{p["ambar"]}" stroke-width="1.5"/>')
        else:
            c.append(f'<rect x="{x0}" y="{cy - 12}" width="{n(ancho)}" height="24" rx="3" fill="{p["ambar"]}"/>')
        fin_barra = x0 + ancho
        if rango:
            xa, xb = x0 + rango[0] * esc, x0 + rango[1] * esc
            col = p["texto"]
            cota = f'M{n(xa)} {cy}H{n(xb)}M{n(xa)} {cy - 7}v14M{n(xb)} {cy - 7}v14'
            c.append(f'<path d="{cota}" stroke="{p["fondo"]}" stroke-width="5" stroke-linecap="round" fill="none"/>')
            c.append(f'<path d="{cota}" stroke="{col}" stroke-width="2" stroke-linecap="round" fill="none"/>')
            fin_barra = xb
        c.append(texto(fin_barra + 14, cy + 6, ETIQ[i], 18, p["texto"], 700))
    c.append(texto(40, H - 62, "Los focos se solapan: un subagente también lee caché y escribe salida, así que no suman 100 %.", 14, p["suave"]))
    c.append(texto(40, H - 40, "Medido en un solo entorno, no es una media general. Son USD de API equivalentes, no facturación.", 14, p["suave"]))
    c.append(texto(40, H - 18, "Barra con rayas: estimado. Cota: rango observado.", 14, p["suave"]))
    return svg(W, H, "".join(c), "A dónde se van los tokens",
               "Barras horizontales: subagentes largos 40 %, caché fría 24 %, contexto gigante 23 %, salida 17 % y lecturas sin filtrar 10-15 % estimado.")


# matriz skill x foco: D directo, I indirecto, M mide
MATRIZ = {
    "pausa-sin-coste": ("traspaso y aviso de caché fría", ".DI..", "≈15-20 %"),
    "contexto-acotado": ("un tema por sesión", ".ID..", "≈10 %"),
    "lectura-quirurgica": ("localizar y leer solo el rango", "..I.D", "≈5-8 %"),
    "salida-filtrada": ("medir antes de volcar", "..I.D", "≈3-5 %"),
    "delegacion-economica": ("modelo explícito, informe corto", "D.I..", "≈12-18 %"),
    "respuesta-justa": ("completa y sin duplicar", "..ID.", "≈3-4 %"),
    "auditoria-consumo": ("mide, no recorta", "MMMMM", "mide"),
}
# columnas: subagentes, caché fría, contexto, salida, lecturas
COLS = [("Subagentes", "largos", "≈40 %"), ("Caché fría", "al reanudar", "≈24 %"),
        ("Contexto", "gigante", "≈23 %"), ("Salida y", "razonamiento", "≈17 %"),
        ("Lecturas", "sin filtrar", "≈10-15 %")]


def grafico_acciones(p, modo):
    W, H = 1130, 716
    cent = [450, 570, 690, 810, 930]
    fila0, paso = 214, 56
    c = [f'<rect width="{W}" height="{H}" fill="{p["fondo"]}"/>',
         f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" fill="none" stroke="{p["filete"]}"/>',
         texto(40, 58, "Cómo actúa cada skill sobre cada foco", 30, p["texto"], 700, extra='letter-spacing="-0.4"'),
         texto(40, 88, "Cada skill ataca un foco concreto de consumo; la auditoría los mide para comprobar el efecto.", 16, p["suave"])]
    for (a, b, pct), x in zip(COLS, cent):
        c.append(texto(x, 138, a, 15, p["texto"], 600, "middle"))
        c.append(texto(x, 157, b, 15, p["texto"], 600, "middle"))
        c.append(texto(x, 184, pct, 16, p["ambar"], 700, "middle"))
    c.append(texto(1060, 138, "Ahorro", 15, p["texto"], 600, "middle"))
    c.append(texto(1060, 157, "estimado", 15, p["texto"], 600, "middle"))
    c.append(f'<path d="M40 198H{W - 40}" stroke="{p["filete"]}" stroke-width="1.5"/>')
    for i, clave in enumerate(SKILLS):
        top = fila0 + i * paso
        cy = top + paso / 2 - 6
        sub, celdas, ahorro = MATRIZ[clave]
        c.append(f'<g transform="translate(40 {n(cy - 20)}) scale(.625)">{icono_cuerpo(clave)}</g>')
        c.append(texto(96, cy - 2, clave, 17, p["texto"], 600))
        c.append(texto(96, cy + 17, sub, 14, p["suave"]))
        for ch, x in zip(celdas, cent):
            if ch == "D":
                c.append(f'<circle cx="{x}" cy="{n(cy)}" r="11" fill="{p["agua"]}"/>')
            elif ch == "I":
                c.append(f'<circle cx="{x}" cy="{n(cy)}" r="5" fill="{p["agua"]}"/>')
            elif ch == "M":
                c.append(f'<circle cx="{x}" cy="{n(cy)}" r="9" fill="none" stroke="{p["agua"]}" stroke-width="2.5"/>')
        c.append(texto(1060, cy + 6, ahorro, 17, p["texto"] if ahorro != "mide" else p["suave"], 700 if ahorro != "mide" else 400, "middle"))
        c.append(f'<path d="M40 {n(top + paso - 0.5)}H{W - 40}" stroke="{p["filete"]}" stroke-width="1"/>')
    ly = fila0 + 7 * paso + 40
    c.append(f'<circle cx="52" cy="{ly - 5}" r="11" fill="{p["agua"]}"/>')
    c.append(texto(72, ly, "Actúa directamente", 15, p["texto"]))
    c.append(f'<circle cx="262" cy="{ly - 5}" r="5" fill="{p["agua"]}"/>')
    c.append(texto(276, ly, "Ayuda de forma indirecta", 15, p["texto"]))
    c.append(f'<circle cx="518" cy="{ly - 5}" r="9" fill="none" stroke="{p["agua"]}" stroke-width="2.5"/>')
    c.append(texto(536, ly, "Mide", 15, p["texto"]))
    c.append(texto(40, ly + 40, "Los porcentajes de foco son medidos en un solo entorno; los de ahorro son estimaciones y se solapan:", 14, p["suave"]))
    c.append(texto(40, ly + 60, "el conjunto se estima en 35-55 %. Se comprueba con scripts/consumo_tokens.py antes y después.", 14, p["suave"]))
    return svg(W, H, "".join(c), "Cómo actúa cada skill sobre cada foco de consumo",
               "Matriz de siete skills por cinco focos de consumo, con ahorro estimado por skill.")


# --------------------------------------------------------------- principal ---
def main():
    tabla = []
    tabla.append(("logo.svg", logo()))
    tabla.append(("logo-icono.svg", logo_icono()))
    tabla.append(("banner-oscuro.svg", banner(OSCURO, "o")))
    tabla.append(("banner-claro.svg", banner(CLARO, "c")))
    for k in SKILLS:
        tabla.append((f"skills/{k}.svg", icono(k)))
    for modo, p in (("oscuro", OSCURO), ("claro", CLARO)):
        tabla.append((f"graficos/focos-{modo}.svg", grafico_focos(p, modo[0])))
        tabla.append((f"graficos/acciones-{modo}.svg", grafico_acciones(p, modo[0])))
    total = 0
    for ruta, cont in tabla:
        kb = escribir(ruta, cont)
        total += kb
        print(f"{ruta:42} {kb:6.1f} KB")
    print(f"{'total':42} {total:6.1f} KB")

    print("\nContraste (AA texto normal >= 4,5; elementos gráficos >= 3):")
    for nombre, p in (("oscuro", OSCURO), ("claro", CLARO)):
        for a, b, minimo in (("texto", "fondo", 4.5), ("suave", "fondo", 4.5), ("ambar", "fondo", 4.5),
                             ("agua", "fondo", 4.5), ("texto", "superficie", 4.5), ("filete", "fondo", 1.0)):
            r = contraste(p[a], p[b])
            print(f"  {nombre:6} {a:6} sobre {b:10} {r:5.2f}  {'ok' if r >= minimo else 'NO'}")
    for a in ("ambar", "agua", "apagado", "texto", "suave"):
        print(f"  placa  {a:7} sobre fondo      {contraste(PLACA[a], PLACA['fondo']):5.2f}")


if __name__ == "__main__":
    sys.exit(main())
