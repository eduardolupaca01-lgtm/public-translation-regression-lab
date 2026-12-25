# Motor 22 — Unreal Engine / IoStore (investigación)

Estado: lector experimental y pruebas de integridad; **no es todavía un instalador ni una traducción funcional en partida**. Base: CHIME v0.12 (commit 7339ef54f67b4c7f1a9aa0cdc5bfdca5e974e717). Este directorio no modifica los 21 motores existentes, el menú del instalador, NEXUS APK ni su manual.

Caso de estudio: GOBLIN SLAYER -ANOTHER ADVENTURER- NIGHTMARE FEAST, instalación aportada v1.02, proyecto interno Dice, 25/12/2026. Solo se publican código original, fixtures sintéticos y observaciones de formato/inventario; no se publican recursos, fuentes, guiones, textos del juego ni binarios de terceros.

## 1. Inspección real

Se leyeron los siete volúmenes RAR, se inventariaron 73 archivos (3.396.021.673 bytes) y se extrajeron temporalmente los contenedores y el ejecutable para inspección en solo lectura. No se ejecutó el juego ni se modificaron originales.

- Ejecutable x64 PE32+, 114.213.888 bytes (108,92 MiB). La cadena UTF-16 en el ejecutable confirma Unreal Engine **5.2.1**.
- 8 PAK v11, 9 UTOC/UCAS v5; PAK con hash SHA-1 de índices verificado. PAK e IoStore sin cifrado declarado; perfil de Oodle/Kraken confirmado por cabeceras y DefaultGame.ini (bUseIoStore=True).
- Las 6 PAK de 339 bytes están vacías de entradas: sus recursos están en los pares UTOC/UCAS.
- 24.136 chunks IoStore; 22.003 rutas con nombre del índice de directorio, más 1.584 rutas PAK: 23.587 entradas con nombre. Chunks sin nombre no equivalen a archivos de texto faltantes.
- 12.442 paquetes .uasset/.umap (12.400/42) con cabeceras Zen válidas, 50.812 exports, 0 errores de cabecera. Global ScriptObjects contiene 31.027 entradas de clases/objetos y 29.052 nombres.
- Se inspeccionaron los datos serializados de 9.552 paquetes de clases seleccionadas, incluidas cabeceras de audio, mapas, tablas, widgets, enums, SpriteStudio y animación; 0 errores en esta selección. Quince texturas de cinemática superiores al límite de 16 MiB se dejaron como pendientes visuales. Los demás recursos no seleccionados se clasificaron por clase y ruta, no se interpretaron todos sus datos binarios.
- El sondeo de FString detectó 10.099 ocurrencias candidatas en 408 archivos (7.164 con caracteres japoneses). **No es un conteo de textos traducibles únicos**: contiene duplicados, nombres técnicos, grupos de animación, etiquetas de editor y datos no visibles. No se emplea como regla de sustitución.

| Contenedor | Rutas PAK | Rutas IoStore | Paquetes uasset/umap | Función principal observada |
|---|---:|---:|---:|---|
| global | — | 0 | 0 | ScriptObjects (1 chunk) |
| pakchunk0 | 1.521 | 515 | 412 | localización, configuración, AssetRegistry, fuentes, recursos base |
| pakchunk1 | 63 | 546 | 543 | tablas, guiones ADV, menús, combate, datos de jugabilidad |
| pakchunk2 | 0 | 1.926 | 1.259 | mapas, niveles, mallas y datos MiData |
| pakchunk2optional | 0 | 9 | 0 | texturas .uptnl de mapa |
| pakchunk3 | 0 | 525 | 521 | personajes, retratos, animaciones, SpriteStudio |
| pakchunk4 | 0 | 9.036 | 4.529 | sonidos y algunos recursos UI |
| pakchunk5 | 0 | 8.290 | 4.145 | voces |
| pakchunk6 | 0 | 1.156 | 1.033 | efectos |
| **Total** | **1.584** | **22.003** | **12.442** | |

## 2. Fuentes textuales confirmadas

### A. LocRes de la UI: paquete 0 PAK

Dice/Content/Localization/Game/en/Game.locres y ja/Game.locres, ambos v3. 349 identidades namespace/key por idioma, 349 source hashes iguales, 214 cadenas de tabla únicas EN / 212 JA. Separación:

