# Roadmap de implementación de Apollo

**Objetivo de entrega.** Producir dos CSV: resultados completos y casos que requieren validación o revisión. Cada fila debe poder rastrearse a su evidencia o consulta mediante Information source. Los productos aún sin investigar permanecen pendientes y fuera de ambas entregas. La importación en el PIM queda fuera del alcance.

**Hito tentativo.** Martes 15 de diciembre de 2026, 11:00 p. m. en Bogotá (UTC−5). El hito es el piloto. Si falta el archivo local, la autorización de una fuente o el formato vigente, se entrega el avance verificable y se reajusta la fecha. El lote completo requiere una decisión posterior.

## Estado al 15 de diciembre de 2026 · 0.2.26

**Punto actual: etapa 10, lote completo.** La corrida de 170 productos terminó en 70 min 24 s, con 373 páginas, sin bloqueos y con 2 fallos de acceso. La 0.2.26 está instalada, el avance se trasladó y las hojas se reconstruyeron con los SKU corregidos. Las reglas nuevas reabrieron 34 productos, que se resuelven con la opción 2 del portal.

| Productos de Lewmar (300) | Cantidad |
| --- | --- |
| Con variantes demostradas | 121 |
| Con ficha oficial sin opciones | 99 |
| No encontrados en la web oficial | 44 |
| Reabiertos por las reglas nuevas | 34 |
| Por decidir | 2 |

| Etapa | Estado | Qué falta |
| --- | --- | --- |
| 01. Entorno y acceso | Completada | — |
| 02. Reglas y memoria | Completada | — |
| 03. Investigación con navegador | Completada | — |
| 04. Motor y pruebas | Completada | — |
| 05. Lectura e inventario | Completada | — |
| 06. Marca y fuentes | Completada para Lewmar | — |
| 07. Formato y entregas | Aceptada | — |
| 08. Piloto y auditoría | Aceptada | — |
| 09. Asistencia de IA | Por validar | Aprobar sus cambios; probar la unión de opciones con respuestas reales |
| 10. Lote completo | **En curso** | Resolver los 34 reabiertos, decidir 2 casos y revisar una muestra |
| 11. Portal simplificado | Aceptada | — |
| 12. Publicación estable | Pendiente | Instalación limpia, guía, respaldo y aprobación final |

**Orden de lo que sigue.**

1. Decidir si un valor del selector oficial puede llevar comas u «or»; afecta a 10 de los reabiertos.
2. Ejecutar la opción 2 para los 34 reabiertos y la unión de opciones con la IA.
3. Aprobar los cambios de la IA y revisar una muestra de `resultados_completos`.
4. Cuadrar los 300 productos y cerrar la versión: instalación limpia, guía y respaldo.

## Secuencia y responsables

### Tres opciones y carpeta limpia (0.2.26)

- [x] Reglas v1.11, REGLA OBLIGATORIA DE TRES OPCIONES: una familia oficial con más de tres opciones sigue en un solo parent. La IA elige cuáles se unen y Python une los valores sin perder opciones, valores ni variantes.
- [x] Rechazar en Python una unión incompleta, ambigua o con combinaciones repetidas; la familia espera completa en revisión.
- [x] Dejar a la vista solo las tres hojas, en CSV y Excel, y mover lo interno a `datos/`.
- [x] Apartar en `runs/archive/exports/` la propuesta sustituida, para que en `runs/exports/` quede solo la vigente.
- [x] Heredar el avance y las respuestas de la IA al cambiar las reglas, y reintentar solo lo que las anteriores no podían resolver.
- [x] Recrear el SKU de las variantes trasladadas con el patrón del parent de destino.
- [x] Continuar la corrida si una hoja está abierta en Excel, con un aviso.
- [ ] Comprobar la unión con respuestas reales de la IA en Low Profile Hatch y V1/V2/V3 Series Kit.

### Portal de consola (0.2.4)

- [x] Arranque con `npm run variants-research`, usando el entorno Python existente y sin dependencias Node adicionales.
- [x] Panel con inventario de `files/`, informes vinculados, historial de marcas y estado local de los lotes.
- [x] Guía por intención en español con la sesión ChatGPT de Codex CLI y respuesta JSON validada; ejecución por acciones del motor.
- [x] Menú sin IA, consulta de resultados, lectura del roadmap y contexto breve persistente en `runs/state/portal/`.
- [x] Distinguir singles elegibles, familias existentes y pilotos CSV configurados; reutilizar evidencia compatible sin ampliar el lote autorizado.
- [ ] Aceptar el flujo conversacional con los archivos reales y completar la preparación del piloto. El portal no cambia los requisitos de las fases 5–8.

