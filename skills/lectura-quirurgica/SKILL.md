---
name: lectura-quirurgica
description: Úsala antes de explorar código, documentos o logs grandes, PDF o imágenes. Localiza primero con búsqueda, lee solo el rango necesario y agrupa las lecturas independientes en una sola ronda.
---

# Lectura quirúrgica

Lo que entra en el hilo principal se paga una vez al escribirlo y otra vez en cada turno siguiente
hasta la próxima compactación. Una lectura de 20k caracteres que no hacía falta cuesta muchas veces
su tamaño.

## Procedimiento

1. **Localiza antes de leer.** Grep (o `grep -n`) con un patrón concreto y límite de resultados, o
   Glob para encontrar archivos. No abras un archivo para "ver qué hay".
2. **Lee el rango.** Read con `offset` y `limit`, unas 40 líneas alrededor de cada resultado. Si no
   basta, amplía el rango; no saltes a leer el archivo entero a ciegas.
3. **Read completo solo si** el archivo tiene menos de ~300 líneas o lo vas a reescribir entero.
   Para saber el tamaño: `wc -l archivo`.
4. **No releas lo que acabas de editar.** El harness ya conoce el estado del archivo tras Edit o
   Write.
5. **Varias lecturas independientes en la misma ronda.** Cada ronda extra relee todo el contexto.
6. **PDF.** Para texto: `pdftotext -layout f.pdf - | grep -n -i 'patrón'` y luego
   `pdftotext -f N -l N`. Para algo visual, Read con `pages` acotado (1-3 páginas).
7. **Imágenes**, solo si hace falta un juicio visual. Para comprobar una web, mejor el texto o el
   DOM de la página que una captura. El hook del plugin reduce las imágenes grandes a 1280 px; si
   necesitas el detalle fino, vuelve a leer la ruta original y pasará entera.
8. **Logs.** `tail -n 100`, `grep -n -E 'error|warn' | tail -n 40` o `journalctl -n 50 --no-pager`,
   nunca el log completo.

## Delegar la lectura

Si hay que barrer muchos archivos o documentos largos y del resultado solo importan unas líneas,
encárgaselo a un subagente que devuelva rutas y conclusiones (ver `delegacion-economica`).
