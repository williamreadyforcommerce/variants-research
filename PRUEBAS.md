# Registro de pruebas de Apollo

## Validación del 15 de diciembre de 2026

La suite local pasó 61 pruebas con `python -m unittest discover -s tests`. Cubre la pausa persistente por servidor, los destinos permitidos, la correspondencia entre opciones y referencias, la conversión de single a parent, la conservación de identificadores y la repetición de una exportación sin duplicados.

En el ensayo real de Lewmar, Playwright recibió 200 en el catálogo y la ficha de muestra. El buscador respondió 302, el destino devolvió 301 y la ficha final respondió 200. Las cinco visitas respetaron seis segundos de pausa entre cada respuesta y la siguiente solicitud. El registro inicial de bloqueo correspondía a una redirección que el lector había clasificado mal. El selector Magento confirmó las opciones «3 Button» y «5 Button» por referencia.

Con esa evidencia y el respaldo del single, pandas generó tres filas con el mismo Slug. El parent conservó el título y la marca. La hija de tres botones recibió el SKU y el código de barras originales. La hija nueva conservó su referencia con SKU y código de barras vacíos. En la muestra de Vimar se conservaron el parent y tres hijas. Al añadir una variante simulada dos veces, la familia creció solo una fila.

## Historial de la versión 0.2.2

Pasaron 48 pruebas locales, incluidas ocho nuevas de descubrimiento, caché, identidad ambigua, enlaces ajenos, destinos privados, fichas inventadas y ejecución sin dominio ni selectores manuales. La ruta de aprobación completa se validó con páginas ficticias.

En verificaciones públicas independientes, Codex propuso el dominio de LIFX y Playwright registró un bloqueo. Fellow quedó en revisión por homónimos. Para Adafruit se detectaron 83 enlaces de producto en la categoría y una ficha JSON-LD con nombre y SKU, sin modelo explícito. Ninguna de estas comprobaciones aprobó una marca para el lote ni usó un export del PIM.

## Pruebas anteriores del motor 0.2.1

**Alcance.** Ensayo técnico con entradas y páginas ficticias. Ningún producto real fue investigado. La muestra se diseñó para comprobar comportamientos concretos, por lo que sus proporciones no estiman la calidad de una marca.

## Contraste del CSV con los ejemplos

Se compararon las filas del archivo de salida con las tablas y declaraciones de las páginas HTML incluidas en el repositorio.

| SKU ficticio | Fuente y observación | Resultado esperado y observado |
| --- | --- | --- |
| 0001 | Catálogo, rojo/S y azul/M | Dos filas, 001-RS y 001-AM. Sin cruces adicionales |
| 0002, 0008 y 0012 | Catálogo, declaración expresa de configuración única | Tres productos sin variantes, cero filas |
| 0003 | El código parecido termina en X | Revisión por modelo ambiguo |
| 0004 | Ficha con desafío de acceso | Revisión sin eludir el bloqueo |
| 0005 | Colores y tallas en listas independientes | Revisión, cero combinaciones inferidas |
| 0006 | Una referencia con dos colores incompatibles | Revisión del producto completo |
| 0007 | La tabla repite una combinación | Dos filas únicas, 007-BS y 007-BL |
| 0009 | La fuente principal resulta insuficiente y se consulta el distribuidor ficticio | Dos filas, 009-NS y 009-NL |
| 0010 | Fichas independientes Black/S y White/L del modelo M-10. Se descarta M-100 | Dos filas, 010-NS y 010-WL |
| 0011 | La fila carece de talla | Revisión por evidencia incompleta |
| 0014 | Grupo directo con una opción y cuatro acabados | Cuatro filas, una por cada acabado |
| 0015 | Tabla con Color, Voltaje y Potencia | Dos filas con tres pares de opción y valor |
| 0016 | Dos filas requieren una cuarta opción | Grupo íntegro en revisión, cero filas |

**Balance.** 15 productos de la marca de prueba. Seis con variantes, tres con configuración única y seis por revisar. Doce filas directas y dos por modelo para un total de 14. Una fila de otra marca queda excluida al filtrar el archivo original.

## Comprobaciones ejecutadas

- Python 3.12 con pandas 3.0.1 y Playwright 1.66.0. La verificación de las dependencias no detectó conflictos.
- 40 pruebas automáticas. Los seis casos nuevos cubren perfil ausente, dominio incorrecto, identidad diferente, catálogo vacío, estructura no reconocible y recuperación tras un desafío. Se verificó que los fallos impiden consultar a la IA sobre productos, guardar SKU o emitir CSV.
- Chromium abrió un catálogo ficticio y dos muestras. Reconoció la tabla de acabados y la ficha individual JSON-LD con color y talla. La investigación reutilizó la ficha ya abierta y requirió seis lecturas adicionales y dieciséis decisiones simuladas. La segunda ejecución recuperó los 15 productos sin nuevas consultas.
- Interrupción mediante KeyboardInterrupt sobre la submuestra de 12 durante el noveno producto, después de guardar la decisión y antes de confirmar el producto. Ocho completados se recuperaron directamente. El noveno reutilizó las respuestas persistidas. El CSV reanudado fue idéntico byte por byte al de una corrida limpia. SQLite superó su comprobación de integridad.
- Se comprobó que modificar las instrucciones invalida las decisiones previas aunque se mantenga la misma etiqueta de versión. SQLite guarda la huella y la copia de las reglas aplicadas.
- En otra prueba, la sesión real de ChatGPT procesó dos productos ficticios con Playwright. Solicitó consultar el modelo M-10 y confirmó las dos fichas sin un grupo declarado. En M-15 confirmó únicamente las dos combinaciones de tres opciones. Se procesaron cinco páginas locales y tres decisiones reales, sin clave de API.
- El modo de piloto con perfil se probó con un CSV sintético de diez referencias, columnas configuradas, navegador y clasificador simulados.

La huella SHA-256 del CSV de prueba con 15 productos es `d59eaccf99311e27fd2c67451dc6a2753bf65a48fd3e6becfb2228d52cb61734`.

## Pendiente para el piloto

Seleccionar entre 10 y 20 productos elegibles del export completo. Acordar los SKU nuevos, clasificar los campos comerciales adicionales y validar el CSV frente a una plantilla aceptada por el PIM. Durante el piloto se medirán latencia y consumo y se contrastará cada familia con su fuente.