### Export mixto y conservación (0.2.5)

- [x] Guardar en reglas/variantes.json v1.3 la instrucción de tratar singles, ampliar parents y separar agrupaciones incorrectas sin perder datos existentes.
- [x] Inspeccionar el CSV completo de Lewmar, agrupar por Slug y conciliar singles, parents, hijas y excepciones conservando todos los campos como texto.
- [x] Reconstruir una propuesta completa con copia del original, datos de origen, evidencia, valores anteriores y correspondencia de destino. Los grupos sin evidencia suficiente permanecen intactos.
- [x] Convertir singles, reunir singles de la misma familia con campos de parent compatibles, ampliar parents y separar familias mediante evidencia validada para todas las referencias de origen.
- [x] Integrar en el portal inspección, propuesta local e investigación del siguiente producto/familia con persistencia por referencia. Mantener el ensayo acotado a un producto y hasta 20 referencias existentes.
- [ ] Validar con casos reales la separación de un parent incorrecto y revisar sus Slugs provisionales y datos heredados.
- [x] Permitir repetición explícita de casos en revisión/interrumpidos con `--retry-review` y revalidación con `--refresh`, manteniendo pausas del servidor.
- [x] Implementar revisión guiada con evidencia, validación, rechazo, reapertura y revalidación; registrar actor, fecha y huella y tratar traslados como operaciones indivisibles.
- [x] Implementar preparación y ejecución/reanudación de una muestra técnica fija de 10–20 productos del flujo mixto, con manifiesto y propuesta acumulada.
- [x] Fijar la elegibilidad de entrada por directriz del responsable: todos los exports están sin optimizar ni investigar. Ninguna etiqueta recibida acredita validación.
- [ ] Auditar la ejecución real de la muestra antes de aceptar el piloto formal.

### Contrato Action y selección exacta (0.2.6)

- [x] Guardar la directriz en reglas v1.4 y validarla en Python: columna Action obligatoria, cuatro valores permitidos y vacío para investigación pendiente.
- [x] Conservar cada fila original exactamente una vez; solo modificar Action. Crear las filas de destino como New Product, manteniendo las originales con Delete.
- [x] Trasladar variantes entre parents con evidencia validada; marcar el donante Re-Create o Delete si queda vacío. Conservar las hijas restantes.
- [x] Marcar No Change solo en filas investigadas que permanecen iguales. Impedir altas duplicadas, borrados sin destino y Re-Create en un single.
- [x] Seleccionar el primer producto por separado del siguiente pendiente; permitir selección exacta por número o Slug en CLI. Separar el resultado solicitado de los pendientes globales.
- [x] Guardar copia Excel y CSV con Action y verificar ambos formatos sin sobrescribir el original.
- [x] Formato aceptado por el responsable: es el mismo del sample. El traslado entre parents se comprobó con casos reales. Otros archivos, como uno solo con las filas que se eliminan, se pedirán aparte.

### Conversión corregida y muestra fija (0.2.7)

