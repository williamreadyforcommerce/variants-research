# Registro de pruebas de Apollo

## Ensayo de las reglas v1.9 · 0.2.16

Las dos muestras se evaluaron en una copia, con las páginas guardadas y sin red. Los 5 productos no encontrados quedan en `No Change` con su nota. GRP Tube es el único grupo que necesita la revisión de la IA. Con respuestas simuladas se probaron ambos resultados: conservar el grupo y pasar sus dos variantes a single. En los dos casos no se pierde ni duplica ningún SKU. La respuesta real de Codex sigue sin probar.

## Segunda muestra real y reglas v1.8 · 0.2.15

La segunda muestra visitó 32 páginas en 4 min 9 s, sin caché previa, bloqueos ni cuota. Las dos muestras se volvieron a evaluar en una copia, con las páginas ya descargadas y sin red: de 24 productos, 9 tienen variantes demostradas, 9 tienen ficha sin opciones, 5 no se encontraron y 1 tiene fichas separadas. Los 251 restantes del archivo, descontados los singles que se reúnen en esas familias, figuran como «Aún no investigado». No se pierde ni duplica ningún SKU.

## Ensayo de las reglas v1.7 · 0.2.14

Los 12 productos de la muestra se ensayaron sobre una copia, con las páginas guardadas y sin red ni Codex. Siete productos quedaron con variantes demostradas, incluido Hatch Trim kit con 29, y cinco sin resolver. Las 11 variantes de Circuit Breaker y ANL Fuse que ya existían se actualizan en su fila; no hay ningún Delete con alta en el mismo parent, ni SKU perdidos o duplicados. Cinco grupos creados desde un single toman el nombre oficial. La revisión de nombres de opción se probó con respuestas ficticias: la propuesta real de Codex sigue sin probar.

## Primera muestra real de Lewmar 0.2.13 · 15 de diciembre de 2026

La muestra de 12 productos se ejecutó sin IA en 3 min 23 s con 27 visitas y sin bloqueos. Seis productos quedaron con variantes demostradas y seis sin resolver. Una lectura independiente de las páginas guardadas confirmó las 50 variantes propuestas, con sus referencias y opciones. Las 36 variantes marcadas Delete tienen su alta con el mismo SKU, referencia y código de barras; no se pierde ni se duplica ningún SKU. Diez variantes nuevas no tienen SKU. Sin resolver: cuatro fichas sin selector de opciones, una familia de 29 variantes rechazada por el valor `20 LP/MP` y una referencia sin resultados en el buscador oficial. Falta la revisión manual.

## Optimización del código 0.2.10 · 15 de diciembre de 2026

La suite pasó 139 pruebas locales y Ruff no informó errores. Se comparó la versión anterior con la nueva sobre 6.000 catálogos ficticios generados al azar: inventario, plan, invariantes, decisiones de revisión y agrupación de evidencias dieron el mismo resultado, incluidos los mensajes de error. El estado del portal, sus 18 acciones y los comandos que generan también coinciden con el proyecto real. La propuesta de Lewmar es idéntica byte por byte y la muestra fija conserva sus 12 Slugs. Se comprobaron el lanzador npm y la demostración de 15 productos. No se ejecutaron consultas reales a Codex ni a sitios web.

## Reorganización del proyecto 0.2.9 · 15 de diciembre de 2026

La suite pasó 138 pruebas locales y Ruff no informó errores. Tras mover el código al paquete y ordenar `runs/`, se regeneró la propuesta de Lewmar sin IA ni visitas: el CSV es idéntico byte por byte al de la 0.2.8, la muestra fija conserva los mismos 12 Slugs y el Status sigue en 2 researched y 298 pending. El archivo original no cambió. También se comprobaron `npm run variants-research -- --status` y la demostración de 15 productos. No se ejecutó la investigación real de la muestra.

## Status, medición y revisión guiada 0.2.8 · 15 de diciembre de 2026

La suite completa pasó 137 pruebas locales, sin llamadas a la IA real. Se añadieron 14 pruebas de auditoría y cinco de medición. Cubren ignorar Status/Action recibidos como prueba de validación, diferenciar researched de validated, registrar responsable/huella/fecha, impedir validación sin evidencia, rechazar un traslado como unidad restaurando donante y destino, reabrir casos, invalidar revisiones ante evidencia modificada o eliminada, conservar el alcance seleccionado, exigir motivo de rechazo, flujo guiado local, guardas CLI y persistencia tras interrupción. Las mediciones prueban acumulación de operaciones hijas sin duplicación, solicitud CLI sin guardar prompts, fallos/interrupciones, visitas/bloqueos/429 y consulta por archivo.

