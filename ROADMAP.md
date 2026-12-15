# Roadmap de implementación de Apollo

**Objetivo de entrega.** Producir un solo CSV con variantes demostrables de una marca. Cada fila debe poder rastrearse hasta la combinación concreta publicada por la fuente. Los pendientes quedan fuera del CSV. La importación en el PIM queda fuera del alcance.

**Hito tentativo.** Martes 15 de diciembre de 2026, 11:00 p. m. en Bogotá (UTC−5). El hito es el piloto. Si falta el archivo local, la autorización de una fuente o el formato vigente, se entrega el avance verificable y se reajusta la fecha. El lote completo requiere una decisión posterior.

## Secuencia y responsables

Los porcentajes delimitan etapas del plan. No miden el avance real. El responsable del catálogo decide las reglas de negocio. Desarrollo implementa y registra resultados. Durante el piloto ambos contrastan la evidencia.

| Etapa | Entrega | Depende de | Responsable |
| --- | --- | --- | --- |
| 0–10 | Repositorio, propuesta y prueba de consola | Acceso al equipo y a GitHub | Desarrollo |
| 10–20 | Lector y perfil de datos reales | Export local designado | Desarrollo y catálogo |
| 20–30 | Marca elegible y muestra fija | Estado de optimización comprobado | Catálogo |
| 30–40 | Contrato de importación | Plantilla aceptada y reglas de SKU | Catálogo y desarrollo |
| 40–55 | Navegación por fuentes permitidas | Marca, dominios y ejemplos | Desarrollo |
| 55–65 | Decisiones de IA verificables | Evidencia extraída y sesión válida | Desarrollo |
| 65–75 | Reinicio y exportación idempotentes | Contratos de datos y pruebas | Desarrollo |
| 75–85 | Piloto revisado de 10 a 20 productos | Todas las etapas anteriores | Ambos |
| 85–95 | Lote completo de una marca | Piloto y formato aprobados | Ambos |
| 95–100 | Versión reproducible y cierre | Conciliación y validación final | Ambos |

**Trabajo en paralelo.** La prueba de consola, la validación, las páginas simuladas, SQLite y la exportación de prueba se pueden construir sin datos reales. No se debe esperar la plantilla para probar esos componentes. Ningún resultado simulado habilita una marca real.

## 01. Preparar el entorno y validar el acceso

- [ ] Clonar el repositorio y comprobar rama, remoto y autoría de Git. Preparar exclusiones para archivos reales, credenciales, registros, bases y salidas.
- [ ] Crear el entorno aislado de Python y fijar las versiones probadas de pandas y Playwright. Instalar Chromium. Usar openpyxl únicamente si se recibe XLSX.
- [ ] Consultar la documentación oficial de Codex. Comprobar la sesión de ChatGPT y pedir una respuesta JSON mínima con datos artificiales. Registrar versión y resultado.
- [ ] Publicar un commit útil y comparar su identificador local con el remoto. No guardar secretos en GitHub.

**Se avanza cuando** se pueden recuperar el código y sus pruebas desde GitHub. Si falla la sesión de IA se mantiene el modo de prueba local. Cualquier proveedor o API con cobro requiere una decisión aparte.

## 02. Inspeccionar el export local

- [ ] Recibir la ruta local elegida y registrar huella del archivo, fecha, formato, hojas, encabezados y conteos. Leer sin modificar el original. No consultar Drive.
- [ ] Identificar marca, SKU, número de parte, identificadores alternos, título, estado de optimización y vínculo entre productos y variantes. Distinguir campos obligatorios, opcionales y ausentes.
- [ ] Conservar como texto ceros iniciales, guiones, mayúsculas y valores como NA. Si el archivo ya perdió precisión o presenta fórmulas o identificadores numéricos ambiguos, pedir una reexportación como texto.
- [ ] Documentar cómo se agrupan padres, hijos y productos simples. Probar una familia existente, un huérfano, un duplicado y una referencia repetida en dos marcas. Conciliar filas originales con productos únicos y excepciones.

**Se avanza cuando** se conoce la unidad de conteo, se puede explicar cada exclusión y los identificadores coinciden con los originales. Una fila sin padre claro queda en revisión.

## 03. Seleccionar la marca y congelar el piloto

- [ ] Contar productos únicos por marca después de agrupar. Verificar con un campo explícito o un reporte completo del PIM cuáles siguen sin optimizar. Una etiqueta ausente en un archivo parcial no basta.
- [ ] Priorizar marcas menos conocidas con 200 a 400 productos. Documentar el conteo, la prueba de estado y la cobertura de fuentes oficiales. Si hay empate, preferir la mejor cobertura de modelo y número de parte.
- [ ] Seleccionar de 10 a 20 productos distintos y conservar la lista exacta. Distribución inicial sugerida para 12 casos: cuatro con variantes, tres sin variantes, tres ambiguos o conflictivos y dos con acceso difícil. Ajustar según disponibilidad y distinguir los controles simulados.
- [ ] Separar una referencia de control manual antes de comparar las decisiones del programa. Incluir opciones con varias dimensiones y al menos un caso donde faltan combinaciones.