- [x] Guardar reglas v1.5: la fila del propio single convertido pasa a parent Re-Create; sus datos core pasan exactamente a una primera hija New Product y las nuevas hijas siguen debajo.
- [x] Validar la excepción de conservación: no generar Delete ni un parent adicional para el single convertido. Mantener Delete para otros singles absorbidos y variantes trasladadas.
- [x] Registrar el antes completo del single y comprobar integridad de identificadores, retail, orden y correspondencia con su primera hija.
- [x] Preparar un manifiesto técnico estable de 10–20 productos, incluyendo singles/parents y mostrando el número de referencias existentes; sin consultas externas durante la preparación.
- [x] Ejecutar/reanudar la muestra desde CLI/portal conservando progreso por producto, reutilizando evidencia y reconstruyendo la propuesta de toda la muestra sin ampliar las consultas al lote completo.
- [x] Ejecutar la primera muestra real de Lewmar sin IA: 12 productos, 7 con variantes demostradas y 5 sin resolver con las reglas v1.7.
- [x] Ejecutar la segunda muestra, con 12 productos distintos y sin caché: 2 con variantes demostradas y 10 sin resolver.
- [ ] Comprobar una muestra de los archivos finales y decidir sobre los productos sin resolver.
- [x] Reglas v1.8 (0.2.15): distinguir `no_variants`, `not_found` y sin investigar, con su explicación y enlace en la columna Status Detail y en el resumen.
- [x] Acumular en la misma propuesta los resultados de todas las muestras del archivo.
- [x] Aprobar en grupo los productos con ficha oficial y sin variantes publicadas.
- [x] Reglas v1.9 (0.2.16): los no encontrados quedan en No Change con su nota; si las variantes de un parent no tienen opciones en la web, la IA propone conservar el grupo o pasarlas a single, con aprobación del responsable.
- [x] Comprobar con Codex real la revisión de grupos: GRP Tube conserva sus dos variantes por tratarse del mismo tubo con distinta longitud. Pasa a completos sin aprobación (0.2.24).
- [x] Admitir valores como `20 LP/MP` cuando el selector oficial los trata como uno solo (Hatch Trim kit, 29 variantes).
- [x] Reglas v1.7 (0.2.14): actualizar en su propia fila, con New Product y sin Delete, la variante que sigue en el mismo parent.
- [x] Título general sin IA para un grupo creado desde un single: `Marca - nombre oficial` cuando el título solo describe una variante.
- [x] Implementar la revisión con Codex de los nombres de opción poco claros, sin tocar valores.
- [x] Comprobar esa revisión con respuestas reales de Codex: nueve familias revisadas, con los valores y referencias intactos.
- [x] Códigos de barras ausentes: fuera de este proceso por decisión del responsable.

### Status, medición y revisión guiada (0.2.8)

- [x] Guardar reglas v1.6: todos los exports entran sin optimizar ni investigar; Status del archivo y Action no prueban avance.
- [x] Persistir Status propio por producto y proyectarlo en Excel/CSV: pending, researching, researched, needs_review, validated y rejected. Separar evidencia procesada de revisión explícita.
- [x] Medir duración, solicitudes CLI de IA, visitas, caché, bloqueos, reutilización e interrupciones; acumular el piloto sin duplicar contadores de sus productos.
- [x] Revisar desde el portal origen, propuesta, hechos y URL. Validar solo evidencia completa; rechazar restaurando todos los productos relacionados, conservando la fuente.
- [x] Guardar revisiones con responsable, fecha y huella; invalidarlas si cambia la propuesta/evidencia. No ampliar la muestra al consultar revisiones.
- [ ] Ejecutar la muestra real con métricas y auditar el 100 % mediante la revisión guiada; corregir omisiones y falsos positivos encontrados.
- [x] Preparar las dos entregas conforme a la nueva directriz: resultados completos y revisión pendiente, con URLs en Information source. Falta la aceptación del piloto antes del lote completo por bloques.

### Estructura del proyecto (0.2.9)

- [x] Mover el código al paquete `variants_research/`, dividir el portal en estado, terminal y bloqueo, y centralizar rutas y escritura JSON atómica.
- [x] Organizar `runs/` por función y archivar las corridas superadas. El alcance de un export ya no cambia al formatear o mover código.
- [x] Añadir Ruff y conectar el lanzador npm al paquete.

### Optimización del código (0.2.10)

- [x] Separar el paquete en `research`, `exports` y `portal`, sin importaciones circulares y con una prueba que lo vigila.
- [x] Dividir las funciones de planificación, estado del portal, línea de comandos y validación; limitar su complejidad con Ruff.
- [x] Retirar la conversión de familias anterior a Action, los parámetros sin uso y la lógica repetida.

Los porcentajes delimitan etapas del plan. No miden el avance real. El responsable del catálogo decide las reglas de negocio. Desarrollo implementa y registra resultados. Durante el piloto ambos contrastan la evidencia.