Se regeneró y consultó el primer caso real del Excel de Lewmar utilizando evidencia persistida: Status del programa = 2 productos de origen researched y 298 pending; ninguno validated. Los dos singles relacionados se muestran como un caso indivisible, con URL, hechos, filas de origen y propuesta. No se registró ninguna aceptación o rechazo manual de datos reales. El original continúa idéntico byte por byte; Excel y CSV propuestos tienen valores iguales, respetan el parent Re-Create y conservan los identificadores en la primera hija New Product.

La corrida medida completó la reconstrucción con una referencia reutilizada, cero solicitudes nuevas de IA y cero visitas nuevas; el registro conserva la duración observada. La muestra fija se preparó de nuevo bajo reglas v1.6: 12 productos (10 singles y 2 parents, 21 referencias existentes), declarados sin investigar ni optimizar por el responsable. No hubo ejecución externa del piloto en esta validación. No se pide Data Optimized ni se toma un Status del archivo como avance.

Quedan pendientes ejecutar la muestra real con mediciones y revisar el 100 % de sus casos, corregir las causas de errores/omisiones, auditar un traslado real entre parents y validar contrato PIM y asignación de SKU antes del lote completo. Las pruebas de validación/rechazo son sintéticas; no acreditan aprobación del catálogo real. Las métricas cuentan operaciones observadas y no estiman tokens ni saldo de la suscripción.

## Conversión single → parent y muestra técnica fija 0.2.7 · 15 de diciembre de 2026

La suite completa pasó 118 pruebas locales, sin llamadas a la IA real.

La regla v1.5 conserva la fila del single convertido como parent Re-Create, sin fila Delete adicional ni parent New Product debajo. SKU, número de parte, código de barras y retail pasan a una primera hija New Product inmediatamente después. Se conservan Slug, Title, Brands y campos de parent. El validador verifica evidencia, correspondencia, orden y conservación exacta de los datos core; esta es la única excepción a la inmutabilidad de datos de las filas originales. Otros singles absorbidos y variantes trasladadas siguen conservando Delete en su origen.

Se regeneró la propuesta del Excel de Lewmar: 395 filas, con un parent Re-Create en la primera fila y sus dos hijas New Product debajo («3 Button» y «5 Button»). El otro single de la referencia 68001006 conserva Delete en su fila original; 391 filas siguen con Action vacía. Se verificaron la igualdad de valores entre CSV y Excel, el traslado de identificadores a la primera hija, el antes completo en cambios.json y la copia original idéntica al archivo de files/. No hubo consultas externas nuevas para esta reconstrucción.

Se implementaron preparación y ejecución/reanudación de muestra técnica fija de 10–20 productos del export mixto. Las pruebas nuevas cubren selección estable con singles/parents, límites y duplicados, rechazo de cambios de fuente/selección, reconstrucción de todas las propuestas de la muestra, interrupción y reanudación sin repetir productos terminados, CLI sin IA durante preparación y acciones del portal con bloqueo de ejecución externa en modo local. También se probó que la primera hija corresponde al single convertido aunque otro single de la misma familia aparezca antes en el archivo y que alterar su SKU incumple el validador.

La muestra real de Lewmar quedó preparada con 12 productos de origen (10 singles y 2 parents, 21 referencias existentes), sin ejecutar su investigación externa. La elegibilidad de negocio, auditoría manual del 100 % y aceptación del contrato PIM siguen pendientes. La ejecución completa de la muestra se probó con informes ficticios y sin llamadas a la IA real.

## Contrato Action y selección exacta 0.2.6 · 15 de diciembre de 2026

La suite pasó 109 pruebas locales. Se incorporaron 18 pruebas nuevas de Action y se adaptaron los contratos anteriores al nuevo formato. Cubren creación de la columna, valores permitidos y posición existente, conversión con fila Delete intacta, títulos de nuevas variantes conforme al sample, No Change con evidencia, traslado entre parents, Re-Create del donante con hijas y Delete del parent vacío, separación, configuración única explícita, selección exacta del primer producto, resultado independiente de los pendientes globales, copia Excel, reintento/revalidación explícitos y rechazo determinista de mutaciones originales, borrados sin destino y Re-Create en un single. Los traslados entre parents se validan con evidencia sintética.

