#!/bin/sh
# tokens-justos: guarda la línea base de consumo (o una medición posterior) en JSON.
# Uso: tools/medir-linea-base.sh [DIAS] [SALIDA]
#   DIAS   periodo hacia atrás desde hoy (por defecto 14)
#   SALIDA archivo JSON (por defecto docs/linea-base-AAAA-MM-DD.json en el repo)
# Solo lectura sobre ~/.claude/projects; no usa red.
set -eu
raiz_repo=$(cd "$(dirname "$0")/.." && pwd)
dias=${1:-14}
hoy=$(date +%F)
salida=${2:-"$raiz_repo/docs/linea-base-$hoy.json"}
tmp="$salida.tmp"
python3 -I "$raiz_repo/scripts/consumo_tokens.py" --json --dias "$dias" \
  --precios "$raiz_repo/scripts/precios-referencia.json" > "$tmp"
mv "$tmp" "$salida"
python3 -I - "$salida" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
i = d["indicadores"]
print("Guardado:", sys.argv[1])
print("Periodo desde", d["filtros"]["desde"], "| sesiones", len(d["sesiones"]),
      "| prompts", i["prompts_humanos"], "| subagentes", i["subagentes_ejecuciones"])
print("Contexto medio principal", i["contexto_medio_principal"],
      "| reescritura tras pausas >=60 min por 100 prompts", i["reescritura_tras_pausa_60_por_100_prompts"])
print("Coste equivalente estimado (no facturación): ~%s USD" % d.get("coste_usd", {}).get("total"))
PY
