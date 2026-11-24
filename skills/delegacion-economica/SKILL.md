---
name: delegacion-economica
description: Úsala antes de lanzar un subagente con Agent (del equipo o no) o al planificar una fase de implementación. Decide si delegar, con qué model y effort, y con qué encargo e informe acotados.
---

# Delegación económica

Los subagentes largos son el foco de gasto más caro: cada uno arranca con su propio prefijo
(7-25k tokens), no lee la caché del hilo principal y su caché dura solo 5 minutos.

## 1. ¿Delegar o hacerlo aquí?

- **Delega** lo voluminoso con poco resultado: barrer logs o muchos archivos, investigar en la web,
  verificar con capturas, compilar y probar. El subagente se queda el ruido y devuelve lo útil.
- **Hazlo aquí** si son menos de 3 llamadas a herramientas o si hace falta el contexto que ya está en
  el hilo. Explicarlo en un encargo costaría más que hacerlo.

## 2. Modelo y esfuerzo, siempre explícitos

Pasa siempre `model` y `effort` en Agent, también para general-purpose y Explore. Sin ellos, el
subagente hereda el modelo de la sesión (Opus). Para los agentes `equipo-*` manda la tabla de la
skill `equipo` (`~/.claude/skills/equipo/SKILL.md`); esta es la misma escala aplicada a cualquier
subagente:

| Nivel | Cuándo | `model` / `effort` |
|---|---|---|
| Ligero | Resumir, ordenar, seguimiento rutinario, segunda pasada sin cambios de fondo, búsqueda sencilla | `sonnet` / `medium` |
| Normal | Investigación con varias fuentes, ideas, diseño de pantallas, síntesis, plan pequeño | `sonnet` / `high` |
| Exigente | Arquitectura, código no trivial, evaluación con criterios y riesgos, normas o contratos | `opus` / `medium` o `high` |
| Crítico | Decisiones caras o irreversibles, seguridad antes de publicar, depuración difícil, remate final | `opus` / `xhigh` |

- Ajusta por el **encargo**, no por el rol. Sube un nivel si la salida anterior fue floja; baja uno si
  resultó más simple de lo previsto.
- El mínimo es Sonnet: la persona prefiere no bajar de Sonnet `medium`, así que no uses `haiku` salvo
  que lo pida para una extracción puramente mecánica.
- Explore usa Opus por defecto con suscripción: pásale siempre `model`. Explore y Plan no cargan
  CLAUDE.md, así que incluye en el encargo las reglas que necesiten.

## 3. Encargo y vuelta acotados

- **Rutas, no textos pegados.** "Lee docs/diseno.md, apartado 2" en lugar de copiar el apartado.
- **Formato de vuelta definido**: como máximo 15 líneas, rutas absolutas y lo que falta. Nada de
  volcar archivos o salidas en el informe.
- **Una fase por ejecución** en implementaciones largas (sobre todo `equipo-implementador`): el
  subagente deja un archivo de progreso y, si queda a medias, se reanuda ese mismo subagente
  (SendMessage) en vez de lanzar uno nuevo que relea todo.
- **Esperas largas** dentro del subagente (compilaciones, descargas): en segundo plano y comprobando
  el código de salida. Cada espera de más de 5 minutos le hace reescribir su contexto.
- Lanza en paralelo, en un mismo mensaje, los subagentes que no dependen entre sí.
