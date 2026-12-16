# Registro de pruebas de Apollo

## Tres opciones, SKU de destino y carpeta limpia · 0.2.26

La corrida real recorrió 170 productos en 70 min 24 s: 373 páginas, ningún bloqueo y 2 fallos de acceso. La IA hizo 6 consultas en segundo plano, unos 57 segundos en total.

Tras instalar la versión se trasladó el avance de los 300 productos. Las tres hojas coinciden en CSV y Excel: 717, 575 y 103 filas. De las 338 altas o correcciones de variantes en `resultados_completos`, todas coinciden con la evidencia guardada y tienen enlace. Las 72 variantes trasladadas toman el SKU de su parent de destino. No hay SKU repetidos, referencias perdidas ni códigos de barras cambiados, y el archivo original está intacto.

La unión de opciones se ensayó con las familias reales Low Profile Hatch (28 variantes) y V1 / V2 / V3 Series Kit (31), con respuestas simuladas de la IA. Falta comprobarla con respuestas reales. Al cambiar las reglas, la carpeta sustituida se aparta sola en `runs/archive/exports/`. Suite completa: 262 pruebas aprobadas y Ruff sin incidencias.

## Portal rediseñado y lote de 20 · 0.2.25

Todas las pantallas usan el mismo marco y se comprobaron con una copia de los datos reales. La línea de progreso se probó en una terminal de Windows sin dejar restos. El lote real de 20 productos terminó en 13 min 21 s: 71 páginas con 10 segundos de pausa, 1,3 segundos de media por página y ningún error nuevo de acceso. Suite completa: 245 pruebas aprobadas y Ruff sin incidencias.

## Entregas sin aprobación individual · 0.2.24

Por decisión del responsable, el inicio vuelve a tener dos opciones y los grupos que la IA confirma sin cambios pasan solos a `resultados_completos.csv`. Una separación propuesta por la IA sigue en `requieren_revision.csv` hasta decidirla escribiendo `revisar`. En una copia de los datos reales, GRP Tube pasó a completos: 264 filas completas y 25 de revisión, sin red ni IA. Suite completa: 236 pruebas aprobadas y Ruff sin incidencias.

## Navegador real y pausa de 10 segundos · 0.2.23

En la corrida del 15 de diciembre las páginas pasaron de tardar unos 2 segundos a entre 10 y 21 tras unas 35 visitas, y después llegaron los fallos: 3 esperas agotadas y 1 error del servidor. No hubo respuestas 403 ni 429 ni desafíos. Es compatible con un sitio saturado o que limita el ritmo; los datos no permiten distinguirlo.

Se comprobó con un servidor local que Chromium se abría, pero la petición salía de un cliente auxiliar de Playwright (`route.fetch`), con cabeceras distintas a las del navegador. Ahora la hace Chromium, y se mantienen los límites: solo el documento autorizado y ninguna redirección seguida sin validar. No se oculta que es un navegador automatizado ni se evaden bloqueos.

Comprobación real con dos visitas a páginas que habían fallado: `stern-thruster-kit` respondió 200 en 5,4 segundos y la búsqueda de 66000720 respondió su redirección en 0,7 segundos. Dos visitas no acreditan una ejecución larga. Suite completa: 235 pruebas aprobadas y Ruff sin incidencias.

## Validación y correcciones del lote · 0.2.22

La corrida completa con IA del 15 de diciembre procesó 23 productos en 8 min 26 s y se detuvo tras tres fallos temporales seguidos del sitio oficial. Estado: 71 productos con variantes demostradas, 17 con ficha sin opciones, 8 no encontrados, 9 por revisar y 195 sin investigar. De los 9, 7 son fallos de acceso y 2 pertenecen a Low Profile Hatch, cuya familia oficial tiene 4 opciones. Ninguno está aprobado.

Se contrastó la propuesta con el origen y la evidencia guardada: ninguna referencia perdida, ningún SKU activo duplicado, ningún código de barras modificado y 166 variantes con opciones idénticas a su evidencia. Esto no sustituye la auditoría del responsable contra la web.

Fallos encontrados y corregidos, cada uno con su prueba: revisión sin acceso directo, fallos de acceso que el lote no reintentaba, límite de consultas que se reiniciaba con cada proceso, una consulta por familia en vez de agruparlas, respuestas de nombres anteriores a la huella que se ignoraban (`Ampere` en lugar de `Amperage`), títulos revisados que caducaban al aclarar una opción, resultados que se perdían si fallaba una revalidación, tareas de IA abandonadas y productos investigados sin conclusión que figuraban como no investigados.

Ensayo en una copia de los datos reales, sin red ni IA y con respuestas simuladas: recorrió los pendientes, reintentó los 7 fallos al final y conservó todas las referencias. No acredita el comportamiento del sitio real. Suite completa: 227 pruebas aprobadas y Ruff sin incidencias.

