# Chime CFSI — V0.4 · corrección del catálogo nativo

El usuario observó letras incoherentes en menú/configuración tras V0.2.
Se volvió a leer la muestra privada. En el lector MO del ejecutable x64,
la rutina de lectura de cadenas (RVA 0x72bb00) lee los descriptores de
longitud, toma solo el primer y el último desplazamiento para leer un
bloque y, después, avanza acumulativamente por longitud + 1. Por tanto,
un catálogo estándar no contiguo no es compatible con este lector.
V0.2 añadía traducciones al final y modificaba descriptores individuales:
era un MO válido para GNU gettext, pero no para esta implementación.

## Resultado reproducido en la muestra privada

Los 19.672 mensajes se verificaron con un simulador independiente de la
lectura secuencial observada, además de GNU gettext. Se conserva el texto
original de la cabecera y todas las claves.

| Catálogo | Desajustes de posición en valores | Valores distintos de su descriptor |
|---|---:|---:|
| Original | 0 | 0 |
| V0.2 (12 valores desplazados al final) | 19.654 | 19.637 |
| V0.4 (12 valores, áreas de claves y valores consecutivas) | 0 | 0 |

MO original: 3.551.460 bytes. MO V0.4: 3.551.484 bytes. CFSI candidato:
3.551.520 bytes. Se confirma estructura/lectura simulada, no render real.
No se incluyen archivos ni textos del juego en el repositorio.

## Prueba del servidor

- Servidor.exe → CHIME CFSI junto a SIGLUS → EXE original ReZERO-TPT.exe.
  Instalar Chime IA.exe; no se distribuye una herramienta aparte.
- Abrir Chime IA.exe con el juego cerrado. Sí = catálogo corregido. No =
  control con los bytes ingleses intactos. El modo --estable de V0.3
  sigue disponible para comprobar las cinco etiquetas ASCII sin cambios de
  tamaño, y --original / --restaurar para recuperar el catálogo original.
- Buscar Opciones, Guardar, Cargar, Atrás, Menú IA y otras etiquetas de la
  prueba. Esta revisión prueba el mecanismo con 12 valores, no todo el guion.
- Estado / Diagnóstico permite consultar el modo y el conteo. Los recursos
  y los dos trabajadores de la compilación 20 auténtica se verifican
  byte por byte. Los otros motores no se sustituyen con versiones antiguas.

Pendiente de comprobar: presentación real (incluidas tildes), OPUS para
todo el texto, actualización en vivo, memoria por juego y panel F10.