| Etapa | Entrega | Depende de | Responsable |
| --- | --- | --- | --- |
| 0–10 | Repositorio, propuesta y prueba de consola | Acceso al equipo y a GitHub | Desarrollo |
| 10–20 | Reglas de investigación y límites | Criterios del catálogo | Desarrollo |
| 20–35 | Extracción directa y por modelo | Ejemplos sintéticos | Desarrollo |
| 35–50 | Decisiones, memoria y reanudación | Validación de las dos rutas | Desarrollo |
| 50–60 | Lector del export real | Archivo local elegido | Ambos |
| 60–70 | Marca, muestra y adaptación al sitio | Export declarado sin investigar y estructura elegible | Ambos |
| 70–75 | Contrato del CSV | Plantilla aceptada y reglas de SKU | Ambos |
| 75–85 | Piloto revisado de 10 a 20 productos | Preparación del archivo y fuentes | Ambos |
| 85–88 | Comportamiento y trabajo simultáneo de la IA | Piloto auditado y consumo medido | Desarrollo |
| 88–95 | Lote completo de una marca | Piloto y formato aprobados | Ambos |
| 95–98 | Portal de terminal simplificado | Experiencia del piloto y del lote | Desarrollo |
| 98–100 | Versión reproducible y cierre | Conciliación y validación final | Ambos |

**Orden de trabajo acordado.** Primero se completa el motor con datos ficticios y se comprueban sus reglas. El archivo local se introduce al iniciar la preparación del piloto. El estado de una tarea de prueba no certifica la integración con fabricantes ni con el PIM.

## 01. Preparar el entorno y validar el acceso

- [x] Clonar el repositorio y comprobar rama, remoto y autoría de Git. Preparar exclusiones para archivos reales, credenciales, registros, bases y salidas.
- [x] Crear el entorno aislado de Python y fijar las versiones probadas de pandas y Playwright. Instalar Chromium. Usar openpyxl únicamente si se recibe XLSX.
- [x] Consultar la documentación oficial de Codex. Comprobar la sesión de ChatGPT y pedir una respuesta JSON mínima con datos artificiales. Registrar versión y resultado.
- [x] Publicar un commit útil y comparar su identificador local con el remoto. No guardar secretos en GitHub.

**Se avanza cuando** se pueden recuperar el código y sus pruebas desde GitHub. Si falla la sesión de IA se mantiene el modo de prueba local. Cualquier proveedor o API con cobro requiere una decisión aparte.

## 02. Definir la memoria de investigación

**Regla previa de marca, versión 1.1.** Antes de investigar SKU, abrir el catálogo oficial autorizado, contrastar el nombre de marca y analizar hasta tres fichas enlazadas. Registrar formatos, métodos y opciones en SQLite. Ante un fallo, detener la marca antes de generar un CSV. La comprobación técnica con ejemplos ficticios está cubierta. La validación del primer fabricante corresponde a la etapa 06.

- [x] Guardar las reglas iniciales en reglas/variantes.json y enviarlas antes de los datos de la web en cada consulta a la IA.
- [x] Separar la extracción directa de la investigación por modelo en fichas independientes. Consultar fuentes oficiales antes de las secundarias autorizadas.
- [x] Exigir de una a tres opciones por grupo con un valor individual por opción en cada referencia. Admitir más de tres valores de la misma opción y rechazar cuatro dimensiones.
- [x] Registrar versión, contenido y huella de las reglas en SQLite. Comprobar que cambiar una instrucción crea un alcance nuevo para las decisiones.

**Se avanza cuando** las reglas se recuperan en cada ejecución sin depender de la memoria de un chat y Python impide que una decisión invalide los límites.

## 03. Investigar las dos rutas con Playwright

- [x] Extraer combinaciones completas de una tabla y de un grupo de productos con variantes explícitas en JSON-LD.
- [x] Probar la búsqueda oficial de un modelo con fichas separadas, verificando marca, modelo, referencia y atributos sin exigir una relación de grupo preexistente.
- [x] Limitar la navegación a URL y directorios autorizados. Evitar visitas duplicadas, rechazar enlaces externos y registrar bloqueos o desafíos sin evasión.
- [x] Descartar modelos parecidos y opciones ambiguas. Probar una fuente secundaria ficticia solo después de agotar las opciones oficiales.

**Se avanza cuando** ambas rutas funcionan en HTML ficticio y se conservan las citas de la fuente de cada referencia. La estructura del fabricante real se comprueba en la etapa 06.

## 04. Probar el motor antes del archivo real

- [x] Pasar dos productos ficticios por la sesión real de ChatGPT. Verificar una consulta por modelo y una ficha con tres opciones. Rechazar decisiones fuera del esquema.
- [x] Probar el lector con columnas configurables, selección estable por SKU y un perfil desactivado por defecto. Conservar como texto los ceros iniciales.
- [x] Guardar evidencia, referencias, decisiones y pendientes. Interrumpir una corrida, reanudar y comparar el CSV de prueba byte por byte con una ejecución continua.
- [x] Ejecutar la suite de regresión y conciliar los 15 productos ficticios. Comprobar que los grupos ambiguos, las listas independientes y los grupos de cuatro opciones no producen filas.