## Recuperación de acceso y selección de siguiente producto · 0.2.20

Se reprodujo el atasco en 589110: los fallos se guardaban en pendientes_ia, pero la opción 2 solo excluía progreso, de modo que volvía al mismo producto. Además, temporary se cacheaba durante 24 horas. Se unificó la exclusión de intentos, se añadió una acción separada de revalidación con refresh y se redujo a un minuto la caché temporal, manteniendo las protecciones de bloqueos/challenges. Los HTTP 5xx se consideran temporales. Los fallos de acceso quedan para revisión, incluidos los intentos heredados guardados sin progreso, y no cuentan como productos no encontrados.

Se verificó con el archivo actual que la siguiente selección es apl191226 y que apl204381 queda en la acción de recuperación. Pasaron 34 pruebas de navegación, resultados y atajos. El portal abierto conserva el bloqueo de sesión; sus exports se regeneran al volver a abrir y consultar la propuesta, sin sobrescribir una sesión activa.

## Dos entregas y enlaces separados · 0.2.18

La propuesta actual se reconstruyó exclusivamente con evidencia guardada, sin consultas de IA ni navegación. Se generaron `resultados_completos.csv` (132 filas) y `requieren_revision.csv` (16 filas), dentro del mismo alcance `export-77bc29318b626052`. La segunda entrega contiene cinco productos no encontrados y GRP Tube pendiente de aprobación. Las 316 filas de los 251 productos aún pendientes se excluyen de ambas entregas. La propuesta interna conserva sus 464 filas y su trazabilidad completa.

`Information source` contiene URLs por referencia; los parents reúnen los enlaces de sus hijas. Los no encontrados incluyen el buscador consultado. Si falta un enlace directo en un intento incompleto se usa la URL del error o de la última visita registrada, sin convertirlo en resultado completo. Las notas de revisión no contienen URLs. El archivo de completos conserva Action y los enlaces, sin Status ni Status Detail; el de revisión conserva estado y notas. Esto no marca automáticamente productos como validated ni ejecuta operaciones en el PIM.

Se verificó que ambos archivos tienen Slugs disjuntos, que cada fila completa tiene enlace, que no se pierde ninguna fila al sumar las dos entregas y las pendientes, y que el archivo original mantiene su huella. La suite completa aprobó 204 pruebas; seis pruebas específicas adicionales/actualizadas cubren clasificación, casos conectados con donante y destino, Delete/alta unidos, ausencia de enlaces, aprobación de agrupaciones propuestas por IA y correspondencia de fuentes por variante. Ruff y diff-check sin incidencias. La medición y optimización de Codex permanecen pendientes para su etapa del roadmap.

## SKU APL y revisión real de Codex · reglas v1.10 · 0.2.17

Las dos muestras, 24 productos seleccionados, se reconstruyeron en una sola propuesta con las reglas nuevas. Se reutilizó la evidencia guardada y se consultó la web oficial cuando la caché no bastaba, manteniendo la pausa mínima de seis segundos. Resultado: nueve productos con variantes demostradas, nueve con ficha sin opciones, cinco no encontrados por identificadores y un grupo para revisión de pertenencia. Los no encontrados se conservan con `No Change`, pendientes de otra validación futura; los errores de acceso no se convierten en ausencias.

Codex real revisó los nombres de opción de nueve familias. Propuso, entre otros, `Buttons`, `Amperage`, `Length` y `Rotation Direction`, sin alterar valores ni referencias. También revisó GRP Tube (589702 y 589701) y propuso conservar el grupo: las fichas oficiales describen el mismo tubo con distinta longitud. Las respuestas quedaron guardadas en `opciones.json` y `agrupacion.json`; ninguna equivale a aprobación del responsable.

La propuesta contiene 464 filas y 82 registros de variante con `New Product`, incluyendo altas y actualizaciones en su propia fila. Todos tienen SKU. Se verificaron seis conversiones de single a parent, conservación de los demás datos core, ausencia de SKU activos duplicados, igualdad literal entre CSV y Excel y huella intacta del origen. Las filas de traslado con Delete siguen conservadas. Los SKU de variantes realmente nuevas siguen el estilo de sus hermanas; la primera hija de un single convertido usa su base original más `-V` y consecutivo libre.

Estado por productos de origen: 35 `researched`, nueve `no_variants`, cinco `not_found` y 251 `pending`. Los 35 incluyen singles incorporados a familias; no representan 35 grupos nuevos investigados. Ningún producto está validado. Salidas: `runs/exports/export-77bc29318b626052/catalogo_propuesto.csv` y `.xlsx`. El alcance anterior se conserva para trazabilidad, sin trasladar aprobaciones a las reglas nuevas.

