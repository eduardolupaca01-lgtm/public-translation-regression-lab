# Servidor R46 — Godot R1 independiente

Base inmutable: R45 Fix8 9eec0294ee8c6522ea6608cf1b81746354e1793b, aceptación real 46178629622. Adaptador nuevo, sin importar adaptadores o recursos anteriores.

Referencias de requisitos: [TX203 y Ultra](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/blob/analysis/tx769-tx203-ultra-renpy-20261122/docs/TX769_AUDITORIA_TX203_RC_ULTRA_RENPY_Y_RPG.md), [auditoría de portabilidad](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/blob/audit/tx200-selfcontained-game-local-20261122/docs/TX200_GAME_LOCAL_TRANSFER_AUDIT.md). Las pruebas históricas sobre Godot 4.3 son controladas, no garantía de juegos comerciales.

API oficial 4.3: ProjectSettings, TranslationServer, Translation, HTTPRequest, OS.create_process. Referencias https://docs.godotengine.org/en/4.3/classes/class_projectsettings.html y https://docs.godotengine.org/en/4.3/classes/class_translationserver.html. Formato PCK: https://github.com/godotengine/godot/blob/4.3-stable/core/io/file_access_pack.cpp.

- Piloto fuente Godot 4.3 GDScript, configuración override.cfg nueva solo si no existe, autoload separado, archivos y SHA propios, memoria SQLite en el juego. Restaurar retira activación y conserva memoria y originales.
- Lectura de cabeceras PCK externas y embebidas sin modificar, ejecutar ni descifrar. NO instala sobre exportados, C#, otras versiones o configuraciones ajenas.
- Puente nativo TranslationServer, no cambia Label.text ni locale, solo texto simple visible, evita campos editables, opciones complejas, tags y cambios de números. F10 vertical independiente. Cola limitada y HTTP local autenticado, worker separado con monitor del proceso padre y caché por modelo.
- No confundir entradas de catálogo con dibujo real. No se declara universal ni entregable: faltan pruebas con SDK original, inferencia OPUS real, exportaciones con PCK separado e integrado, renderizado, reabrir y restaurar, y toda la matriz de regresiones Fix8. Las rutas existentes conservan sus contratos.

## Preflight R1
CI aislada: Go Windows/Linux, memoria y protecciones Godot, regresiones existentes RenPy/Web/R44 y compilación del UI real. Fixture nuevo con SDK oficial 4.3 verificado con SHA512, autoload, servicio HTTP determinista, Label nativo (conteo de caracteres del layout y fuente intacta), cambio de escena simulado mediante cambio de texto, japonés, botón, entrada protegida, F10 y reapertura. La prueba usa resultados deterministas, no pesos OPUS; no es todavía una aceptación de renderizado de píxeles ni de paquete Windows.