**Se avanza cuando** se puede iniciar la prueba con un archivo local una vez validado su formato. El lote completo y la importación siguen deshabilitados.

## 05. Inspeccionar el export local

- [x] Leer el XLSX de una fila, conservar identificadores y comprobar reanudación. Parent e hijas comparten Slug. La directriz actual declara todos los exports sin optimizar; no se necesita Data Optimized.

- [x] Recibir el CSV completo de Lewmar, registrar huella, fechas, formato, encabezados y conteos. El lector XLSX exige una única hoja. Leer sin modificar el original y conservar una copia exacta. No consultar Drive.
- [x] Identificar marca, SKU, número de parte, título y vínculo por Slug. Registrar ausencias: el export recibido no incluye estado explícito de optimización ni identificador alterno.
- [x] Conservar como texto ceros iniciales, guiones, mayúsculas y valores como NA; rechazar fórmulas e identificadores numéricos ambiguos en XLSX.
- [x] Documentar agrupación y probar familias existentes, huérfanos, duplicados y referencias repetidas entre marcas. Conciliar 393 filas originales con 300 productos y conservar excepciones en el inventario.

**Se avanza cuando** se conoce la unidad de conteo, se puede explicar cada exclusión y los identificadores coinciden con los originales. Una fila sin padre claro queda en revisión.

## 06. Seleccionar la marca y adaptar sus fuentes

- [x] Verificar el catálogo y una ficha Magento real. La búsqueda llegó al producto mediante redirecciones 302 y 301. Se confirmó la relación entre dos referencias y sus opciones. Playwright espacia las visitas al mismo servidor al menos seis segundos.

- [x] Contar productos de origen por marca: Lewmar, 300 por Slug. Todos los exports se declaran sin optimizar ni investigar; el avance se consulta solo en Status del programa.
- [x] Trabajar con la marca del export indicado por el responsable. Lewmar cumple el tamaño inicial de 200–400 productos; la preferencia inicial por marcas menos conocidas no impide procesar el archivo elegido.
- [x] Conservar muestra técnica fija de 12 productos de origen, 10 singles y 2 parents. La distribución por resultados (variantes, singles demostrados, conflictos y acceso difícil) se comprobará al investigar, sin inventar etiquetas previas.
- [x] Medir la cobertura con las dos muestras: 19 de 24 productos tienen ficha en el sitio oficial. No bloquea el avance.
- [x] Directriz actualizada: buscar por part number y barcode literal disponible; si el sitio oficial no permite identificar el producto, not_found y No Change con nota de validación futura. No adivinar sufijos ni ampliar por parecido. Bloqueos y errores técnicos siguen pendientes, sin clasificarlos como ausencias.
- [x] El responsable confirmó `lewmar.com` como sitio oficial de Lewmar.
- [x] Referencias contrastadas por el responsable con varios ejemplos de la tanda de 20.
- [x] Códigos de barras, decisión del responsable: los que ya vienen en el archivo se conservan; los que falten quedan vacíos, sin aviso ni revisión, y se investigarán en otro proceso. El programa no copia códigos de la web en las altas.

**Se avanza cuando** se reconoce la estructura del export y se ha contrastado la cobertura oficial de la marca. La entrada se declara sin investigar; solo Status del programa acredita validación posterior. La selección queda fijada y vinculada a la huella de su archivo.

## 07. Acordar la importación

- [x] Reproducir con pandas el esquema observado del export de familias. Probar conversión de single, incorporación de una hija y repetición sin duplicados. La muestra acredita la estructura del export y deja pendiente validar la importación.

- [x] Formato confirmado por el responsable el 15 de diciembre de 2026: es el de `Variants_sample.xlsx` y no requiere cambios. La propuesta usa sus mismas 12 columnas en el mismo orden y añade `Action` y `Status`.
- [x] Directriz 0.2.18: generar dos archivos automáticos, `resultados_completos.csv` y `requieren_revision.csv`. El primero contiene resultados completos y conserva Action e Information source, sin Status ni Status Detail; el segundo incluye notas y estado para revisar. Los casos conectados se conservan enteros y los productos sin investigar quedan fuera.
- [x] SKU confirmado por el responsable e implementado en 0.2.17 / reglas v1.10: base APL de seis dígitos, mismo estilo -N o -VN y consecutivo superior al máximo sin colisiones. Single convertido: base original más -V1, -V2, etc. Formatos ambiguos quedan para revisión.
- [x] Corrección del responsable (0.2.26): una variante traída de otro single o parent no conserva su SKU; recibe el siguiente del parent de destino. Python rechaza la propuesta si no se cumple.

