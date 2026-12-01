# Unity R39 — registro de capacidades de adaptadores

**Estado:** etapa de arquitectura y contratos sintéticos.  
**Base:** rama R38, revisión estática del motor Unity.  
**No realiza:** lectura de videojuegos reales, instalación en juegos, modificación de recursos originales ni generación del EXE final.

## Objetivo

R39 introduce un registro determinista que separa seis dimensiones:

1. Versión exacta y familia Unity.
2. Backend Mono o IL2CPP.
3. Arquitectura x86/x64.
4. Superficies de texto candidatas.
5. Formatos de recursos y alcance de los lectores existentes.
6. Tipos de contenido que tienen una ruta específica o siguen pendientes.

La salida del registro es exclusivamente diagnóstica. Nunca autoriza la instalación ni declara que un texto fue detectado, traducido o presentado.

## Inventario previo que se conserva

R39 no duplica los módulos existentes:

| Módulo | Capacidad existente | Límite que el registro mantiene |
|---|---|---|
| R2 | Contrato de texto, cola, cabecera AssetBundle y superficies nativas | No es un cargador general ni un extractor de todos los Assets |
| R11 | Paginación de diálogos | Requiere integración del propietario del diálogo |
| R12 | Plantillas dinámicas y valores explícitos | No infiere plantillas desde texto arbitrario ni ejecuta Smart String |
| R19 | Catálogo de menús, diálogos, notificaciones, opciones y textos dinámicos | Catálogo fijo de un perfil de juego |
| R25 | Compilación de seis superficies contra referencias Mono x64 | Matriz declarada de diez versiones; no prueba instalación o render universal |
| R30 | Primeras apariciones, opciones seleccionadas y QA visual | Filas fijas y evidencia visual acotada; no es un hook universal de elecciones |
| R31 | Matriz de 64 archivos de editor/publicador, 28 versiones, Mono e IL2CPP | Lectura y compilación de referencias; native_text_certified permanece false |
| R35 | Addressables StringTable y bundles locales tipados | Lector acotado, no todos los recursos Unity |
| R36 | Autorización, perfiles fijados, transacción y restauración | Rutas concretas con hashes; no instalador general |
| R37 | Interfaz unificada e informe | Reconocimiento de versión no equivale a compatibilidad de instalación |

## Registro de superficies

El registro conserva las candidatas de version_profile de R2:

- GUIText
- TextMesh
- IMGUI
- uGUI
- TextMesh Pro, si el paquete está presente
- UI Toolkit, si el paquete runtime está presente

La palabra candidata significa solamente que esa superficie puede existir en esa familia. R39 no inspecciona escenas ni demuestra que un juego use el control. El campo control_presence permanece not_scanned.

## Registro de recursos

Los lectores se clasifican por alcance:

- Esquema JSON explícito: lector implementado para su esquema declarado.
- Addressables StringTable: candidato tipado y acotado.
- Cabecera AssetBundle: solo metadatos.
- Recursos R19/R30/R36: rutas o perfiles fijados.
- Resources/TextAsset genérico, StreamingAssets genérico y texto de componentes arbitrarios: pendientes.
- OCR: canal de QA, no sustituto de presentación nativa.

## Registro de tipos de texto

R39 hace visible que los siguientes caminos no son equivalentes:

- Diálogos: paginación R11 solo con propietario autorizado.
- Valores dinámicos/HUD: plantillas explícitas R12.
- Menús, notificaciones y opciones: catálogo fijo R19.
- Elecciones: filas seleccionadas y QA visual R30.
- Tooltips y subtítulos: sin lector/presentador general.

## Runtime y seguridad

Mono e IL2CPP se resuelven por separado. R39 no genera un cargador Mono ni un puente IL2CPP. El registro no selecciona automáticamente una versión vecina, no considera ARM64 instalable por inferencia y mantiene los perfiles de previsualización o desconocidos en estado de bloqueo.

La instalación continúa deshabilitada en este módulo. Solo un manifiesto exacto, autorizado, con dependencias y recibos verificados podrá habilitar una ruta futura. La transacción y restauración R36 no se relajan.

## Matrices de evidencia ya declaradas

- R25: diez versiones de referencia para compilación de API Mono x64 y seis superficies. No representa resultados de instalación.
- R31: inventario de 64 archivos, 28 versiones, 36 Mono y 28 IL2CPP; doce perfiles de arranque explícitos. El informe conserva native_text_certified=false.

El registro no convierte esas matrices en compatibilidad universal.

## Prueba sintética

Desde esta carpeta, ejecutar:

    python -m unittest -v

Ejemplo de consulta diagnóstica:

    python adapter_registry.py --version 6000.3.17f1 --backend mono --arch x64

La salida JSON identifica familia, backend, arquitectura, superficies candidatas, lectores disponibles, límites de contenido y motivos por los que no se autoriza instalar.

## Siguiente etapa

R40 debe convertir los lectores en inventarios de solo lectura por formato y producir recibos por archivo/recurso. Después se integrarán los estados de R39 en el informe de Unity. Los puentes de runtime y los adaptadores de presentación se habilitarán solo cuando exista una ruta exacta y autorizada.

No se ejecutan juegos reales en R39, no se instala nada dentro de juegos y no se construye el nuevo EXE.
