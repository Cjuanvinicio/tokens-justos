# Identidad visual de tokens-justos

**Dirección en una frase:** un instrumento de medida en grafito verdoso, donde varios hilos ámbar (lo que se gasta) se
estrechan hasta una sola línea verde agua (lo justo).

Es la identidad del repositorio, distinta a propósito de la de `equipo-agentes` (azul tinta, acento índigo,
constelación). Aquí no hay cielo ni nodos: hay regla, aguja y un flujo que se estrecha.

## Idea

- **El hilo que se estrecha** es la marca. Muchos hilos entran, uno sale. Dice "eficiencia" sin escribirlo y sirve igual
  a 24 px que a 1280 px.
- **Ámbar = consumo, verde agua = lo justo.** Los dos colores significan algo en todo el sistema: el ámbar siempre es
  lo que se gasta (barras de focos, cabeceras de porcentaje); el verde agua siempre es la acción que ajusta o el
  resultado (puntos de la matriz, final del hilo). Nunca se usan como decoración.
- **La regla.** El banner lleva una regla de medir en la base: el proyecto mide antes de recortar.
- Lo memorable es una sola cosa, el hilo. Todo lo demás (texto, filetes, plaquitas) se queda quieto.

## Paleta

| Rol | Oscuro | Claro | Uso |
|---|---|---|---|
| Fondo (grafito / papel) | `#0F191C` | `#F5F8F8` | Lienzo de banners y gráficos |
| Superficie | `#16252A` | `#FFFFFF` | Tarjetas si hicieran falta |
| Filete | `#2B4047` | `#C5D3D6` | Regla, rejillas, separadores (decoración, no texto) |
| Texto | `#E8F0F1` | `#11262B` | Títulos y datos |
| Texto suave | `#9FB5BA` | `#44606A` | Descripciones, notas, ejes |
| Ámbar (consumo) | `#F2B84B` | `#8A5A00` | Lo que se gasta |
| Verde agua (justo) | `#58C9B0` | `#0B6B5D` | Acción, resultado, ahorro |
| Placa de iconos (siempre oscura) | `#131F23` | `#131F23` | Fondo de logo e iconos, válido en cualquier tema |

Contraste WCAG medido con `assets/generar.py` (mínimo AA: 4,5 para texto, 3 para gráficos):

| Par | Oscuro | Claro |
|---|---|---|
| Texto sobre fondo | 15,45 | 14,72 |
| Texto suave sobre fondo | 8,33 | 6,29 |
| Ámbar sobre fondo | 9,98 | 5,55 |
| Verde agua sobre fondo | 8,84 | 6,00 |
| Texto sobre superficie | 13,64 | 15,72 |

En la placa: ámbar 9,40, verde agua 8,33, gris de líneas apagadas 4,56, texto 14,56. El claro oscurece el ámbar a bronce
y el verde agua a pino porque los tonos vivos no llegan a AA sobre blanco.

## Tipografía

Fuentes de sistema, sin descargas ni recursos externos:
`'Segoe UI','Helvetica Neue',Roboto,'Noto Sans','DejaVu Sans',Arial,sans-serif`.

| Elemento | Tamaño | Peso | Notas |
|---|---|---|---|
| Título de banner | 60 | 700 | Tracking -1,4 para que "tokens-justos" se lea como un bloque |
| Título de gráfico | 30 | 700 | Tracking -0,4 |
| Etiqueta de fila | 17-18 | 600 | Sentence case, sin mayúsculas sostenidas |
| Subtítulo y notas | 14-16 | 400 | Nunca por debajo de 14 |
| Cifras clave | 16-18 | 700 | Siempre con "≈" si son medias o estimaciones |

Las cifras llevan "≈" si no son exactas y "estimado" si no se han medido. Los textos de los SVG se escriben en español,
con "%" separado por un espacio y coma decimal.

## Iconos de skill (`assets/skills/<nombre>.svg`)

- Lienzo 64×64, placa oscura de esquinas de radio 14 con filete interior. La placa propia hace que funcionen sobre fondo
  claro y oscuro sin versión doble.
- Zona útil 12-52. Trazo 3 (2,5 para detalles secundarios), puntas y uniones redondas, sin relleno salvo un 16 % de
  ámbar en el embudo.
- Dos colores con significado: ámbar para el contorno o el objeto principal, verde agua para el punto o la línea que
  ajusta. El gris apagado (`#6C8A92`) solo para lo que se descarta.
- Una silueta distinta por skill, reconocible a 48 px: anillo con pausa, cuatro esquinas, documento entre corchetes,
  embudo, árbol de tres hojas, globo con cota, aguja con escala.
- Sin texto, sin degradados, sin sombras. Los iconos no repiten la marca (el hilo): esa es solo del proyecto.
- Cada icono lleva `<title>` y `<desc>`; en el README se usan con `alt` vacío cuando el nombre ya está al lado.

## Gráficos

- `graficos/focos-*.svg`: barras horizontales sobre una escala de 0 a 50 %. Barra sólida = medido, barra con rayas =
  estimado, cota = rango observado. La nota al pie dice que los focos se solapan y no suman 100 %.
- `graficos/acciones-*.svg`: matriz de 7 skills por 5 focos. Círculo grande = actúa directamente, pequeño = ayuda de
  forma indirecta, anillo = mide. Se distinguen por forma y tamaño, no solo por color.
- Cada gráfico incluye de dónde salen las cifras. Nada de ejes truncados ni 3D.

## Uso

| Archivo | Dónde |
|---|---|
| `banner-oscuro.svg`, `banner-claro.svg` | Cabecera del README con `<picture>` y `prefers-color-scheme` |
| `logo.svg` | Marca completa (placa con nombre), para presentaciones o documentos |
| `logo-icono.svg` | Solo la marca, cuadrada, para el avatar del repo y la ficha del plugin |
| `skills/*.svg` | Tabla de skills del README, a 48 px |
| `graficos/*.svg` | README, a 100 % de ancho, con `<picture>` oscuro/claro |

## Accesibilidad

- Todos los SVG llevan `role="img"`, `<title>` y `<desc>`.
- Ningún dato depende solo del color: forma, tamaño, rayas y etiquetas numéricas lo repiten.
- Texto mínimo de 14 px en gráficos de 960-1130 px de ancho; GitHub los reduce al ancho de la columna, así que las
  notas siguen siendo legibles pero conviene no bajar de ahí.
- Sin animación. Sin JavaScript, sin fuentes ni imágenes externas. Cada archivo pesa menos de 16 KB.

## Regenerar

Todos los SVG salen de un único script con la paleta en un diccionario, así que oscuro y claro no se desincronizan:

```
python3 -I assets/generar.py
```

El script valida cada SVG con `xml.etree`, rechaza scripts y enlaces externos, comprueba el peso (menos de 40 KB) e
imprime los contrastes. Las vistas previas PNG (`preview/`, ignorada por git) se hacen con `rsvg-convert`.
