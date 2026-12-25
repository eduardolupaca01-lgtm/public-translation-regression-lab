# R18 experimental, servidor de 22 motores

Partiendo de la compilación Unreal V0.4 confirmada, esta integración añade dos perfiles (no un motor adicional). Conserva la totalidad de los miembros anteriores del paquete, los ejecutables embebidos, los dos modelos OPUS y las rutas de restauración. Los adaptadores previos siguen disponibles.

- OVERLORD: lector UnityFS LZ4 y SerializedFile v21 con comprobación de TypeTree. Las tablas de español, inglés y japonés se asocian por clave. Se conserva el español válido y se usan las fuentes alternativas solo para huecos. Captura de GetValue/GetText y SetText antes de la animación. No modifica los bundles.
- Danganronpa S: descodificación DAT mediante el método propio del juego (no se distribuyen claves), selección de US/JP mediante cabeceras, lector TP/SPC/LZSS/STXT, precarga acotada, sustitución de catálogos devueltos por el sistema de archivos, captura común de texto, y respaldo de malla solo con igual longitud. No modifica recursos originales ni altera los datos durante la creación de la caché nativa; si el juego lee directamente desde un componente nativo fuera de las interfaces observadas, esa ruta queda por probar.
- El arranque conserva la inicialización, verificación y caché del juego. Se activa solamente SkipTitleMovie cuando el perfil y el campo se comprueban; se registran etapas de carga sin afirmar una reducción medida.
- HUD diagnóstico acoplado a la ventana activa, no una superposición de traducción. F10 abre el panel y registra contadores. Modo ventana/borderless; pantalla exclusiva necesita validación real.
- Se limita el inventario anticipado a 3200 fuentes únicas por sesión para reservar capacidad del puente para la partida. Los cuadros complejos, etiquetas de control y geometría no verificada no se reescriben a ciegas.
- Las pruebas sintéticas y la auditoría de paquete no equivalen a aceptación en una partida real. Los dos juegos son casos experimentales.
