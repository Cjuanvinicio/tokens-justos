---
name: contexto-acotado
description: Úsala cuando, en una sesión larga, la persona cambia a un tema no relacionado, el contexto pasa de ~250k, se cierra una fase o se abandona un camino. Elige entre /clear, /compact con foco o /rewind sin romper la caché.
---

# Contexto acotado

Cada turno relee todo el contexto. Con 300k de media, cada ronda de herramientas cuesta lo mismo que
releer un libro. Mantener la sesión en un solo tema es la palanca más barata.

## Elegir la salida

| Situación | Recomienda a la persona | Por qué |
|---|---|---|
| Tema nuevo sin relación | `/rename <tema actual>` y `/clear` (o sesión nueva) | El contexto anterior no aporta nada al nuevo tema |
| Fase terminada, mismo proyecto | Escribe tú un traspaso breve y propón `/compact Conserva: <foco>` | Conserva lo decidido con un contexto pequeño |
| Camino abandonado (prueba fallida, error de enfoque) | `/rewind` al punto anterior | Vuelve a un prefijo ya cacheado; compactar costaría más |
| Dos correcciones fallidas seguidas | `/clear` y un prompt mejor con lo aprendido | Una tercera corrección suele salir peor y más cara |
| A mitad de una tarea | Nada todavía | Compactar a mitad pierde el hilo |

Tú no puedes ejecutar estos comandos: propónlos en una línea, con el motivo.

## Cosas que rompen la caché (evítalas en sesiones grandes)

- Cambiar de modelo (`/model`, skills con `model:`), activar `/fast` o conectar y desconectar
  servidores MCP. Cada modelo tiene su propia caché. Si hace falta otro modelo, usa un subagente.
- Cambiar el esfuerzo sí es seguro en Opus y Sonnet 5.5.
- Tareas recurrentes (cron, `ScheduleWakeup`, `/loop`) en una sesión gorda: cada disparo envía el
  contexto completo. Mejor una sesión pequeña o un timer del sistema.

## Higiene de herramientas

- Prefiere la CLI (`gh`, `vercel`, `supabase`, `docker`) a su servidor MCP cuando hagan lo mismo.
- En ToolSearch usa `select:<nombre exacto>` para no traer definiciones de más.
- Material que van a usar varios agentes: que uno lo resuma en un archivo y los demás lean el resumen.