**Se avanza cuando** ambas entregas conservan el formato base, Action e Information source, su separación no rompe familias/traslados y está resuelta la regla de SKU. Solo asignar SKU conforme a la regla APL aprobada; nunca inventar precios, códigos de barras ni atributos exigidos.

## 08. Ejecutar y auditar el piloto real

- [x] Comprobar con casos reales el traslado de variantes entre parents: 8 variantes de 4 parents pasan a Propeller Kit y Ocean Hatch con su barcode intacto. Desde 0.2.26 reciben el SKU del parent de destino.
- [ ] Comprobar con un caso real la separación de un parent mal agrupado. No ha aparecido ninguno; está cubierta con pruebas y no frena el cierre.
- [x] Ejecutar el comando con la marca acordada y límite de 10 a 20 (lote de 20, 0.2.25). Registrar versión del código, huella del export, perfil, tiempo, número de páginas, consultas de IA y bloqueos.
- [x] El responsable revisó varios ejemplos de las tandas anteriores y los dio por correctos. Los del lote completo se revisan en la etapa 10.
- [ ] Conciliar productos procesados con confirmados, sin variantes respaldados y pendientes. Informar por separado las filas de variante, las combinaciones ya existentes y las exclusiones por conflicto.
- [x] Retirada de las reglas la frase que exigía aprobar toda propuesta de la IA; solo se aprueban las separaciones (v1.11).
- [ ] Corregir las causas de cada falso positivo, repetir la muestra fija y comprobar el formato. Registrar quién validó, cuándo y bajo qué versión. Si falta la plantilla, el piloto técnico sigue siendo de prueba.

**Se avanza cuando** hay cero falsos positivos, duplicados o filas sin evidencia, el 100 % de los productos tiene un estado explicado y la reanudación es reproducible. Revisar también cuántas variantes reales se omitieron. Cero filas exportadas no demuestra por sí solo que el método funciona.

## 09. Optimizar la IA y el trabajo simultáneo

Desde 0.2.19, la investigación local y la asistencia trabajan en procesos separados. La IA revisa nombres ambiguos, títulos y agrupaciones; también atiende el portal y la preparación explícita de marcas nuevas. No investiga productos no encontrados ni sustituye las validaciones deterministas.

- [ ] Validar con el responsable, uno a uno, los cambios en que intervino la IA durante el lote completo.
- [ ] Medir con Codex real la duración, el acierto y el consumo de cada intervención.
- [x] Responsabilidades definidas en README: validador local para hechos y acciones; IA solo para los escenarios aprobados.
- [x] Lotes acotados por escenario y validación independiente de respuestas; instantáneas inmutables.
- [x] Cola durable, trabajador aislado y aplicación en puntos seguros sin esperar al modelo.
- [ ] Evaluar dos consultas de IA simultáneas. Nunca abrir en paralelo páginas del mismo sitio: se mantiene la pausa de 10 segundos.
- [x] Seis consultas por corrida como máximo, agrupadas y sin duplicados; lo pendiente continúa en la siguiente corrida con IA (0.2.22).
- [ ] Comprobar que el resultado es idéntico en secuencia y en simultáneo.

**Se avanza cuando** se conoce el consumo por producto y el trabajo simultáneo no cambia los resultados.

## 10. Procesar el lote completo

