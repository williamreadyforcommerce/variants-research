# Registro de validación de la versión 0.1.0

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
| 0010 | Catálogo, verde/S y verde/L | Dos filas, 010-VS y 010-VL |
| 0011 | La fila carece de talla | Revisión por evidencia incompleta |

**Balance.** 12 productos de la marca de prueba. Cuatro con variantes, tres con configuración única y cinco por revisar. Ocho filas en el CSV. Una fila de otra marca queda excluida al filtrar el archivo original.

## Comprobaciones ejecutadas

- Python 3.12 con pandas 3.0.1 y Playwright 1.66.0. La verificación de las dependencias no detectó conflictos.
- 15 pruebas automáticas, incluidas preservación de identificadores, límites, reintentos, redirección de decisiones no permitidas, conflictos, colisiones entre productos y rechazo de credenciales de API simuladas.
- Navegación real de Chromium en páginas ficticias interceptadas localmente. La corrida limpia requirió tres lecturas de páginas y doce decisiones simuladas. La segunda ejecución sobre el mismo estado recuperó los 12 productos sin nuevas consultas.
- Interrupción mediante KeyboardInterrupt durante el noveno producto, después de guardar la decisión y antes de confirmar el producto. Ocho completados se recuperaron directamente. El noveno reutilizó las respuestas persistidas. El CSV reanudado fue idéntico byte por byte al de una corrida limpia. SQLite superó su comprobación de integridad.
- Prueba de consola real con Codex CLI 0.170.0 y sesión de ChatGPT. Dos listas independientes dieron cero combinaciones. Una segunda prueba a través del adaptador Python confirmó exclusivamente dos pares explícitos. La clasificación automatizada de los 12 productos es simulada.

La huella SHA-256 del CSV de prueba con 12 productos es `4169f59c5610b8e946f6b23c458d45f893dd8fc259af592725b9ab923ca7128c`.

## Pendiente para el piloto

Confirmar el export local, el formato de importación, las reglas de SKU, una marca elegible y las fuentes permitidas. Adaptar el lector y la navegación. Medir latencia y consumo reales, contrastar manualmente cada producto, repetir la interrupción con el perfil real y validar el formato sin escribir en el PIM. El lote completo y las pruebas sobre sitios de fabricantes siguen pendientes.