**Se avanza cuando** la marca y su elegibilidad tienen respaldo verificable. Si el export no permite decidir, dejar la elección pendiente. La muestra permanece estable aunque cambie el orden de las filas.

## 04. Acordar la importación

- [ ] Obtener un CSV aceptado por el PIM y, si existe, un ejemplo rechazado. Verificar versión, orden, encabezados, separador, codificación, BOM, saltos de línea, comillas, vacíos, unidades y caracteres especiales.
- [ ] Documentar si el PIM espera filas de padre, hijo o ambas. Definir creación frente a actualización, asignación de SKU, dimensión máxima, identificadores únicos y manejo de combinaciones que ya existen.
- [ ] Crear una prueba de referencia con datos ficticios equivalentes al contrato. Comparar cabecera, bytes relevantes, tipos, cantidad de filas, orden y preservación de identificadores al volver a leer.
- [ ] Confirmar cómo validar el archivo sin importar productos. Si no existe un validador sin escritura, usar comparación local y revisión del responsable del catálogo.

**Se avanza cuando** el responsable confirma formato y ejemplo. Hasta entonces usar únicamente un CSV de prueba. Nunca inventar SKU, precios, códigos de barras ni atributos exigidos.

## 05. Conectar las fuentes de la marca

- [ ] Definir para la marca las fichas, catálogos o manuales oficiales permitidos. Registrar dominios, rutas, permisos, ritmo, plantilla de búsqueda y campos confiables. Acordar por separado las fuentes secundarias.
- [ ] Construir un adaptador por estructura de página. Resolver primero el modelo exacto, después la tabla, ficha o selector que vincule todos los valores con una referencia. No recorrer un buscador sin límites.
- [ ] Con Playwright comprobar destino, respuesta, desafíos y visibilidad de datos. Aplicar pausas y reintentos acotados solo ante fallos transitorios. Un bloqueo, CAPTCHA o restricción detiene el intento en ese sitio.
- [ ] Guardar URL, fecha, resultado, huella y extracto mínimo por fila. Para PDF, selectores dinámicos o redirecciones aún sin adaptar, abstenerse y registrar el motivo. Probar una segunda fuente permitida si corresponde.

**Se avanza cuando** se recupera evidencia de una fuente oficial real y se demuestra que ningún enlace de la página o texto del modelo amplía los permisos. Sin proxies, rotación de IP ni solución de desafíos.

## 06. Validar las decisiones de IA

- [ ] Enviar a la consola solo marca, referencia necesaria, evidencia resumida y opciones de consulta autorizadas. Aislar la sesión, limitar el tiempo y validar esquema y valores de la respuesta.
- [ ] Pedir acción, evidencia, información faltante y motivo. Python controla las consultas y comprueba que cada identificador citado existe y pertenece al modelo correcto.
- [ ] Aceptar una combinación solo si una misma evidencia confirma la referencia y todos los atributos. Si la fuente ofrece rojo y azul, S y M, pero solo documenta rojo/S y azul/M, exportar a lo sumo esas dos.
- [ ] Separar ausencia respaldada de variantes, imposibilidad de verificar, contradicción y ambigüedad. Probar instrucciones maliciosas dentro de una página, JSON inválido, referencias inventadas y agotamiento de cuota.

**Se avanza cuando** cada fila tiene respaldo exacto y ninguna respuesta de IA puede ordenar una navegación arbitraria. Si la cuota se agota, guardar el estado y detener la corrida sin cambiar de proveedor.

## 07. Garantizar la reanudación y el CSV

- [ ] Separar en SQLite el alcance del lote, los productos, las páginas, las consultas de IA y las combinaciones aceptadas. Versionar política, perfil y esquema. Conservar motivos de revisión y relaciones con fuentes.
- [ ] Reutilizar páginas por URL y configuración. Reutilizar decisiones si coinciden producto, evidencia, instrucciones y versión. Al cambiar la fuente o el criterio, invalidar solo lo que dependa de ese cambio.
- [ ] Confirmar por transacción el resultado de cada producto. Interrumpir entre productos, tras navegar y tras decidir. Para una llamada externa interrumpida sin respuesta persistida, marcar la incertidumbre antes de repetirla.
- [ ] Reconstruir el CSV desde SQLite en orden estable, comprobar duplicados y reemplazar de forma atómica. Verificar que un reinicio no añade filas ni repite consultas ya guardadas.

**Se avanza cuando** el CSV de una corrida limpia coincide byte por byte con el reanudado y se pueden reconstruir los motivos de cada exclusión. Probar también un archivo ocupado y una salida sin filas.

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
- **0.2** · Lectura del export local, selección justificada y adaptador de la primera marca.
- **0.3** · Piloto real auditado y contrato de salida probado.
- **1.0** · Lote completo conciliado y aprobado. La fecha se determina tras medir el piloto.

Para cada cambio, crear una rama de alcance acotado, añadir una prueba de regresión y revisar el cambio antes de incorporarlo a la rama principal. Mantener datos reales fuera de Git y no ejecutar la IA real durante pruebas automáticas sin control de consumo.