- [x] Recorrer todos los pendientes o un lote, guardar cada producto y detenerse ante un bloqueo o tres fallos de acceso seguidos (0.2.21).
- [x] Reintentar al final de cada corrida los fallos de acceso y los productos interrumpidos (0.2.22).
- [x] Pedir cada página desde Chromium, con 10 segundos de pausa y esperas crecientes ante errores del sitio (0.2.23).
- [x] Mandar a revisión, con su motivo, lo investigado sin conclusión (0.2.22).
- [x] Decidido: las familias con más de tres opciones siguen en un solo parent y la IA une opciones (v1.11).
- [ ] Obtener conformidad con el piloto y la plantilla. Vincularla a export, marca, versión y configuración. Eliminar el límite solo para ese alcance. Una corrección que afecte las reglas devuelve el flujo al piloto.
- [ ] Estimar duración a partir de consultas nuevas, latencia y pausas del piloto. Confirmar disponibilidad de la sesión y evitar comprometer una fecha sin mediciones.
- [ ] Continuar por bloques internos con el mismo comando sin límite. Reutilizar el piloto validado. Detener ante cambios de estructura, restricciones, cuota agotada o un nuevo patrón de error. Conservar el avance.
- [ ] Comparar el total de productos con el inventario elegible. Auditar todos los conflictos y una muestra adicional por tipo de variante. Retirar el grupo afectado cuando se detecte una contradicción.

**Se avanza cuando** no hay productos sin contabilizar y ningún pendiente aparece en el archivo. Cada fila se puede rastrear y se ha descartado duplicar variantes del PIM.

## 11. Simplificar el portal de la terminal

Se aborda con lo aprendido en el piloto y el lote. El objetivo es que cualquier persona pueda usarlo sin leer la guía.

- [x] Adelanto (0.2.11): opciones por defecto al iniciar, ejecutadas con una sola tecla, con los pendientes del archivo.
- [x] Continuar sin IA (0.2.12): confirmar localmente lo que demuestra la ficha oficial y dejar a Codex solo el resto.
- [x] Rediseñar todas las pantallas (0.2.25): marcos, avance del archivo de un vistazo y lenguaje sin términos técnicos ni rutas internas.
- [x] Resumen final en lenguaje llano (0.2.13): qué se resolvió, qué no y por qué, qué cambiaría y qué hacer después.
- [x] Dos opciones en el inicio; `revisar` queda para aprobar o rechazar casos puntuales, sin Codex ni cuota (0.2.24).
- [x] Mostrar el progreso durante la ejecución (0.2.25): producto actual, resultado de cada uno, tiempo en curso y cuántos faltan.
- [x] Mostrar el tiempo estimado para terminar, calculado con el ritmo real de la corrida (0.2.26).
- [x] El responsable dio por bueno el portal, sin más cambios.
- [x] Simplificar la revisión (0.2.25): antes y después sin datos internos.
- [x] Reducir el menú completo a palabras sencillas reunidas en `ayuda` (0.2.25).
- [ ] Opcional: probarlo con una persona que no conozca el proyecto.

**Se avanza cuando** esa persona puede continuar los pendientes, revisar un resultado y localizar el archivo final sin ayuda.

## 12. Publicar la versión y cerrar

- [ ] Validar las dos entregas finales con el contrato vigente. Registrar cantidad de productos por estado, filas, huella del archivo, versión y fecha. Mantener SQLite y el CSV en almacenamiento local controlado.
- [ ] Actualizar la guía con instalación, comando, diagnóstico, límites y cambios. Ejecutar las pruebas desde un clon limpio. Revisar el contenido del commit y comparar el identificador publicado con el local.
- [ ] Etiquetar una versión estable únicamente tras la aceptación. Conservar el último código validado y una copia coherente del estado previo a migraciones. Ante una regresión, retirar el CSV afectado y reconstruir desde una versión comprobada.
- [ ] Definir retención y eliminación de evidencias con el responsable. Registrar en la próxima revisión de versión los sitios que cambiaron, los errores repetidos y la cobertura pendiente.

**Cierre.** El responsable recibe el archivo y puede verificarlo sin tocar el PIM. El proceso concluye con la preparación del CSV. Cargarlo es una actividad independiente.

## Matriz mínima de aceptación

