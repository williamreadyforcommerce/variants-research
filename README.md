# Variantes de Apollo

**Versión 0.2.1 · Validación previa del sitio oficial.** El flujo se ha comprobado con datos ficticios. El export local, la marca, los sitios, los SKU nuevos y el formato de importación del PIM quedan pendientes. El programa no consulta Drive ni escribe en el PIM.

[Reglas de variantes](reglas/variantes.json) · [Propuesta técnica](PROPUESTA.md) · [Roadmap de implementación](ROADMAP.md) · [Resultados de las pruebas](PRUEBAS.md)

## Instalación

Probado en Windows con Python 3.12. Desde la raíz del repositorio, crear un entorno virtual y activarlo. En PowerShell se puede usar directamente el ejecutable del entorno si la política del equipo impide la activación.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install --only-shell chromium
```

Solo se instalan pandas para lectura y Playwright para Chromium. El resto pertenece a la biblioteca estándar. SQLite no requiere servidor. Si el export local acordado es XLSX se añadirá openpyxl en la etapa del lector real.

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

El responsable identifica el dominio oficial en el perfil local. La comprobación técnica parte de esa autorización y no certifica por sí sola la propiedad del dominio. En `official_site`, configurar `catalog` con la URL HTTPS del catálogo, `brand_selector` con el selector del texto de marca, `product_selector` con el de los enlaces de producto y `product_prefix` con el directorio autorizado. El catálogo puede ser la portada si contiene los enlaces.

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

La ruta normal no usa el export hasta configurar el piloto. El [ejemplo de perfil](demo/profile.example.json) está desactivado y usa dominios ficticios. Cuando el responsable seleccione el archivo y la marca, crear una copia en `local/profile.json`, excluida de Git.

1. Comprobar primero el estado de optimización, la unidad de conteo y la estructura familiar. El lector actual acepta CSV UTF-8 con delimitador configurable y una fila por SKU seleccionado. El mapa `columns` requiere `sku`, `brand` y `model`. Admite `part` y `alternate` opcionales. Solo se envían a Codex la marca, el modelo, el número de parte si existe y la evidencia resumida. El SKU interno y el alterno se conservan localmente.
2. Fijar una sola vez la lista de 10 a 20 SKU del piloto en `pilot_skus`. La selección es estable y respeta el orden del perfil. Los SKU repetidos o ausentes detienen el proceso. El lote completo permanece deshabilitado.
3. En `sources`, autorizar la ficha `detail` y, si existe, la búsqueda oficial `search` con el marcador `{model}`. Las plantillas admiten también `{part}`. Definir `selector` para los enlaces y `prefix` para el directorio permitido del mismo origen. Se admiten hasta 40 enlaces distintos por búsqueda. Un exceso exige revisión del alcance. Una URL `secondary` opcional solo se ofrece una vez agotadas las oficiales.
4. Ajustar `table` y `table_keys` para una tabla en la que las dos primeras columnas sean modelo y referencia y las demás sean atributos. En JSON-LD se leen `ProductGroup.hasVariant` y `Product`. Se usa `variesBy` cuando existe o `attributes` para identificar campos en la ficha y en `additionalProperty`. En su ausencia se examinan color, talla, material y patrón si están explícitos. Probar la estructura del sitio antes de habilitarlo.
5. Cuando el alcance y el tratamiento de datos estén validados, activar `approved_pilot` y conservar `reviewer` como `codex-chatgpt`. Ejecutar `python main.py --input "ruta/al/export.csv" --brand "Marca" --limit 15`. Este modo hace consultas externas y usa la cuota de ChatGPT. La demostración integrada sigue siendo local.

**Límites.** El navegador procesa HTML estático sin scripts, redirecciones ni recursos auxiliares. No se han probado sitios reales. El adaptador para controles dinámicos o PDF depende de la primera marca. Para XLSX habrá que verificar el formato e incorporar openpyxl. La reconciliación de padres e hijos existentes y la plantilla definitiva se acordarán con el export. El CSV actual es solo de prueba.

Los datos reales, archivos de estado y credenciales permanecen fuera del repositorio. Antes de publicar una versión se revisan los archivos y se ejecutan las pruebas desde un clon limpio.
