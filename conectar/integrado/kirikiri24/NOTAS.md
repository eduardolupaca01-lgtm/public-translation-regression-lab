# KIRIKIRI V0.7 de prueba

- Las diez imágenes de decisiones verificadas se preparan en segundo plano antes del OCR. Se valida el nombre, el tamaño y la huella de todos los píxeles. Las demás imágenes siguen la ruta de reconocimiento habitual.
- Cada decisión conserva los tres estados y el canal alfa. KAG carga la imagen temporal en la capa del botón existente. El destino, los comandos y las referencias de guardado siguen apuntando a los originales.
- El panel de diagnóstico usa una capa propia de KAG cuando la ventana ocupa el monitor o se activa la compatibilidad japonesa. La capa deja pasar el ratón y no toma el foco. Windows sigue leyendo F10 y vuelve a mostrar el panel externo si pierde la confirmación del motor.
- Los contadores de perfil miden imágenes preparadas, los de aplicación cuentan cargas en las capas. F9 controla el OCR y F8 cambia su idioma.
- Se conservan la ruta de opciones dibujadas mediante texto, el arranque del original y la memoria por juego. Se admite actualizar la instalación verificada de V0.6.
- Las pruebas públicas usan recursos neutros. Los juegos y las partidas no se distribuyen.
