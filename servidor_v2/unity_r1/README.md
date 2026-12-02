# Unity R1 — motor E1 integrado como nueva base

Unity R1 sustituye el árbol histórico R1–R52 conservado en la rama de archivo. Su motor de implementación es el núcleo E1, mantenido dentro de \`unity_e1/\` para preservar sus contratos Python y ensamblados nativos. La etiqueta de producto y la carpeta de integración del Servidor pasan a ser **Unity R1**.

## Alcance incorporado

- Detección de versiones Unity identificables, runtime Mono/IL2CPP y arquitectura.
- Matriz de compatibilidad explícita; detección no equivale a certificación.
- Instalación Mono Windows x86/x64 con BepInEx 5.4.23.6.
- Instalación del plugin IL2CPP Windows/Linux x64 solo con BepInEx 6.0.0-be.793 ya instalado.
- Inventario de recursos, preparación local OPUS, SQLite, presentación cache-first y restauración por manifiesto.
- Diagnósticos estructurados, compatibilidad, seis superficies UI y pruebas automatizadas.

## Nombres internos conservados

El paquete Python se conserva como \`unity_e1\`, y los ensamblados/contratos \`UNITY_E1_*\` siguen identificando la generación de implementación E1. La aplicación Servidor presenta esta entrega como **Unity R1**. Esto evita romper imports, hashes y contratos de los plugins al cambiar el nombre de la línea de producto.

## Estado de integración con Servidor

Esta carpeta contiene el motor E1. La conexión operativa con el host Windows del Servidor requiere además el puente local OPUS, el empaquetado de \`UnityR1Runtime.exe\` y los dos plugins nativos, y los controles del host para seleccionar original/copia, preparar, Jugar ahora, cancelar, consultar diagnóstico y restaurar. No se debe declarar integración final hasta que esos controles y su flujo completo superen CI.

## Seguridad y certificación

- El piloto exige una copia independiente verificable y confirmación explícita.
- No se instala sobre perfiles no soportados o ambiguos.
- BepInEx 6 existente no se descarga, sustituye ni actualiza.
- Las pruebas sintéticas y la compilación no certifican un juego real.
