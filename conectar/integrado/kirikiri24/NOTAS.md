# KIRIKIRI V0.7 de prueba

- El motor prepara en segundo plano diez imágenes de decisiones y cuarenta controles de menús, navegación y confirmación de dos ediciones. Valida el nombre, el tamaño y la huella de los píxeles antes de aplicar cada traducción.
- Se conservan los tres estados de cada decisión, su canal alfa, el destino y los comandos. Los títulos transparentes redibujados se limitan a zonas de clic rectangulares. Solo se sustituye la imagen temporal de la capa viva. Los datos de guardado conservan las referencias originales.
- Los títulos literales mostrados con ch dentro de un enlace se envían a OPUS con prioridad. Las expresiones, las acciones y los comentarios quedan fuera. Cada lectura adicional por OCR usa un archivo temporal independiente.
- El panel usa una capa de KAG cuando la ventana ocupa el monitor o se activa la compatibilidad japonesa. La capa deja pasar el ratón y conserva el foco del juego. Windows sigue leyendo F10 y recupera el panel si deja de recibir la confirmación del motor.
- En F10, Perfil y Menú cuentan las imágenes preparadas. Gráficos cuenta aplicaciones en las capas, incluidas las copias para transiciones. F9 controla el OCR y F8 cambia su idioma.
- Se conserva la ruta de opciones de texto dibujadas con drawText. Se admite actualizar la instalación verificada de V0.6 y conservar la memoria por juego.
- Las pruebas públicas usan recursos neutros. Los juegos y las partidas no se distribuyen.
