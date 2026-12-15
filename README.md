# Variantes de Apollo

El programa investiga referencias en sitios oficiales y prepara familias de Apollo en un CSV de prueba. El ensayo individual confirmó dos variantes en una ficha Magento. El piloto de 10 a 20 productos y la validación del CSV con el PIM siguen pendientes. [Estado del proyecto](ROADMAP.md)

## Familias en el CSV de prueba

El ensayo XLSX genera un CSV de prueba por familia confirmada con los encabezados y el orden del export. Cada fila lleva el mismo Slug. El parent conserva Title y Brands. Las opciones y los identificadores quedan vacíos en el parent. La primera hija recibe los identificadores y datos de retail del single. Cada hija nueva lleva su referencia y opciones verificadas. Los SKU y códigos de barras desconocidos siguen vacíos. El título de una hija nueva usa los valores de opción, unidos provisionalmente con ` / ` si hay dos o tres.

Para aplicar un informe confirmado a un single o a una familia existente sin navegar de nuevo, use las rutas de sus archivos locales.

```powershell
python main.py --input files/export.xlsx --report runs/ensayo/informe.json
```

El programa selecciona la familia por marca y referencia de origen, conserva sus filas y agrega las combinaciones nuevas al final. Solo incluye la familia investigada en el CSV. Los conflictos entre referencias, nombres de opciones o combinaciones detienen la salida. El informe debe proceder de una investigación local de confianza.

Si hay columnas adicionales, indique `--fields local/fields.json` con un objeto como `{"Description":"parent","Price":"retail"}`. Use los encabezados exactos del archivo. Los datos de retail se trasladan solo al hijo original. El ejemplo del PIM no incluye precios. Aún falta acordar la asignación de nuevos SKU y el contrato de importación.

## Probar una referencia local

```powershell
python main.py --input files/prueba.xlsx
```

Se necesita una hoja con encabezados y una fila. Brands, SKU, Part Numbers y Title deben ser texto y las opciones deben estar vacías. openpyxl permite comprobar tipos y fórmulas. Beautiful Soup permite analizar de nuevo el HTML sin abrir el sitio. El archivo permanece local.

Python comprueba marca y título de una ficha enlazada, lee referencias, controles y tablas y busca datos JSON-LD. También lee configuraciones Magento con referencias y opciones enlazadas por identificador interno, sin ejecutar JavaScript. Busca la referencia pública y compara hasta tres fichas por modelo. El ensayo admite siete lecturas, incluidos hasta tres saltos por redirección HTTPS al mismo servidor, sin reintentos.

Cada servidor tiene una pausa mínima de seis segundos desde el final de la visita anterior. SQLite coordina las ejecuciones locales. Un bloqueo o desafío detiene el servidor durante al menos 24 horas. El ensayo conserva las páginas y paradas durante 24 horas. Para revalidar el XLSX original de una fila se puede añadir `--refresh --gap 10`. El intervalo admite de 6 a 120 segundos y la actualización respeta las pausas del servidor. El archivo con las variantes completadas es un resultado y queda fuera del lector de una fila.

La IA descubre el sitio y revisa evidencia compacta. Si la muestra pasó la validación pero la investigación resulta insuficiente, puede buscar en el índice público por dominio y número de parte. Python compara descripciones con diferencias numéricas reconocidas. Una cita indexada solo genera candidatos en informe.json. El código 2 indica revisión o error. El CSV de ensayo solo recibe referencias validadas. Los resultados quedan en runs, fuera de Git.

## Buscar y comprobar una marca sin archivo

```powershell
python main.py --brand "Nombre de la marca"
```