Se procesó el primer producto del Excel real de Lewmar con `--investigate-export --product-number 1`, reutilizando el informe confirmado existente y sin nuevas consultas externas. El proceso devolvió código 0 y estado completed aunque el catálogo conserva 298 productos pendientes. La salida tiene 396 filas: las 393 originales, dos de ellas marcadas Delete, más tres filas New Product (parent y dos hijas). Las otras 391 filas llevan Action vacía porque su investigación sigue pendiente. Los títulos de las nuevas hijas son «3 Button» y «5 Button» y mantienen los SKU y códigos de barras de las filas originales.

Se verificó que cada una de las 393 filas originales aparece exactamente una vez y que ninguna celda distinta de Action cambió. La copia original.xlsx coincide byte por byte con el archivo de files/. El CSV y el Excel propuestos se volvieron a leer y sus valores coinciden, incluidos identificadores con ceros iniciales. No se ejecutaron operaciones sobre el PIM. Quedan pendientes la auditoría de un traslado real entre parents, el contrato de importación y la muestra fija del piloto.

## Export mixto y conservación 0.2.5 · 15 de diciembre de 2026

`npm test` pasó las 91 pruebas locales. Se añadieron 18 casos del flujo mixto y uno del portal: CSV con separador alternativo y texto multilínea, conservación de ceros/NA, conversión de single, ampliación/corrección con valores anteriores, separación de parent con cobertura completa de evidencia, unión de singles existentes, columnas adicionales y sus roles, huérfanos, duplicados, referencias entre marcas, informes contradictorios, colisiones entre propuestas y reversión de uniones, invalidación por cambios, inspección sin IA, ensayo de investigación sin exportación y reanudación sin repetir llamadas en revisión o interrumpidas. Los casos de separación usan evidencia ficticia; no certifican todavía una separación real.

Se inspeccionó el CSV completo de Lewmar: 393 filas, 300 productos por Slug, 276 singles, 24 parents y 93 hijas. Las 300 agrupaciones pasan la elegibilidad técnica del lector; esto no acredita su estado de optimización ni la validación de sus datos comerciales. El archivo no contiene un campo explícito de optimización.

La reconstrucción local reutilizó el informe confirmado de las referencias 68001005 y 68001006, presentes como singles separados en el export completo. Propuso un parent común con las dos hijas existentes, conservando sus títulos, SKU y códigos de barras. La propuesta contiene 394 filas y 299 Slugs; los otros 298 productos quedan intactos para revisión/investigación. Se compararon las 369 combinaciones originales de SKU, número de parte y código de barras con la salida: conjuntos idénticos. Todas las 393 filas de origen tienen destino registrado en cambios.json. La huella SHA-256 del CSV recibido sigue siendo `1bda8598cec21b916e2aed42466589dd9c93a49b066792afc8d0f9b8a0208a00`.

Se verificaron el comando `--reconcile-export`, el inventario del portal y las nuevas acciones. Esta validación no hizo consultas externas nuevas. El archivo es una propuesta completa con filas aún no investigadas, no un archivo final de variantes aprobadas. La separación real de un parent, la revisión de Slugs provisionales, la repetición explícita de casos en revisión y la muestra fija del piloto siguen pendientes.

## Portal de terminal 0.2.4 · 15 de diciembre de 2026

`npm test` pasó las 72 pruebas locales (61 del motor y 11 del portal). Las nuevas pruebas cubren inventario de XLSX/CSV, familias con evidencia guardada, incompatibilidades de estructura, archivos dañados, lectura de SQLite sin cambios, perfil fijo del piloto, rechazo de acciones ajenas al esquema, argumentos sin shell, bloqueo de consultas externas en modo local, persistencia del contexto, exclusión de claves API y bloqueo de dos portales simultáneos. Las pruebas automáticas no consultan la IA real.

Se verificaron `npm run variants-research -- --status` y el menú con `--offline`. El panel reconoció los dos archivos de `files/`, vinculó las dos referencias de Lewmar con el informe confirmado e indicó el ajuste estructural pendiente para exportarlo. Reconoció también que Vimar ya contiene opciones y no es elegible para el lector de un single. Los SQLite antiguos sin tabla de validación de marca se muestran con sus contadores y sin afirmar una aprobación inexistente.

Por separado, se comprobó `login status` con la sesión ChatGPT local y se realizó una única consulta ficticia del nuevo intérprete, sin datos reales: «Quiero ver los pendientes del roadmap». Codex respondió con `action_id=roadmap` y un mensaje en español conforme al esquema. Esta comprobación consumió una consulta de la sesión. No se ejecutaron investigaciones reales nuevas ni importaciones al PIM. La aceptación conversacional con archivos reales y la preparación del piloto siguen pendientes.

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