Validación automática: **199 pruebas aprobadas**, Ruff sin incidencias y `git diff --check` sin errores. Incluye ambos estilos de sufijo, saltos por colisiones en otros productos, repetición determinista, familias con SKU ambiguos, traslado de SKU existentes, búsquedas por barcode literal y distinción de bloqueos frente a no encontrados. La prueba real de Codex se ejecutó separada de las pruebas automáticas.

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


## Asistencia en segundo plano · 0.2.19

La investigación normal del export mixto utiliza el validador local. Codex interviene en conversación del portal, nombres de opción ambiguos, títulos de parents contrastados con nombres oficiales y agrupaciones cuyas referencias oficiales aparecen en fichas sin opciones. La identificación de una marca nueva y la autorización de su sitio siguen siendo una preparación explícita anterior a investigar. Los no encontrados y errores de acceso no se mandan a Codex para inventar evidencia.

Continuar con Codex mantiene la investigación y encola las revisiones sin esperar al modelo. Un único trabajador oculto procesa copias inmutables de las tareas. Solo el proceso principal incorpora respuestas compatibles en el siguiente punto seguro: al continuar, reconstruir o consultar la propuesta. El trabajador nunca modifica la propuesta, las evidencias originales ni el estado de investigación. Continuar sin IA deshabilita el encolado de nuevas consultas.

Hay un presupuesto de seis consultas por turno; cada consulta puede agrupar hasta 10 grupos o 20 familias de opciones/títulos. No se habilitan dos llamadas simultáneas a IA: la concurrencia es entre investigación y asistencia. La cola durable evita solicitudes duplicadas y conserva pendientes ante cuota, sesión o respuesta incompleta. Continuar con Codex permite reanudar la asistencia pausada. Las respuestas tardías se descartan si cambiaron los hechos. El caché de nombres está vinculado a nombres y valores; no se reutiliza tras modificar esa evidencia.

Los títulos sugeridos solo pueden elegir nombres de familia acreditados; Python conserva SKU, referencias, barcodes y opciones y registra el cambio del título. Los grupos propuestos siguen requiriendo aprobación. La navegación conserva su pausa mínima de seis segundos y nunca se paraleliza por esta asistencia. Se registran llamadas y duración por escenario; tokens y cuota restante permanecen desconocidos, sin estimaciones ficticias.

Las pruebas automáticas deshabilitan el arranque real mediante VARIANTS_ASSISTANCE_AUTOSTART=0. Las rutas históricas de demo/piloto configurable se conservan como herramientas de ensayo; el flujo de producción descrito corresponde al export mixto del portal.

Pruebas específicas: deduplicación, aislamiento del archivo vivo, descarte de evidencia modificada, cuota agotada sin frenar reconstrucción, respuesta inválida sin repetición automática, lanzamiento sin wait/communicate y límite de consultas. También título restringido a la familia oficial. La prueba real separada completó una tarea y la recolección dejó cero nombres/títulos pendientes, manteniendo 132 filas completas y 16 de revisión.


## Portal y lotes · 0.2.21

La pantalla inicial solo ofrece 1: Script sin IA, y 2: Script con IA asistente. Tras elegir el archivo, 1 ejecuta todos los pendientes y 2 un lote: Enter acepta 20, o se escribe una cantidad personalizada. Escribe salir para cerrar; resultados, estado, roadmap y solicitudes en texto siguen disponibles. No aparece la lista avanzada de la antigua opción 7.

Los lotes recorren productos elegibles aún no intentados, reutilizando el estado del programa y guardando cada resultado. Los casos sin evidencia, no encontrados o con errores previos conservan su revisión separada. Un bloqueo/challenge/cooldown detiene el lote; tres fallos de acceso consecutivos también lo detienen. No significa que todos los productos hayan quedado resueltos: el resumen distingue el final del alcance y las revisiones pendientes. Ctrl+C conserva el avance; la siguiente ejecución selecciona pendientes sin repetir los intentos guardados.

El modo asistido mantiene la investigación local y encola revisiones sin esperar a Codex. El modo sin IA no encola nuevas consultas; un trabajador ya iniciado puede terminar su trabajo anterior. No se ejecutó un lote nuevo sobre Lewmar durante esta implementación.

CLI: python -m variants_research.main --input files/export.xlsx --run-export-batch --batch-size 20
Completo: sustituir --batch-size 20 por --all-pending. Añadir --local para deshabilitar nuevas consultas de IA.

Pruebas sin red: tamaño y reanudación, parada por tres errores, bloqueo inmediato y guardado al interrumpir. El portal comprueba dos modos y selección de alcance/cantidad.
