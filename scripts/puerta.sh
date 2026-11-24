#!/bin/sh
# tokens-justos: puerta barata para no arrancar Python cuando el hook no tiene nada que hacer.
# Uso: sh puerta.sh bash|lectura   (recibe por stdin el JSON del hook). Falla en abierto: sale 0.
dir=$(dirname "$0")
case "$1" in
  bash)
    on=0
    for v in "${CLAUDE_PLUGIN_OPTION_FILTRO_BASH:-}" "${TOKENS_JUSTOS_FILTRO_BASH:-}"; do
      case "$v" in 1|true|TRUE|True|on|si|yes) on=1 ;; esac
    done
    if [ "$on" = 1 ]; then
      exec python3 -I "$dir/filtrar_salida.py"
    fi
    ;;
  lectura)
    entrada=$(cat)
    case "$entrada" in
      *.png\"*|*.PNG\"*|*.jpg\"*|*.JPG\"*|*.jpeg\"*|*.JPEG\"*|*.gif\"*|*.GIF\"*|*.webp\"*|*.WEBP\"*)
        printf '%s' "$entrada" | python3 -I "$dir/reducir_lectura.py"
        ;;
    esac
    exit 0
    ;;
esac
cat >/dev/null 2>&1
exit 0
