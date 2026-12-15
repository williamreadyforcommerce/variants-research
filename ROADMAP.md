# Roadmap de implementación de Apollo

**Objetivo de entrega.** Producir un solo CSV con variantes demostrables de una marca. Cada fila debe poder rastrearse hasta la combinación concreta publicada por la fuente. Los pendientes quedan fuera del CSV. La importación en el PIM queda fuera del alcance.

**Hito tentativo.** Martes 15 de diciembre de 2026, 11:00 p. m. en Bogotá (UTC−5). El hito es el piloto. Si falta el archivo local, la autorización de una fuente o el formato vigente, se entrega el avance verificable y se reajusta la fecha. El lote completo requiere una decisión posterior.

## Estado al 15 de diciembre de 2026

Las fases 1 a 4 tienen el motor y sus ensayos controlados completados. En la fase 5 se verificaron un single y una familia existente en XLSX. En la fase 6 se comprobó la navegación para una referencia real. En la fase 7 ya se genera el CSV de familias con pandas. Para ejecutar la fase 8 faltan la selección de una muestra elegible del export local, la regla de SKU nuevos y la validación del formato de importación.

## Secuencia y responsables

Los porcentajes delimitan etapas del plan. No miden el avance real. El responsable del catálogo decide las reglas de negocio. Desarrollo implementa y registra resultados. Durante el piloto ambos contrastan la evidencia.

| Etapa | Entrega | Depende de | Responsable |
| --- | --- | --- | --- |
| 0–10 | Repositorio, propuesta y prueba de consola | Acceso al equipo y a GitHub | Desarrollo |
| 10–20 | Reglas de investigación y límites | Criterios del catálogo | Desarrollo |
| 20–35 | Extracción directa y por modelo | Ejemplos sintéticos | Desarrollo |
| 35–50 | Decisiones, memoria y reanudación | Validación de las dos rutas | Desarrollo |
| 50–60 | Lector del export real | Archivo local elegido | Ambos |
| 60–70 | Marca, muestra y adaptación al sitio | Estado de optimización comprobado | Ambos |
| 70–75 | Contrato del CSV | Plantilla aceptada y reglas de SKU | Ambos |
| 75–85 | Piloto revisado de 10 a 20 productos | Preparación del archivo y fuentes | Ambos |
| 85–95 | Lote completo de una marca | Piloto y formato aprobados | Ambos |
| 95–100 | Versión reproducible y cierre | Conciliación y validación final | Ambos |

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

- [x] Leer el XLSX de una fila, conservar los identificadores como texto y comprobar la reanudación. La muestra de familias permitió verificar que el parent y sus hijas comparten Slug. El export completo debe permitir comprobar la etiqueta Data Optimized.

- [ ] Recibir la ruta local elegida y registrar huella del archivo, fecha, formato, hojas, encabezados y conteos. Leer sin modificar el original. No consultar Drive.
- [ ] Identificar marca, SKU, número de parte, identificadores alternos, título, estado de optimización y vínculo entre productos y variantes. Distinguir campos obligatorios, opcionales y ausentes.
- [ ] Conservar como texto ceros iniciales, guiones, mayúsculas y valores como NA. Si el archivo ya perdió precisión o presenta fórmulas o identificadores numéricos ambiguos, pedir una reexportación como texto.
- [ ] Documentar cómo se agrupan padres, hijos y productos simples. Probar una familia existente, un huérfano, un duplicado y una referencia repetida en dos marcas. Conciliar filas originales con productos únicos y excepciones.

**Se avanza cuando** se conoce la unidad de conteo, se puede explicar cada exclusión y los identificadores coinciden con los originales. Una fila sin padre claro queda en revisión.

## 06. Seleccionar la marca y adaptar sus fuentes

- [x] Verificar el catálogo y una ficha Magento real. La búsqueda llegó al producto mediante redirecciones 302 y 301. Se confirmó la relación entre dos referencias y sus opciones. Playwright espacia las visitas al mismo servidor al menos seis segundos.

- [ ] Contar productos únicos por marca después de agrupar. Verificar con un campo explícito o un reporte completo del PIM cuáles siguen sin optimizar. Una etiqueta ausente en un archivo parcial no basta.
- [ ] Priorizar marcas menos conocidas con 200 a 400 productos. Documentar el conteo, la prueba de estado y la cobertura de fuentes oficiales. Si hay empate, preferir la mejor cobertura de modelo y número de parte.
- [ ] Seleccionar de 10 a 20 productos distintos y conservar la lista exacta. Distribución inicial sugerida para 12 casos con cuatro con variantes, tres sin variantes, tres ambiguos o conflictivos y dos con acceso difícil. Ajustar según disponibilidad y distinguir los controles simulados.
- [ ] Contrastar el dominio descubierto automáticamente y la cobertura del catálogo para la primera marca del PIM. Si la fuente exige PDF o selectores dinámicos, adaptar y probar el lector antes de ejecutar el piloto. Preparar una referencia de control manual.