| Namespace | Claves | Origen verificado |
|---|---:|---|
| vacío | 161 | Dice/Content/data/ui/KeyNaviDataAsset.uasset (GUID de cada clave localizado en export KeyNaviAsset) |
| UIString | 136 | UIString.uasset |
| BattleString | 46 | BattleString.uasset |
| DLCString | 6 | DLCString.uasset |

Tres exports StringTable se decodificaron como pares de FString: los 188 pares coinciden con las claves y cadenas japonesas de LocRes. Por tanto, no sumar 188 a las 349. Game.locmeta y AssetRegistry.bin se localizaron; este último se leyó por completo (1.933.334 bytes). Hay 8 catálogos genéricos adicionales (Engine y subsistemas de red). No se traduce indiscriminadamente contenido de editor/engine.

### B. Guiones, historia, eventos y localizaciones: paquete 1 PAK

Dice/Content/data/adv/Scenario/: 20 archivos .sc y 39 .tab. Se leyeron los 63 archivos PAK (incluyendo cuatro TAB de títulos y ubicaciones).

- .sc: UTF-8 con/sin BOM, 20 guiones, 11.764 comandos de línea detectados, 4.662 llamadas #TextSet. No modificar instrucciones, saltos, sonido, IDs, condiciones, imágenes.
- .tab de escenario: UTF-16LE con BOM, separador TAB; CRLF puede pertenecer a un mensaje. Los 4.662 registros JA no vacíos coinciden individualmente por archivo con llamadas TextSet; 4.509 EN coinciden con los correspondientes JA. battle.tab es un archivo vacío con BOM, lo mismo que battle_en.tab.
- scenario01–17: pares JA/EN. battle_ev_10101: un mensaje por idioma. **scenario18.tab: 153 mensajes JA sin scenario18_en.tab** en el inventario. Su accesibilidad desde la partida y el fallback deben comprobarse, no inventar un archivo activo sin validar lógica.
- Ejemplo de metadatos de control: #N(...) identifica hablante y #V(...) voz. Conservar completos y sin traducir. El texto visible se procesa por registro; no por línea física.
- chaptertitle.tab y chaptertitle_en.tab: UTF-8, 51 comas en cada uno; JA 17 líneas de cuatro columnas; EN 18 líneas físicas (16 de cuatro columnas, una de tres, una de dos), sin comillas. Hay que validar el parser del juego antes de reorganizar delimitadores: no aplicar CSV genérico ni dividir por línea ciegamente.
- location.tab y location_en.tab: UTF-8 sin/con BOM respectivamente, 50 líneas por idioma.

| Escena | TextSet/JA | EN |
|---|---:|---:|
| battle | 0 | 0 |
| battle_ev_10101 | 1 | 1 |
| scenario01 | 405 | 405 |
| scenario02 | 496 | 496 |
| scenario03 | 381 | 381 |
| scenario04 | 331 | 331 |
| scenario05 | 268 | 268 |
| scenario06 | 342 | 342 |
| scenario07 | 251 | 251 |
| scenario08 | 276 | 276 |
| scenario09 | 273 | 273 |
| scenario10 | 406 | 406 |
| scenario11 | 215 | 215 |
| scenario12 | 187 | 187 |
| scenario13 | 195 | 195 |
| scenario14 | 141 | 141 |
| scenario15 | 98 | 98 |
| scenario16 | 109 | 109 |
| scenario17 | 134 | 134 |
| scenario18 | 153 | Sin par |
| **Total** | **4.662** | **4.509** |

### C. Jugabilidad: paquete 1 IoStore (no basta con PAK)

301 paquetes en Dice/Content/data/ examinados como datos, 266 exports DataTable. Clases de filas verificadas en AssetRegistry (BattleBase_TableRow, GuideData_TableRow, WeaponData_TableRow, InitialUnitData_TableRow, etc.). Los paquetes son cocinados con propiedades no versionadas; para modificar campos con seguridad se necesita esquema de propiedades/USMAP compatible o acceso nativo tipado. No se debe buscar y sobrescribir bytes al azar.

