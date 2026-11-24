---
name: pausa-sin-coste
description: Úsala cuando la persona anuncia que se va o hace una pausa larga ("me voy", "lo dejo por hoy", "seguimos mañana", "voy a comer") o al cerrar una fase con mucho contexto. Deja un traspaso y propone compactar con la caché aún caliente.
---

# Pausa sin coste

Al volver de una pausa de más de 1 h, la caché del hilo principal ha caducado y el primer mensaje
reescribe todo el contexto. Con 700k de contexto eso cuesta lo mismo que unos 40 turnos normales.
Compactar o traspasar **antes** de irse, con la caché caliente, cuesta una fracción.

## Qué hacer

1. **Cierra lo que esté a medias sin abrir trabajo nuevo.** No sigas "para dejarlo listo" si eso
   añade contexto que no se va a usar al volver.
2. **Escribe un traspaso** de 40-60 líneas en el proyecto (`docs/traspaso-AAAA-MM-DD.md`) o, si no
   hay proyecto, en `~/equipo/traspasos/AAAA-MM-DD-<tema>.md`. Contenido:
   - estado en dos líneas y siguiente paso exacto;
   - decisiones tomadas y su porqué;
   - archivos tocados, con rutas absolutas;
   - pendientes en orden y aprobaciones dadas o pendientes;
   - comandos de verificación;
   - preferencias de la sesión (respuestas completas en español, commits sin atribución a Claude,
     las que haya dicho la persona).
3. **Dile a la persona, con cifras, qué le conviene.** Toma el contexto actual del último turno (o
   del mod de consumo) y explica en 3-4 líneas:
   - "Ahora la caché está caliente. `/compact Conserva: <foco>` cuesta poco y deja un contexto
     pequeño para la vuelta."
   - "Si lo dejas así, al volver se reescriben ≈<contexto>k tokens."
   - Alternativa: `/rename <tema>` y `/clear`; al volver, en una sesión nueva: "lee <ruta del
     traspaso>".
   Tú no puedes ejecutar `/compact` ni `/clear`: los ejecuta la persona.
4. Si el contexto es pequeño (menos de ~150k), basta el traspaso o ni eso: dilo y no insistas.

## Qué no hacer

- No compactes a mitad de una tarea: el resumen pierde el hilo justo donde hace falta.
- No cambies de modelo ni de servidores MCP antes de irte: rompe la caché igual que la pausa.
- No copies el traspaso en el chat: da la ruta y un resumen de dos líneas.

El hook `aviso_cache_fria` del plugin avisa al volver si se pasó la pausa sin hacer esto.