| Caso | Resultado exigido | Evidencia de prueba |
| --- | --- | --- |
| Modelo con variantes | Una fila por combinación demostrada | Referencia y extracto que incluye todos los valores |
| Fichas sin relación explícita | Agrupar solo el mismo modelo y la misma marca | Citas de al menos dos referencias en fichas distintas |
| Una opción con cuatro valores | Admitir cuatro variantes si cada una está documentada | Un par de opción y valor por fila |
| Cuatro dimensiones | Revisión del grupo completo | Cero filas y motivo sin recortes |
| Modelo de configuración única | Cero filas y estado sin variantes | Declaración explícita de la fuente |
| Listas independientes o modelo parecido | Revisión, cero filas | Valores sin vínculo o identificador distinto |
| Bloqueo o desafío | Alternativa permitida o revisión | Estado y URL del intento, sin evasión |
| Fuentes incompatibles | Revisión del grupo | Dos extractos con referencias contradictorias |
| Respuesta ajena al esquema | Rechazo sin acciones arbitrarias | Respuesta rechazada y motivo |
| Interrupción y reinicio | Mismos resultados y sin duplicados | Huella idéntica y contadores de llamadas |
| Cambio de plantilla o export | Nueva validación del alcance | Huellas de entrada, perfil y versión |
| Archivo de salida bloqueado | Conservar el resultado previo | Escritura temporal y recuperación comprobadas |

## Versiones propuestas

- **0.1** · Prueba integral ficticia, conector de consola y controles de seguridad.
- **0.2** · Motor de reglas, fichas directas, búsqueda por modelo, perfil configurable y ensayos sintéticos.
- **0.2.1** · Comprobación del catálogo antes de los SKU.
- **0.2.2** · Descubrimiento automático del fabricante por nombre.
- **0.2.3** · Ensayo individual desde XLSX. Los commits posteriores incorporaron la navegación con pausas y redirecciones (`1c8d7be`) y la exportación de familias con pandas (`49f817b`).
- **0.2.4** · Portal de terminal con inventario, guía conversacional mediante Codex/ChatGPT, menú local y continuidad del contexto.
- **0.2.5** · Export mixto CSV/XLSX, conservación y trazabilidad de datos, reorganización por evidencia e investigación por producto desde el portal.
- **0.2.6** · Contrato Action, filas originales intactas, traslados entre parents, copia Excel, selección exacta y reintentos explícitos.
- **0.2.7** · Single convertido como parent Re-Create, traslado de core a primera hija y muestra técnica fija con reanudación.
- **0.2.8** · Status propio del programa, medición persistente de corridas y revisión guiada con decisiones vinculadas a evidencia/propuesta.
- **0.2.9** · Paquete Python, `runs/` organizado por función, identidad estable de los exports y linter.
- **0.2.10** · Paquete por capas, funciones acotadas y retirada de código obsoleto, sin cambios en los resultados.
- **0.2.11** · Opciones de una sola tecla en el portal y muestra que conserva sus pendientes si Codex no está disponible.
- **0.2.12** · Investigación sin IA ni cuota, con Codex reservado para lo que no se puede demostrar localmente.
- **0.2.13** · Primera muestra real ejecutada y resumen final en lenguaje llano.
- **0.2.14** · Variantes corregidas en su fila, títulos generales y nombres de opción revisados por Codex.
- **0.2.15** · Resultado explicado para cada producto, muestras acumuladas y aprobación en grupo.
- **0.2.16** · No encontrados en No Change y revisión con IA de los grupos sin opciones en la web.
- **0.2.17** · SKU APL consecutivos sin colisiones, single convertido con -V, búsqueda por identificadores y prueba real de Codex para grupos/nombres de opción.
- **0.2.18** · Information source por producto/variante y dos entregas automáticas, sin separar casos conectados.
- **0.2.19** · IA en segundo plano para nombres de opción, títulos y agrupaciones, sin frenar la investigación.
- **0.2.20** · Avance sin quedarse en un producto con fallo de acceso.
- **0.2.21** · Portal con dos modos y ejecución de todos los pendientes o por lote.
- **0.2.22** · Revisión con una tecla, reintento de fallos de acceso, consultas de IA agrupadas con límite por corrida y casos sin conclusión enviados a revisión.
- **0.2.23** · Visitas hechas por el propio navegador, pausa de 10 segundos y esperas crecientes ante errores 500.
- **0.2.24** · Resultados demostrados y grupos confirmados directos a completos; solo una separación propuesta por la IA espera decisión.
- **0.2.25** · Portal rediseñado: marcos, menos datos, progreso en vivo, resumen breve y detalle bajo petición.
- **0.3** · Piloto real auditado y contrato de salida probado.
- **1.0** · Lote completo conciliado y aprobado. La fecha se determina tras medir el piloto.

Para cada cambio, crear una rama de alcance acotado, añadir una prueba de regresión y revisar el cambio antes de incorporarlo a la rama principal. Mantener datos reales fuera de Git y no ejecutar la IA real durante pruebas automáticas sin control de consumo.
