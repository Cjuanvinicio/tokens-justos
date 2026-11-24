#!/bin/sh
# tokens-justos: puerta barata para no arrancar Python cuando el hook no tiene nada que hacer.
# Uso: sh puerta.sh aviso|bash|lectura   (recibe por stdin el JSON del hook).
# Falla en abierto: SIEMPRE sale 0. Ojo: "python3 archivo-que-no-existe" y "sh archivo-que-no-existe"
# salen con 2, que Claude Code trata como bloqueo (prompt o Read rechazados); por eso aquí se comprueba
# que python3 y el script existen y nunca se propaga el código de salida de Python.
dir=$(dirname "$0")

hay() {   # hay script.py -> python3 disponible y el script presente
  command -v python3 >/dev/null 2>&1 && [ -f "$dir/$1" ]
}

case "$1" in
  aviso)
    if hay aviso_cache_fria.py; then
      python3 -I "$dir/aviso_cache_fria.py"
      exit 0
    fi
    ;;
  bash)
    on=0
    for v in "${CLAUDE_PLUGIN_OPTION_FILTRO_BASH:-}" "${TOKENS_JUSTOS_FILTRO_BASH:-}"; do
      case "$v" in 1|true|TRUE|True|on|si|yes) on=1 ;; esac
    done
    if [ "$on" = 1 ] && hay filtrar_salida.py; then
      python3 -I "$dir/filtrar_salida.py"
      exit 0
    fi
    ;;
  lectura)
    entrada=$(cat)
    case "$entrada" in
      *.png\"*|*.PNG\"*|*.jpg\"*|*.JPG\"*|*.jpeg\"*|*.JPEG\"*|*.gif\"*|*.GIF\"*|*.webp\"*|*.WEBP\"*)
        if hay reducir_lectura.py; then
          printf '%s' "$entrada" | python3 -I "$dir/reducir_lectura.py"
        fi
        ;;
    esac
    exit 0
    ;;
esac
cat >/dev/null 2>&1
exit 0
