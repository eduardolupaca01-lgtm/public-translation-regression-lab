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

La integración del host Windows está implementada en `servidor_v2/cmd/servidor/`: la quinta pestaña se muestra como UNITY, permite seleccionar el ejecutable original y una copia independiente, diagnosticar, preparar, Jugar ahora, cancelar, consultar estado y restaurar. El worker `UnityR1Runtime.exe` reutiliza el OPUS local del Servidor y la memoria SQLite de E1. El empaquetador incluye el runtime y los dos adaptadores nativos con hashes en el manifiesto. La entrega solo se considera terminada cuando pasan las pruebas del motor, host, empaquetado y compilación Windows del Servidor.

## Seguridad y certificación

- El piloto exige una copia independiente verificable y confirmación explícita.
- No se instala sobre perfiles no soportados o ambiguos.
- BepInEx 6 existente no se descarga, sustituye ni actualiza.
- Las pruebas sintéticas y la compilación no certifican un juego real.
