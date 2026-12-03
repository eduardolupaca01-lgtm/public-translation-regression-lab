# Unity RA02 — inventario y lectores independientes

Base: RA01 33cab441666442ad0412991b21d6577dfc7ca363, PR #41. No se incorpora ningún código de la implementación anterior de Unity. OPUS, los otros motores y sus paquetes no se modifican.

## Qué se incorpora
- Lectura sin escritura de la carpeta asociada al EXE, únicamente tras detectar un perfil candidato RA01.
- CSV de localización con Key/Id y columnas explícitas EN/JA/ES; claves, IDs, comentarios y traducciones españolas existentes se conservan. No se escribe el CSV. Identidades duplicadas o columnas ambiguas invalidan el recurso entero.
- Diccionarios JSON de idioma explícito en carpetas locales/localization/etc., contexto JSON Pointer, rechazo de claves duplicadas; UXML de Unity UI Toolkit con campos de presentación definidos, sin entradas editables ni bindings; TXT de carpetas de diálogo como candidatos. UTF-8 y UTF-16 con BOM, validación estricta.
- UnityFS estándar formatos 6–8: cabecera big endian, tabla de bloques y directorio, metadatos al inicio o final; datos sin compresión, LZ4 y LZ4HC con decodificación de tamaño exacto, límites y comprobación de rangos. Se leen en memoria únicamente nodos de texto explícitos, nunca se extrae una ruta a disco. Se reconocen cabeceras SerializedFile 9–22 y entradas CAB como pendientes de lector de objetos; no se presenta un CAB inventariado como diálogo extraído. Catálogos Addressables se contabilizan sin tratar sus IDs como textos.
- Cada candidato lleva ubicación, contexto, idioma explícito o indeterminado, original, traducción española existente si consta y SHA-256 del recurso leído. El estado copiable muestra solo contadores, nunca el contenido de textos ni rutas absolutas.
- Los archivos originales no se modifican. Se excluyen las carpetas de guardados/logs/cache y las rutas enlazadas detectadas. Presupuestos visibles: 30 s de diagnóstico UI, 100.000 archivos y candidatos, 128 MiB de lecturas contabilizadas de texto/bloques/metadatos; 4 MiB por texto y 16 MiB por bloque o tabla. Un presupuesto agotado, formato desconocido, lector pendiente o error produce inventario parcial, no éxito completo. No es el presupuesto de 25 s del futuro inicio del juego.
- Los botones de instalación y restauración permanecen deshabilitados hasta disponer de adaptadores y manifiestos verificados.

## Límites
No se analizan aún objetos TextAsset, MonoBehaviour, StringTable serializados ni superficies dinámicas. No se soportan LZMA, UnityWeb, UnityRaw, variantes de padding/encriptación, paquetes remotos o protegidos ni formatos personalizados desconocidos. El lector no certifica versiones de Unity reales. No se aplica ninguna traducción. La identificación de un candidato no implica que la cadena sea visible o elegible. Para textos sin idioma explícito solo se marca japonés cuando se observa kana; el resto queda indeterminado. No se elige un idioma por defecto ni se manda contenido a un servicio. La referencia de hash de un miembro corresponde a sus bytes, no al archivo contenedor.

## Referencias públicas
- Unity AssetBundle file format: https://docs.unity.com/en-us/engine/6000.3/manual/assets-and-media/assets-managing-runtime/assetbundles-section/creating/file-format
- UnityDataTools (referencia de laboratorio, no dependencia): https://github.com/Unity-Technologies/UnityDataTools/blob/main/Documentation/assetbundle-format.md
- Formato UnityFS: https://wiki.xentax.spektr.name/index.php/Unity_Unity3d_UnityFS
- Unity StreamingAssets: https://docs.unity3d.com/es/2021.1/Manual/StreamingAssets.html
- Unity Localization Key/Id y columnas de idioma: https://docs.unity3d.com/ja/Packages/com.unity.localization%401.4/api/UnityEditor.Localization.Plugins.CSV.Columns.html

## Pruebas
Archivos sintéticos, tablas CSV/JSON/UXML, UTF-16, cabeceras serialized, paquetes UnityFS con variantes 6–8 / LZ4 / no compresión y posición de tabla, corrupción, rutas virtuales inseguras, catálogo y cancelación. CI ejecuta RA01 y RA02 en Ubuntu y Windows, contratos de navegación y compilación del bootstrap. No es prueba del juego real ni paquete final.