Con la sesión de ChatGPT activa, Codex utiliza [búsqueda web en vivo](https://developers.openai.com/codex/config-reference/) solo para descubrir el sitio por nombre. No se envían SKU en este paso. Se pide distinguir homónimos, fabricantes, distribuidores y marketplaces. La IA propone portada, catálogo, una ficha enlazada y una referencia externa con justificación. Python exige enlaces HTTPS coherentes y otro dominio para la referencia. La verificación del contenido de esa referencia queda a cargo de la IA.

Playwright contrasta el nombre en el catálogo, sus enlaces y hasta tres fichas. El comando no procesa SKU. Devuelve código 0 al aprobar el sitio o 2 si hace falta revisión. El candidato se reutiliza durante 24 horas. El informe, los enlaces y los motivos quedan en las tablas discoveries e inspections de runs/discovery.sqlite3. Los estados candidate y approved distinguen un dominio propuesto de un catálogo apto para investigar.

[Reglas de variantes](reglas/variantes.json) · [Propuesta técnica](PROPUESTA.md) · [Roadmap de implementación](ROADMAP.md) · [Resultados de las pruebas](PRUEBAS.md)

## Instalación

Probado en Windows con Python 3.12. Desde la raíz del repositorio, crear un entorno virtual y activarlo. En PowerShell se puede usar directamente el ejecutable del entorno si la política del equipo impide la activación.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install --only-shell chromium
```

El archivo requirements.txt fija pandas para construir y verificar el CSV, openpyxl para leer XLSX, Beautiful Soup para interpretar HTML y Playwright para navegar con Chromium. SQLite guarda el estado local.

## Ejecutar en un comando

```powershell
python main.py --input "demo/products.csv" --brand "Marca Demo" --limit 15
```

La prueba usa las páginas HTML de `demo/` mediante interceptación local de Playwright y un clasificador simulado reproducible. No necesita cuenta ni Internet tras la instalación. La muestra tiene 15 productos. Repetir el comando con la misma entrada y reglas recupera el estado guardado.

Al finalizar se muestra el resumen y la ruta a `runs/<huella>/`. Allí quedan dos archivos.

- **variantes_de_prueba.csv** contiene exclusivamente combinaciones admitidas por el validador. No importar. Para revisar los ceros iniciales, abrir como texto o importar las columnas como texto.
- **estado.sqlite3** conserva `policy` con el texto, la versión y la huella SHA-256 de las reglas, `products` con el estado, el motivo y la secuencia de consultas, `cache` con solicitudes y respuestas de página o decisión y `variants` con los valores aceptados antes del control de colisiones. El CSV incluye únicamente productos cuyo estado final sea `confirmed`.

Para reanudar, repetir el mismo comando. Si cambia el conjunto de productos, el código de validación, las fuentes o el perfil de la prueba, se usa otra carpeta. En esta versión la caché se comparte dentro del mismo alcance. Una llamada interrumpida sin respuesta persistida queda en revisión para impedir una repetición accidental. Ejecutar una sola instancia por carpeta.

## Antes del primer SKU

El piloto sin `official_site` ejecuta la búsqueda automáticamente. Python deriva el directorio de producto de la ficha propuesta y exige que la categoría la enlace en el mismo origen. Selecciona enlaces del índice por coincidencia del modelo o número de parte con el texto o la ruta y contrasta los identificadores en las fichas. No encontrar el modelo en esa categoría implica revisión. Los perfiles anteriores con `official_site` y `sources` conservan el modo manual opcional.

Playwright contrasta la marca y abre hasta tres fichas distintas del mismo origen. Debe encontrar al menos una y reconocer en cada muestra modelo, referencia y estructura de presentación. Distingue tablas HTML, grupos JSON-LD y fichas individuales. Entrega a la IA un resumen de métodos y opciones observados. Cada SKU sigue necesitando evidencia propia.

Una marca diferente, una fuente oficial de otro dominio, un catálogo vacío, un bloqueo o una ficha no interpretable detienen el lote antes de las consultas por SKU y de la exportación. Consultar `SELECT checked_at,status,report FROM brand_validation ORDER BY id DESC` en el SQLite indicado. Un nuevo intento repite una comprobación fallida. Al reanudar el mismo lote validado se reutilizan la aprobación y las fichas leídas. Cambiar el perfil o las reglas inicia otra comprobación.

## Cómo se aplican las reglas

El programa carga [reglas/variantes.json](reglas/variantes.json) una vez al iniciar cada corrida. La sesión de Codex recibe el mismo texto en cada consulta antes de los datos de la web. SQLite conserva una copia para reproducir la decisión. La memoria pertenece al proyecto y no depende del historial de conversaciones.

1. **Extracción directa.** Se aceptan combinaciones completas de una tabla oficial con referencia y modelo o de variantes explícitas de un grupo JSON-LD. No se construyen productos cartesianos de listas separadas.
2. **Extracción por modelo.** Si la ficha individual no presenta opciones agrupadas, la IA puede solicitar la búsqueda oficial del modelo. Python sigue los enlaces permitidos del resultado, deduplica las URL y reúne las fichas antes de la decisión. Exige coincidencia de marca y modelo, al menos dos fichas y referencias distintas. Si hay MPN de origen, debe estar en el grupo. Los atributos iguales en todas las fichas individuales se excluyen de las dimensiones diferenciadoras.
3. **Control de salida.** Cada variante conserva de uno a tres pares `Variant Option` y `Variant Value`. Cuatro colores son cuatro valores de una opción. Cuatro opciones quedan en revisión sin cortar la cuarta, incluso cuando la IA pide confirmar el grupo. Una referencia contradictoria, un valor faltante o nombres incompatibles excluyen el conjunto. Los pares libres del CSV se dejan vacíos.
4. **Evidencia.** En SQLite, `variants.method` registra `direct` o `model`, `options` contiene los pares y `evidence` contiene las citas que se pueden resolver en las solicitudes de decisión y en la traza del producto.

Para ampliar los criterios, editar las instrucciones en el JSON, aumentar la versión y añadir casos de regresión. Modificar el contenido genera un alcance nuevo, aunque se haya olvidado cambiar la versión. El intervalo de una a tres opciones está protegido por Python y SQLite. Una regla nueva que deba bloquear la exportación de manera determinista requiere también su comprobación en Python.

## Inspeccionar un caso

En SQLite se puede seguir el rastro desde un SKU hasta el extracto y la respuesta que justifican su estado.

```sql
SELECT p.sku, p.status, p.reason, c.kind, c.request, c.response
FROM products AS p
JOIN json_each(p.trace) AS step
JOIN cache AS c ON c.key = coalesce(
  json_extract(step.value, '$.page'), json_extract(step.value, '$.decision')
)
WHERE p.sku = '0010'
ORDER BY step.key;
```

## Validar la versión

```powershell
python -m pip check
python -m unittest discover -s tests -v
```

Las pruebas no invocan Codex. Para validar el adaptador de consola de forma independiente, `python comprobar_codex.py` envía **un caso ficticio** con dos fichas independientes a la sesión de ChatGPT existente. Consume uso de esa sesión y requiere conexión. Rechaza una sesión de clave API. No está incluido en las pruebas automáticas.

## Preparación de la futura prueba con archivo local

El [ejemplo de perfil](demo/profile.example.json) está desactivado y no requiere dominios. Para el piloto con archivo se usa `local/profile.json`, excluido de Git.

1. Comprobar primero el estado de optimización, la unidad de conteo y la estructura familiar. El lector actual acepta CSV UTF-8 con delimitador configurable y una fila por SKU seleccionado. El mapa `columns` requiere `sku`, `brand` y `model`. Admite `part` y `alternate` opcionales. Solo se envían a Codex la marca, el modelo, el número de parte si existe y la evidencia resumida. El SKU interno y el alterno se conservan localmente.
2. Fijar una sola vez la lista de 10 a 20 SKU del piloto en `pilot_skus`. La selección es estable y respeta el orden del perfil. Los SKU repetidos o ausentes detienen el proceso. El lote completo permanece deshabilitado.
3. Dejar sin definir `official_site` y `sources` para el descubrimiento automático. El índice cubre hasta 500 enlaces del catálogo visible y admite hasta seis candidatos por producto. No cubre automáticamente todas las categorías del fabricante.
4. Ajustar `table` y `table_keys` para una tabla en la que las dos primeras columnas sean modelo y referencia y las demás sean atributos. En JSON-LD se leen `ProductGroup.hasVariant` y `Product`. Se usa `variesBy` cuando existe o `attributes` para identificar campos en la ficha y en `additionalProperty`. En su ausencia se examinan color, talla, material y patrón si están explícitos. Probar la estructura del sitio antes de habilitarlo.
5. Cuando el alcance y el tratamiento de datos estén validados, activar `approved_pilot` y conservar `reviewer` como `codex-chatgpt`. Ejecutar `python main.py --input "ruta/al/export.csv" --brand "Marca" --limit 15`. Este modo hace consultas externas y usa la cuota de ChatGPT. La demostración integrada sigue siendo local.

**Cobertura del lector.** El ensayo XLSX interpreta HTML estático, JSON-LD y selectores Magento con una correspondencia explícita entre opciones y referencias. Puede seguir hasta tres redirecciones HTTPS validadas del mismo servidor. Las fichas que requieren ejecutar JavaScript o interpretar un PDF quedan pendientes de adaptación.

Los datos reales, archivos de estado y credenciales permanecen fuera del repositorio. Antes de publicar una versión se revisan los archivos y se ejecutan las pruebas desde un clon limpio.