**Se avanza cuando** la marca y su elegibilidad tienen respaldo verificable. Si el export no permite decidir, dejar la elección pendiente. La muestra permanece estable aunque cambie el orden de las filas.

## 07. Acordar la importación

- [x] Reproducir con pandas el esquema observado del export de familias. Probar conversión de single, incorporación de una hija y repetición sin duplicados. La muestra acredita la estructura del export y deja pendiente validar la importación.

- [ ] Obtener un CSV aceptado por el PIM y, si existe, un ejemplo rechazado. Verificar versión, orden, encabezados, separador, codificación, BOM, saltos de línea, comillas, vacíos, unidades y caracteres especiales.
- [ ] Documentar si el PIM espera filas de padre, hijo o ambas. Definir creación frente a actualización, asignación de SKU, dimensión máxima, identificadores únicos y manejo de combinaciones que ya existen.
- [ ] Crear una prueba de referencia con datos ficticios equivalentes al contrato. Comparar cabecera, bytes relevantes, tipos, cantidad de filas, orden y preservación de identificadores al volver a leer.
- [ ] Confirmar cómo validar el archivo sin importar productos. Si no existe un validador sin escritura, usar comparación local y revisión del responsable del catálogo.

**Se avanza cuando** el responsable confirma formato y ejemplo. Hasta entonces usar únicamente un CSV de prueba. Nunca inventar SKU, precios, códigos de barras ni atributos exigidos.

## 08. Ejecutar y auditar el piloto real

- [ ] Ejecutar el comando con la marca acordada y límite de 10 a 20. Registrar versión del código, huella del export, perfil, tiempo, número de páginas, consultas de IA y bloqueos.
- [ ] Revisar manualmente el 100 % de la muestra contra las URL y los extractos. Comparar modelo, referencia, nombre de cada opción y combinación exacta. Investigar diferencias y omisiones.
- [ ] Conciliar productos procesados con confirmados, sin variantes respaldados y pendientes. Informar por separado las filas de variante, las combinaciones ya existentes y las exclusiones por conflicto.
- [ ] Corregir las causas de cada falso positivo, repetir la muestra fija y comprobar el formato. Registrar quién validó, cuándo y bajo qué versión. Si falta la plantilla, el piloto técnico sigue siendo de prueba.

**Se avanza cuando** hay cero falsos positivos, duplicados o filas sin evidencia, el 100 % de los productos tiene un estado explicado y la reanudación es reproducible. Revisar también cuántas variantes reales se omitieron. Cero filas exportadas no demuestra por sí solo que el método funciona.

## 09. Procesar el lote completo

- [ ] Obtener conformidad con el piloto y la plantilla. Vincularla a export, marca, versión y configuración. Eliminar el límite solo para ese alcance. Una corrección que afecte las reglas devuelve el flujo al piloto.
- [ ] Estimar duración a partir de consultas nuevas, latencia y pausas del piloto. Confirmar disponibilidad de la sesión y evitar comprometer una fecha sin mediciones.
- [ ] Continuar por bloques internos con el mismo comando sin límite. Reutilizar el piloto validado. Detener ante cambios de estructura, restricciones, cuota agotada o un nuevo patrón de error. Conservar el avance.
- [ ] Comparar el total de productos con el inventario elegible. Auditar todos los conflictos y una muestra adicional por tipo de variante. Retirar el grupo afectado cuando se detecte una contradicción.

**Se avanza cuando** no hay productos sin contabilizar y ningún pendiente aparece en el archivo. Cada fila se puede rastrear y se ha descartado duplicar variantes del PIM.

## 10. Publicar la versión y cerrar

- [ ] Validar el único CSV final con el contrato vigente. Registrar cantidad de productos por estado, filas, huella del archivo, versión y fecha. Mantener SQLite y el CSV en almacenamiento local controlado.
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
- **0.3** · Piloto real auditado y contrato de salida probado.
- **1.0** · Lote completo conciliado y aprobado. La fecha se determina tras medir el piloto.

Para cada cambio, crear una rama de alcance acotado, añadir una prueba de regresión y revisar el cambio antes de incorporarlo a la rama principal. Mantener datos reales fuera de Git y no ejecutar la IA real durante pruebas automáticas sin control de consumo.