| Directorio | Paquetes | DataTable | Ejemplos de recursos |
|---|---:|---:|---|
| unit | 145 | 138 | InitialUnitData(_en), InitialUnitDataAsset(_en), growth, detail |
| stage | 90 | 89 | StageDatatAsset, stage_* |
| item | 18 | 16 | WeaponDataList(_en), ArmorDataList(_en), ShieldDataList(_en), AccessoryDataList(_en), GoodsDataList(_en), MaterialDataList(_en), GimmickDataList(_en), ItemDataListAsset(_en), GoodsShopDataList, WorkShopDataList |
| skill | 12 | 6 | SkillDataList(_en), SkillDataAsset(_en), PassiveSkillList(_en), PassiveSkillAsset(_en) |
| battle | 10 | 5 | BattleBaseList(_en), BattleBaseAsset(_en), BattleVictoryTermsList(_en), BattleQuestTermsList |
| sound | 8 | 7 | referencias/IDs de audio |
| ui | 8 | 0 | tres StringTable, KeyNaviDataAsset, galería y configuración de capas |
| dice | 4 | 2 | DiceData(_en), DiceDataAsset(_en) |
| guide | 4 | 2 | GuideDataList(_en), GuideDataAsset(_en) |
| effect | 2 | 1 | datos de efectos |

22 recursos data/* con sufijo _en y sus pares sin sufijo, incluyendo representaciones paralelas DataTable/DataAsset; no se sabe aún cuáles carga cada pantalla en cada fase. Se verificaron FString legibles en ambos tipos; guías y BattleBase ingleses todavía contienen registros candidatos japoneses (pueden ser datos técnicos o texto visible). Registrar y resolver por esquema, identidad/ID de fila y ruta de uso. Los 89 stage tables no arrojaron FString elegibles con el sondeo; pueden emplear IDs o referencias a otras tablas, por lo que no se descartan.

### D. Widgets, Blueprints, notificaciones, NPC y combate

144 paquetes con WidgetBlueprintGeneratedClass, 325 exports TextBlock en 93 paquetes, 21 paquetes con BlueprintGeneratedClass, 55 con UserDefinedEnum. 105 archivos en ui/BP, 4 en scripting. Clases y recursos observados:

- WBP_ScenarioDebug, BP_ScenarioController, BP_RyohInterpreter, BP_ScriptManager (flujo de escena).
- WBP_QuestMenu, WBP_ItemShopMenu, WBP_DetailStatus, WBP_SimpleStatus, WBP_SkillList2, WBP_ItemPartsSkillList, WBP_PartsErrorDialog, WBP_PartsCampMessage.
- WBP_ItemPartsTitleMenu, WBP_ItemPartsSelectDifficulty, WBP_ItemPartsText, WBP_ItemPartsOptionMenu, WBP_ItemPartsCharacterEquipMenu.
- W_BattleCommandBP, W_BattleDecisionDialogBP, W_BattleEndCardBP, W_BattleDetailStatusBP, W_BattleActionNameBP.
- 25 recursos MiData de mapa. 42 mapas/niveles totales. Sondeo de campos serializados, no prueba de comportamiento de NPC.

La presencia de clase/activo identifica un punto de auditoría, **no demuestra que cada campo sea texto mostrado**. Para llegar a menús dinámicos, pop-ups, objetivos, NPC, inventario, estatus, daño/atributos y selección de acciones debe comprobarse la llamada de presentación y la fuente real.

### E. Recursos gráficos, voz y fuentes

Seis recursos de variante _en fuera de data/: cuatro proyectos Ss6Project de título/finalización, y dos Texture2D de aviso/logotipo. Inspeccionar visualmente estas variantes y otros sprites de UI antes de decidir si hay texto dibujado. No modificar marcas, arte ni audio indiscriminadamente. Los 8.650 exports SoundWave no devolvieron FString elegibles en la selección de metadatos; verificar subtítulos en los guiones y posibles presentaciones dinámicas. No se realizó OCR, render de texturas, ni captura de partida.

Se leyeron temporalmente las tres fuentes .ufont del juego (FOT-MODEMINASTD-B, FOT-TsukuBMinPr6N-M, FOT-UDKakugo_SmallPr6-M): el mapa de caracteres de las tres cubre áéíóú ÁÉÍÓÚ ñÑ üÜ ¿¡. Esto permite probar español preservando la fuente, no demuestra que todos los tamaños de cuadro o materiales de render sean correctos.

## 3. Plan de integración del motor 22

Nombre propuesto: Unreal IA.exe; perfil interno Unreal 5.2 / Dice, con familias separadas para UE4/UE5. No generalizar versión ni layout a todo Unreal.

1. Detectar UE por firmas de ejecutable y contenedores, versión, arquitectura, flags y perfiles. Inventario no invasivo, conservar originales, no tocar saves/credenciales.
2. Crear adaptador de catálogo y TAB con memoria por identidad (huella juego + fuente + namespace/key o guion/registro). Usar OPUS local EN/JA->ES, el mismo sistema del servidor. No agregar servicios por API ni descargas requeridas al usuario. El decodificador Oodle usado en laboratorio es externo y no se incluye: revisar compatibilidad/licencia de una implementación integrable. Todo paquete nuevo debe superar validación de tamaños, hashes y restauración.
3. Probar en entorno autorizado de Windows una capa de recursos prioritaria/reversible para PAK y LocRes. Un overlay PAK solo es candidato; verificar montaje efectivo, idioma activo, texto visible, conservación de tags y navegación. No asumir que un archivo suelto tiene prioridad. Evitar duplicar .ucas y multimedia.
4. Para DataTables/DataAssets, obtener esquemas tipados compatibles o adaptador nativo validado. No parchear longitudes a ciegas. Probar un objeto, una habilidad, un objetivo, una guía, un personaje, un mensaje de batalla, y observar ambos recursos paralelos.
5. Traducción durante partida: anticipar las escenas próximas y priorizar el recurso activo. Probar un punto autorizado de presentación FText/FString/UMG que cubra textos generados o cargados tarde. UE4SS/FModel/CUE4Parse/retoc son referencias de investigación; no se instalan por defecto. Una capa estática no demuestra actualización en caliente de un recurso ya cargado. Si falla el adaptador, el diagnóstico debe distinguir pendiente de runtime de fallo de OPUS.
6. Indicador morado "IA Traductora | UNREAL | F10", esquina superior derecha, sin capturar clics ni activar ventana externa. Panel con repositorios por tipo, claves únicas, pendientes, rechazos por causa, resultados de montaje, sustituciones nativas, máscaras de control, fuentes, recursos no clasificados. Carpeta local Fallos con JSON por recurso y causa; sin enviar contenido del juego al servidor público. Identificador de instalación dedicado y reversión atómica.
7. Solo después de verificar instalación y partida, registrar motor 22 dentro del instalador compartido de 21 motores (mantener tres columnas y demás posiciones). Objetivo de arranque <=15 s, no prometerlo hasta medir. Testear primera aparición al abrir por vez inicial, menús, NPC/eventos, opciones, tienda, notificaciones, batalla, guías, interrupciones y restauración.
8. Puerta de aceptación: textos realmente visibles, memoria reutilizada y F10 verificado, no cierres ni reinicio obligatorio para nuevos textos cuando se afirma traducción live. Si no se puede interpretar un campo o imagen, reportarlo con ubicación y causa; no fingir 100%.

## 4. Código y pruebas

- `container_index.py`: índices PAK v11 e IoStore v5, comprobación de hash de índices PAK, tamaños y directorios. Callback explícito de decodificación (sin binarios o descargas). CLI: `python container_index.py <directorio-de-paks>`. Perfil limitado a los encabezados concretos validados, no pretende ser un extractor universal.
- `zen_profile.py`: lectura de nombres, ScriptObjects y export maps; censo de clases. No deserializa propiedades no versionadas ni escribe .uasset.
- `catalogs.py`: lectura/escritura en memoria de LocRes v1–3 conservando claves y hashes; codificación de reemplazos en español; lectura/escritura de TAB UTF-16LE con validación de separadores y controles.
- `python -m unittest -v`: seis casos sintéticos (integridad, corrupción de índice, bounds, hashes, controles, UTF-16).
- Validación privada real adicional: 17 índices/23.587 rutas; 12.442 cabeceras, 50.812 exports sin errores; 10/10 LocRes roundtrip semántico conservando claves/source hashes (prueba adicional de sustitución sintética en ambos catálogos del juego, sin modificar originales); 39/39 TAB de escenario roundtrip exacto byte por byte; lectura de 63 recursos PAK de escenario y de 301 recursos data/*.uasset. Estas pruebas son de formato, **no prueba de montaje ni juego funcional**.

## Referencias públicas (no contienen los datos del laboratorio)

- Steam: https://store.steampowered.com/app/2456410/
- SteamDB: https://steamdb.info/depot/2456411/
- Epic: https://dev.epicgames.com/documentation/en-us/unreal-engine/text-localization-in-unreal-engine
- Epic FText: https://dev.epicgames.com/documentation/en-us/unreal-engine/ftext-in-unreal-engine
- CUE4Parse: https://github.com/FabianFG/CUE4Parse
- FModel: https://github.com/4sval/FModel
- retoc: https://github.com/trumank/retoc
- repak: https://github.com/trumank/repak

Los paquetes del juego fueron analizados exclusivamente en la copia privada aportada. No se adjunta material del juego al repositorio.
