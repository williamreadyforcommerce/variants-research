# Variantes de Apollo

Los SKU de las variantes que entran en un parent, nuevas o traídas de otro producto, siguen la base `APL` de seis dígitos y el estilo de sus hermanas (`-N` o `-VN`), desde el mayor consecutivo y sin colisiones en el archivo. Un single `APL123456` convertido en parent usa `APL123456-V1`, `APL123456-V2`, etc.; su fila parent queda sin SKU y con `Re-Create`. Solo conserva su SKU la variante que ya estaba en ese parent; el SKU anterior de una trasladada queda en su fila `Delete`. Un formato ambiguo queda intacto para revisión.

La búsqueda usa part number y barcode literal disponible. Si no se identifica el producto en la web oficial, queda `not_found`, `No Change` y pendiente de otra validación futura. Un bloqueo o error técnico no acredita ausencia.

## Entregas de resultados · 0.2.26

La carpeta de cada export muestra solo tres hojas, cada una en CSV y Excel con los mismos valores. Se actualizan en cada reconstrucción, sin consultar a Codex:

- `catalogo_propuesto`: el catálogo entero, con lo resuelto y lo que falta por investigar.
- `resultados_completos`: resultados completos respaldados por evidencia, incluidas altas de variantes y productos sin cambios. Conserva `Action` e `Information source` y retira `Status` y `Status Detail`. No exige convertir automáticamente el Status interno en validated.
- `requieren_revision`: no encontrados, conflictos, rechazos y propuestas que requieren decisiones, como separar un grupo por sugerencia de la IA. Conserva estado, notas y `Information source`. Si faltan enlaces, nombres de opción por revisar o una aprobación quedó obsoleta, se explica aquí.

Los archivos internos del programa están en la subcarpeta `datos`; no hace falta abrirlos. Si una hoja está abierta en Excel, la corrida continúa, avisa y actualiza esa hoja en la siguiente reconstrucción.

Los enlaces están en `Information source`, separados por saltos de línea cuando hay varios. Las variantes enlazan su evidencia concreta; los parents reúnen los enlaces de sus hijas. Las búsquedas sin coincidencia conservan el enlace consultado. Las notas explican el resultado sin acumular URLs. Los productos todavía sin investigar quedan fuera de `resultados_completos` y `requieren_revision`, y continúan pendientes.

La clasificación conserva casos completos: una conversión, separación o traslado mantiene juntas todas sus filas, incluidas las `Delete` y sus altas de destino. Los dos archivos no reparten un mismo caso. La propuesta completa CSV/Excel y la auditoría siguen guardadas como archivos internos; el portal muestra las dos entregas en el resumen de resultados. Las acciones siguen siendo una propuesta local, sin importación al PIM.

## Portal de terminal

Desde la raíz del proyecto:

```powershell
npm run variants-research
```

El lanzador usa automáticamente el Python de `.venv`. No necesita `npm install` ni dependencias Node adicionales. Se requiere Node 18 o posterior y el entorno Python descrito en Instalación. También admite `npm run portal` o `python -m variants_research.portal` con el entorno activado.

El panel muestra los XLSX/CSV de `files/` en orden alfabético, sus filas y marcas, los informes vinculados y los lotes guardados. Debajo ofrece las opciones por defecto, que se ejecutan al pulsar la tecla, sin Enter:

| Tecla | Acción |
| --- | --- |
| `1` | Script sin IA |
| `2` | Script con IA asistente |

Después se elige el archivo, si hay varios, y el alcance: `1` todos los pendientes o `2` lote. El lote acepta Enter para 20 o una cantidad personalizada. Escribe `salir` para cerrar. Para otras gestiones usa texto: `revisar`, `resultados`, `estado`, `roadmap` o una petición. Los fallos de Codex pausan la asistencia y conservan sus tareas; la investigación no espera al modelo.

Cuando las variantes de un parent tienen ficha oficial pero ninguna publica opciones, Codex opina si cada una corresponde al grupo. Si corresponde, queda en `No Change`; si no, la propuesta la pasa a un single propio con todos sus datos. Ante la duda no se cambia nada. Un grupo confirmado pasa solo a `resultados_completos.csv`; una separación cambia el catálogo y espera tu decisión en `requieren_revision.csv`. Escribe `revisar` en el portal para aprobarla o rechazarla. Los demás resultados demostrados no necesitan aprobación individual: comprueba una muestra antes de importar.

**Familias con más de tres opciones.** El catálogo admite tres. Si la web oficial publica más, la familia sigue en un solo parent: la IA elige qué opciones se leen mejor juntas y Python une sus valores, por ejemplo `Gypsy Only - 12V`. No se elimina ninguna opción, valor ni variante. Python rechaza la unión si alguna variante pierde un valor o dos quedan iguales. Hasta tener una respuesta válida, la familia completa espera en `requieren_revision`.

Los nombres de opción publicados por la marca pueden ser genéricos, como `Variant`. Codex propone uno más claro (`Buttons`) y Python solo acepta un cambio de nombre seguro: los valores y las referencias no cambian, y los grupos que ya aprobaste no se tocan. En la línea de comandos es `--clarify-options`.

La opción sin IA requiere que el sitio oficial de la marca ya se haya localizado una vez con Codex. Solo confirma familias cuya ficha vincula cada referencia con sus opciones; el resto sigue pendiente con su motivo. Todo queda igualmente para revisión. Al terminar se muestra un resumen en lenguaje llano; `--json` devuelve el detalle técnico. En la línea de comandos es `--local`, junto a `--investigate-export` o `--run-mixed-pilot`.

También puedes escribir una petición y pulsar Enter, por ejemplo:

- «¿Qué podemos hacer con el primer archivo?»
- «Continuemos con los productos faltantes del primer archivo».
- «Muéstrame el resultado del primer archivo».
- «Comprueba la marca Lewmar».
- «Ejecuta la demostración».
- «¿Qué falta en el roadmap?»

La guía interpreta la petición con Codex y el contexto local. Si falta información, pregunta en el siguiente turno. Si existe una acción compatible, ejecuta el motor y muestra el resultado y las rutas generadas. No pide confirmar de nuevo cada operación. Ofrece ensayo individual XLSX, inspección y reconstrucción de exports mixtos, investigación del siguiente producto/familia del export, piloto CSV configurado, comprobación de marca, demostración y consultas de estado. Si un ensayo individual ya está confirmado, ofrece su resultado y la reconstrucción local; la revalidación de páginas es una acción explícita del menú.

Los CSV/XLSX con las columnas completas del sample usan el flujo de export mixto descrito más abajo. El portal distingue singles y parents, vincula evidencia y ofrece investigar un producto por paso o preparar una muestra técnica fija de 10–20 productos. Los demás XLSX conservan el lector de un single y sus comprobaciones. El piloto CSV anterior conserva su perfil `local/profile.json`; la muestra mixta usa un manifiesto local. El recorrido completo de pendientes está disponible desde 0.2.21; su aceptación real y conciliación final siguen pendientes del roadmap.

Comandos dentro del portal:

| Comando | Función |
| --- | --- |
| `menú` | Elegir una acción disponible por número sin consultar la IA |
| `estado` | Actualizar archivos, informes y contadores de lotes |
| `resultados` | Consultar informes locales, incluso de entradas que ya no están en `files/` |
| `roadmap` | Leer los pendientes reales de `docs/ROADMAP.md` |
| `sesión` | Volver a comprobar la conexión con ChatGPT |
| `ayuda` | Consultar capacidades y límites |
| `salir` | Cerrar el portal |

La navegación local no consume cuota. Cada instrucción libre se interpreta con la sesión de Codex/ChatGPT y la investigación también consume su uso disponible. El portal envía nombres de archivos, marcas, recuentos, estado resumido, la petición y hasta ocho mensajes recientes; no envía filas ni SKU internos para decidir qué acción ejecutar. La investigación conserva el tratamiento de datos documentado para el motor. El historial breve del portal queda en `runs/state/portal/session.json`, excluido de Git. No hereda esta conversación de ChatGPT: reconstruye el contexto con archivos, resultados y su propio historial.

**Conexión de la suscripción.** Se reutiliza la autenticación guardada de Codex CLI con ChatGPT. Se comprueba `login status`, se rechaza el acceso por clave API y se excluyen del proceso las variables de claves API y tokens de acceso. La interfaz no copia credenciales. La [autenticación oficial de Codex](https://developers.openai.com/codex/auth) admite acceso por suscripción y [`codex exec`](https://developers.openai.com/codex/noninteractive) permite respuestas con esquema JSON para scripts.

Si no hay sesión, ejecuta `codex login` con la misma cuenta y vuelve al portal con `sesión`. En Windows se busca también el ejecutable instalado por la app de Codex y el binario nativo del paquete npm. Si necesitas indicar otro ejecutable, usa una ruta nativa, sin argumentos:

```powershell
$env:VARIANTS_CODEX_BIN = 'C:\ruta\a\codex.exe'
npm run variants-research
```

Si `codex` no está en PATH, también puedes iniciar la sesión con `& $env:VARIANTS_CODEX_BIN login`. `VARIANTS_PYTHON` permite elegir otro ejecutable de Python. No se realiza ninguna consulta al modelo solo por abrir el portal.

Para revisar el inventario o explorar el menú sin consultas externas:

```powershell
npm run variants-research -- --status
npm run variants-research -- --offline
```

`Ctrl+C` cierra el portal e interrumpe el motor activo. El piloto recupera los productos persistidos al repetir la misma operación y el mismo alcance, incluidos los que quedaron en revisión: no los vuelve a investigar automáticamente. El ensayo individual reutiliza páginas y decisiones vigentes y puede repetir consultas al caducar la caché. Los bloqueos del sitio mantienen sus pausas. Solo puede abrirse un portal por proyecto a la vez; no ejecutes en paralelo `variants_research.main` sobre la misma corrida.

La IA devuelve un identificador de acción; Python valida el esquema y construye los argumentos a partir del registro local. La guía no recibe herramientas de shell ni genera comandos ejecutables. Todas las salidas siguen siendo archivos de prueba, sin importación al PIM.

El programa investiga referencias en sitios oficiales y prepara familias de Apollo en un CSV de prueba. El ensayo individual confirmó dos variantes en una ficha Magento. El piloto de 10 a 20 productos y la validación del CSV con el PIM siguen pendientes. [Estado del proyecto](docs/ROADMAP.md)

## Export mixto: singles, parents y reorganización sin pérdida

La regla permanente está en `reglas/variantes.json`, versión 1.10. Todo export recibido se considera sin optimizar ni investigar. No se exige una etiqueta de optimización ni se toma un Status o Action del archivo como prueba de validación. Un export puede mezclar singles y parents con hijas. Su pertenencia por Slug se contrasta con evidencia oficial. El contrato de `Action` se valida en Python.

- El propio single que se convierte en parent conserva su fila, Slug, Brands y campos de parent con `Re-Create`. Si su título contiene la referencia o un valor de una sola variante, pasa a `Marca - nombre oficial de la familia`; un título general se conserva. Sus datos core pasan a una primera hija `New Product` inmediatamente debajo, conservando referencia, barcode y retail, con SKU derivado de la base original más `-V` y consecutivo. Las demás hijas nuevas van después. No queda una fila `Delete` del single convertido ni se crea otro parent debajo.
- Un parent compatible conserva las hijas que no cambian con `No Change` y recibe las referencias nuevas con `New Product`. Una variante que sigue en el mismo parent y necesita una corrección se actualiza en su propia fila con `New Product`, conservando SKU, referencia y código de barras; el parent lleva `Re-Create`. Nunca se borra para volver a agregarla en el mismo parent.
- Un parent mal agrupado puede separarse con evidencia oficial suficiente. Las variantes trasladadas mantienen la fila original `Delete` y otra fila `New Product` en el grupo correcto. El parent donante lleva `Re-Create` si conserva hijas o recibe reemplazos, o `Delete` si queda vacío. No se separa por parecido del título ni por diferencias de opciones sin evidencia.
- Si la misma familia oficial ya está representada por varios singles, solo el single elegido como parent se convierte con `Re-Create`. Los otros singles absorbidos permanecen intactos con `Delete` y tienen filas nuevas de variante en el destino, manteniendo referencia, códigos de barras y retail, con el siguiente SKU del parent de destino. Los títulos nuevos de variantes se forman con los valores de opción. Los campos de parent incompatibles quedan para revisión.
- Un grupo sin evidencia completa, con referencias contradictorias, huérfanos o duplicados conserva todas sus filas intactas. Las columnas adicionales se conservan y requieren un mapa `--fields` antes de reorganizarlas.

Toda salida tiene una columna `Action`, creada si falta y conservada en su posición si ya existe. Solo admite `New Product`, `Delete`, `No Change` y `Re-Create`; el vacío identifica investigación pendiente. Nunca se usa `No Change` para afirmar que un producto no investigado fue validado. Las referencias/SKU pueden aparecer en una fila `Delete` y otra `New Product`: solo puede haber una instancia activa de cada referencia de una marca y de cada SKU creado. Estas acciones son un plan local y no se ejecutan sobre el PIM.

En el portal puedes escribir «Analiza el primer producto del primer archivo», «Revalida en la web el primer producto», «Reintenta la revisión del primer producto» o «Continúa con el siguiente producto pendiente». Primer producto y siguiente pendiente son acciones diferentes. También están disponibles en `menú`. `resultados` muestra el plan, el Excel, el CSV y la trazabilidad. La inspección y reconstrucción desde el menú no llaman a la IA; las instrucciones libres sí usan una consulta de interpretación.

Equivalentes directos, usando la ruta de tu archivo:

```powershell
python -m variants_research.main --input "files/export.csv" --inspect-export
python -m variants_research.main --input "files/export.csv" --reconcile-export
python -m variants_research.main --input "files/export.csv" --investigate-export --slug "slug-exacto"
python -m variants_research.main --input "files/export.xlsx" --investigate-export --product-number 1
python -m variants_research.main --input "files/export.xlsx" --investigate-export --product-number 1 --refresh
python -m variants_research.main --input "files/export.xlsx" --investigate-export --product-number 1 --retry-review
```

La investigación trata un solo producto/familia, hasta 20 referencias existentes. Busca por referencia pública usando el motor actual, comparte páginas dentro del alcance y reutiliza informes confirmados. El SKU interno no se usa como búsqueda. Los resultados se guardan tras cada referencia. `--retry-review` permite repetir de forma explícita un intento en revisión o interrumpido; `--refresh` revalida incluso si hay evidencia confirmada. Se mantienen las pausas y bloqueos del servidor. El estado del producto solicitado se informa separado del número de pendientes del catálogo; un producto completado devuelve código 0 aunque otros sigan pendientes. La cobertura web mantiene los límites del lector; no convierte una ficha sin variantes visibles en configuración única demostrada.

Cada alcance se guarda en `runs/exports/export-<huella>/`. Las tres hojas quedan a la vista y el resto en `datos/`:

| Archivo | Contenido |
| --- | --- |
| `original.csv` / `original.xlsx` | Copia exacta del archivo recibido |
| `fuente.json` | Todas las columnas y filas originales como texto |
| `inventario.json` | Huella, fechas, conteos, agrupaciones, excepciones y copia de las reglas |
| `../catalogo_propuesto`, `../resultados_completos`, `../requieren_revision` (CSV y Excel) | Plan completo con Action, filas originales intactas y altas separadas, y sus dos entregas; ambos formatos se vuelven a leer para verificar valores |
| `plan.json` | Operaciones propuestas, motivos de revisión, informes usados y huella del CSV |
| `cambios.json` | Fila de origen, valores anteriores, fila de destino y valores propuestos |
| `status.json` | Única autoridad del avance: Status de cada producto del programa, ligado a la fuente y propuesta |
| `cases.json` / `reviews.json` | Casos relacionados, evidencia y decisiones con responsable, fecha y huella |
| `opciones.json` | Nombres de opción revisados por Codex, con la propuesta recibida y el nombre aplicado |
| `combinaciones.json` | Opciones que la IA eligió unir en familias con más de tres |
| `progreso.json` | Referencias intentadas y estado; se crea al investigar |

Los informes de investigación se comparten entre alcances en `runs/evidence/<huella>/`.

El original de `files/` no se sobrescribe. Cada fila original conserva su correspondencia y datos; las columnas reservadas Action y Status pertenecen al programa. La excepción de negocio es el single convertido en parent: se exige evidencia, se valida el vaciado de sus datos core y se comprueba que la primera hija conserve sus referencias, códigos de barras y retail, con el SKU derivado de la base original más -V y consecutivo. La auditoría guarda el antes completo. No se permite un Delete nuevo de una referencia sin su alta de destino ni un Re-Create en un single que no se esté convirtiendo correctamente en parent. Los Slugs nuevos son provisionales (`--vr-...`); los SKU nuevos se asignan con la regla APL aprobada; no se inventan códigos de barras. La copia Excel conserva valores como texto y estilos básicos. El archivo incluye datos aún sin investigar y **no está listo para importar**. Cambiar archivo, reglas, mapa de campos o `VERSION` de `export_workflow.py` crea otro alcance; formatear o mover código no. Si solo cambian las reglas, el alcance nuevo hereda el avance y las respuestas de la IA del anterior, lo aparta en `runs/archive/exports/` sin borrarlo y vuelve a intentar lo que las reglas previas no podían resolver. Un cambio incompatible de la lógica exige incrementar `VERSION`; cambiar la propuesta o evidencia invalida la revisión anterior.

En Lewmar hay 393 filas: 276 singles y 24 parents con 93 hijas, para 300 productos por Slug. Conforme a la directriz del responsable, todos entran sin optimizar ni investigar. El avance posterior se determina exclusivamente por el Status propio del programa. La auditoría del piloto y el contrato PIM siguen pendientes.

## Status, revisión guiada y mediciones

La columna `Status` del Excel/CSV refleja `status.json`; un Status recibido en el export se ignora como acreditación de avance. Los estados son:

| Status | Significado |
| --- | --- |
| `pending` | Sin investigación suficiente ni intento pendiente de resolver |
| `researching` | Investigación en curso |
| `researched` | Evidencia completa y propuesta preparada; la aprobación individual es opcional |
| `no_variants` | La ficha oficial tiene la referencia exacta y no publica opciones. Se conserva con `No Change`; no afirma que sea único |
| `not_found` | El buscador oficial no devuelve la referencia o devuelve varios productos sin uno claro. Se conserva con `No Change` y la nota de que no se encontró |
| `needs_review` | Conflicto, estructura ambigua o intento incompleto/interrumpido |
| `validated` | Propuesta actual validada explícitamente y registrada |
| `rejected` | Propuesta rechazada con motivo; sus cambios se retiran de la copia |

La columna `Status Detail` explica el resultado de cada producto e incluye el enlace consultado; «Aún no investigado» identifica los que no se han buscado. La propuesta acumula todo lo analizado para el archivo, aunque el resumen muestre solo la última corrida.

Escribe `revisar` para abrir la revisión del portal. Allí, `s` muestra todos los productos sin variantes publicadas y permite aprobarlos juntos.

Una respuesta confirmed de Codex no produce validated. Reabrir una revisión quita la validación, pero conserva la evidencia para revisar de nuevo. La ejecución de una corrida puede terminar correctamente mientras los productos siguen researched; terminar no significa validar. Action describe operaciones propuestas al PIM y no certifica el estado de investigación.

En el portal pide «Revisar los resultados del primer archivo» o elige la revisión en menú. Se muestran datos de origen, propuesta, opciones verificadas, enlaces, informes y productos relacionados. Puedes validar, rechazar con motivo, dejar pendiente o revalidar en la web. La consulta y las decisiones son locales; la revalidación usa cuota. Una validación exige evidencia completa. Un traslado se revisa como una unidad indivisible: rechazar restaura todos sus productos y elimina las filas nuevas, evitando dejar un Delete sin destino. Las decisiones guardan responsable local, fecha y huella exacta. No se escriben datos en el PIM.

```powershell
python -m variants_research.main --input "files/export.xlsx" --review-export
python -m variants_research.main --input "files/export.xlsx" --review-export --product-number 1
python -m variants_research.main --input "files/export.xlsx" --review-export --product-number 1 --decision validate --fingerprint "huella-leida"
python -m variants_research.main --input "files/export.xlsx" --metrics
```

Para rechazar usa `--decision reject --note "motivo"`; `--decision pending` reabre el caso. No se puede validar una huella distinta de la que se acaba de revisar. Si el caso afecta a otros productos, la decisión alcanza al componente completo. Los casos con evidencia incompleta deben investigarse antes de validarse.

Las corridas mixtas, el piloto, los ensayos por referencia y las interpretaciones del portal guardan mediciones en carpetas `telemetry/`: duración, solicitudes CLI de IA iniciadas/completadas/fallidas, búsquedas web solicitadas, visitas, caché de páginas/decisiones/descubrimiento/índice, bloqueos, pausas por bloqueo, referencias reutilizadas y productos recuperados. El piloto acumula los contadores de sus operaciones hijas una sola vez; no deben sumarse de nuevo los registros hijos. Los errores e interrupciones también quedan registrados. No se guardan prompts ni credenciales en estas mediciones. Son contadores observados: no estiman tokens, saldo de la suscripción ni reintentos internos de Codex.

## Muestra técnica fija del export mixto

El portal ofrece preparar una muestra técnica de hasta 12 productos (mínimo 10) y después ejecutarla o reanudarla. Preparar solo guarda la selección, no investiga. Incluye singles y parents si están disponibles. La selección es reproducible, pertenece a una marca y queda vinculada a fuente, reglas y versión del flujo. Todos los productos de entrada se declaran sin optimizar. La preparación no reemplaza su investigación, revisión ni el contrato del PIM.

```powershell
python -m variants_research.main --input "files/export.xlsx" --prepare-mixed-pilot --pilot-size 12
python -m variants_research.main --input "files/export.xlsx" --run-mixed-pilot --pilot-manifest "runs/exports/export-<huella>/datos/piloto-<seleccion>.json"
```

El primer comando imprime la ruta exacta del manifiesto para el segundo. La cantidad admite 10–20 productos; una familia puede tener varias referencias existentes y ese total se informa por separado. Las filas con acciones pendientes y los grupos con más de 20 referencias existentes quedan fuera de la selección automática. Para una selección manual, `exports.pilot.prepare_pilot(..., size=12, slugs=[...])` valida la lista exacta.

Ejecutar consume cuota de Codex/ChatGPT y consulta sitios externos. Se investiga solo la selección; las filas donantes relacionadas pueden recibir acciones con evidencia ya acreditada, sin ampliar las consultas al resto de la marca. Los informes se guardan por referencia y el manifiesto tiene su propio archivo `.progress.json`. Al reanudar se omiten los productos ya terminados o en revisión; los intentos inciertos se conservan para repetición explícita. La reconstrucción acumulada mantiene las propuestas de toda la muestra, incluso tras una interrupción. Modificar el archivo o la selección invalida su alcance y exige preparar la muestra de nuevo. La ejecución no hace importaciones ni declara aprobada la auditoría manual.

## Familias en el CSV de prueba

El ensayo XLSX genera un CSV de prueba con `Action`. Las filas originales conservan su Slug y todos sus datos, marcadas para borrar, recrear o conservar según la evidencia. Las nuevas hijas comparten Slug con su parent de destino. El parent nuevo no lleva opciones ni identificadores. Las hijas nuevas conservan identificadores conocidos y dejan vacíos los desconocidos. El título de una hija nueva usa los valores de opción, unidos con ` / ` si hay dos o tres.

Para aplicar un informe confirmado a un single o a una familia existente sin navegar de nuevo, use las rutas de sus archivos locales.

```powershell
python -m variants_research.main --input files/export.xlsx --report runs/evidence/ensayo/informe.json
```

El programa selecciona por marca y referencia, conserva las filas originales del archivo y genera operaciones nuevas solo con evidencia validada. Los conflictos impiden reorganizar el grupo afectado. El informe debe proceder de una investigación local de confianza.

Si hay columnas adicionales, indique `--fields local/fields.json` con un objeto como `{"Description":"parent","Price":"retail"}`. Use los encabezados exactos del archivo. Los datos de retail se trasladan solo al hijo original. El ejemplo del PIM no incluye precios. La plantilla y la asignación SKU están acordadas; se generan dos entregas: resultados completos y casos para revisión, con enlaces separados.

## Probar una referencia local

```powershell
python -m variants_research.main --input files/prueba.xlsx
```

Se necesita una hoja con encabezados y una fila. Brands, SKU, Part Numbers y Title deben ser texto y las opciones deben estar vacías. openpyxl permite comprobar tipos y fórmulas. Beautiful Soup permite analizar de nuevo el HTML sin abrir el sitio. El archivo permanece local.

Python comprueba marca y título de una ficha enlazada, lee referencias, controles y tablas y busca datos JSON-LD. También lee configuraciones Magento con referencias y opciones enlazadas por identificador interno, sin ejecutar JavaScript. Busca la referencia pública y compara hasta tres fichas por modelo. El ensayo admite siete lecturas, incluidos hasta tres saltos por redirección HTTPS al mismo servidor, sin reintentos.

Cada página la pide Chromium, controlado por Playwright; no hay otro cliente HTTP. Solo se carga el documento, sin imágenes ni scripts, y la sesión se conserva entre las páginas de un mismo producto. Cada servidor tiene una pausa mínima de diez segundos desde el final de la visita anterior. Si responde despacio, descansa el doble de lo que tardó. Tras un error 500 o una espera agotada, la pausa sube a 30 segundos, 2 minutos y 5 minutos, y vuelve a diez segundos cuando responde bien. Cada página puede tardar hasta 45 segundos. SQLite coordina las ejecuciones locales. Un bloqueo o desafío detiene el servidor durante al menos 24 horas. El ensayo conserva las páginas y paradas durante 24 horas. Para revalidar el XLSX original de una fila se puede añadir `--refresh --gap 10`. El intervalo admite de 10 a 120 segundos y la actualización respeta las pausas del servidor. El archivo con las variantes completadas es un resultado y queda fuera del lector de una fila.

La IA descubre el sitio y revisa evidencia compacta. Si la muestra pasó la validación pero la investigación resulta insuficiente, puede buscar en el índice público por dominio y número de parte. Python compara descripciones con diferencias numéricas reconocidas. Una cita indexada solo genera candidatos en informe.json. El código 2 indica revisión o error. El CSV de ensayo solo recibe referencias validadas. Los resultados quedan en `runs/`, fuera de Git.

## Buscar y comprobar una marca sin archivo

```powershell
python -m variants_research.main --brand "Nombre de la marca"
```

Con la sesión de ChatGPT activa, Codex utiliza [búsqueda web en vivo](https://developers.openai.com/codex/config-reference/) solo para descubrir el sitio por nombre. No se envían SKU en este paso. Se pide distinguir homónimos, fabricantes, distribuidores y marketplaces. La IA propone portada, catálogo, una ficha enlazada y una referencia externa con justificación. Python exige enlaces HTTPS coherentes y otro dominio para la referencia. La verificación del contenido de esa referencia queda a cargo de la IA.

Playwright contrasta el nombre en el catálogo, sus enlaces y hasta tres fichas. El comando no procesa SKU. Devuelve código 0 al aprobar el sitio o 2 si hace falta revisión. El candidato se reutiliza durante 24 horas. El informe, los enlaces y los motivos quedan en las tablas discoveries e inspections de runs/cache/discovery.sqlite3. Los estados candidate y approved distinguen un dominio propuesto de un catálogo apto para investigar.

[Reglas de variantes](reglas/variantes.json) · [Propuesta técnica](docs/PROPUESTA.md) · [Roadmap de implementación](docs/ROADMAP.md) · [Resultados de las pruebas](docs/PRUEBAS.md)

## Estructura

| Ruta | Contenido |
| --- | --- |
| `variants_research/` | Paquete Python. En la raíz, la línea de comandos (`main.py`) y lo compartido: rutas, reglas, catálogo, validación, cliente de Codex, medición y JSON |
| `variants_research/research/` | Navegación, descubrimiento de marcas, lectura de fuentes y obtención de evidencia |
| `variants_research/exports/` | Exports mixtos: tablas, inventario, plan de acciones, Status, propuesta, revisión y muestra fija |
| `variants_research/portal/` | Portal de terminal: estado, interpretación de peticiones, órdenes y ejecución |
| `tests/` | Pruebas locales y datos ficticios compartidos |
| `docs/` | Roadmap, propuesta técnica y resultados de pruebas |
| `reglas/`, `demo/`, `scripts/` | Reglas de variantes, demostración y lanzador npm |
| `files/`, `local/`, `samples/`, `runs/` | Datos locales, excluidos de Git |

Las dependencias van en una sola dirección: `portal` → `exports` → `research` → módulos compartidos. `tests/test_structure.py` lo comprueba y Ruff limita la complejidad de cada función.

`runs/` se organiza por función:

| Carpeta | Contenido | ¿Se puede borrar? |
| --- | --- | --- |
| `exports/` | Propuestas, Status y revisiones de cada export | No, si tiene revisiones o un piloto en curso |
| `evidence/` | Informes de investigación reutilizables | No; repetirlos consume cuota |
| `cache/` | Páginas, descubrimiento de marcas y pausas por servidor | No durante una corrida: `pacing/` conserva los bloqueos |
| `batches/` | Demostración y pilotos CSV, uno por versión del código | La demostración, sí |
| `state/`, `telemetry/` | Historial del portal y mediciones | Historial prescindible |
| `archive/` | Material histórico que el programa nunca lee | Sí, tras revisarlo |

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
python -m variants_research.main --input "demo/products.csv" --brand "Marca Demo" --limit 15
```

La prueba usa las páginas HTML de `demo/` mediante interceptación local de Playwright y un clasificador simulado reproducible. No necesita cuenta ni Internet tras la instalación. La muestra tiene 15 productos. Repetir el comando con la misma entrada y reglas recupera el estado guardado.

Al finalizar se muestra el resumen y la ruta a `runs/batches/<huella>/`. Allí quedan dos archivos.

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

Para ampliar los criterios, editar las instrucciones en el JSON, aumentar la versión y añadir casos de regresión. Modificar el contenido genera un alcance nuevo con el avance heredado, aunque se haya olvidado cambiar la versión. El intervalo de una a tres opciones está protegido por Python y SQLite. Una regla nueva que deba bloquear la exportación de manera determinista requiere también su comprobación en Python.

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
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m pip check
python -m unittest discover -s tests -v
```

Las pruebas no invocan Codex. Para validar el adaptador de consola de forma independiente, `python -m variants_research.check_codex` envía **un caso ficticio** con dos fichas independientes a la sesión de ChatGPT existente. Consume uso de esa sesión y requiere conexión. Rechaza una sesión de clave API. No está incluido en las pruebas automáticas.

## Preparación de la futura prueba con archivo local

El [ejemplo de perfil](demo/profile.example.json) está desactivado y no requiere dominios. Para el piloto con archivo se usa `local/profile.json`, excluido de Git.

1. Todos los exports entran sin optimizar ni investigar; el seguimiento pertenece al Status del programa. Comprobar unidad de conteo y estructura familiar. Este lector anterior acepta CSV UTF-8 con delimitador configurable y una fila por SKU seleccionado. El mapa `columns` requiere `sku`, `brand` y `model`, con `part` y `alternate` opcionales. Solo se envían a Codex marca, modelo, referencia pública y evidencia resumida. SKU interno y alterno permanecen locales.
2. Fijar una sola vez la lista de 10 a 20 SKU del piloto en `pilot_skus`. La selección es estable y respeta el orden del perfil. Los SKU repetidos o ausentes detienen el proceso. El lote completo permanece deshabilitado.
3. Dejar sin definir `official_site` y `sources` para el descubrimiento automático. El índice cubre hasta 500 enlaces del catálogo visible y admite hasta seis candidatos por producto. No cubre automáticamente todas las categorías del fabricante.
4. Ajustar `table` y `table_keys` para una tabla en la que las dos primeras columnas sean modelo y referencia y las demás sean atributos. En JSON-LD se leen `ProductGroup.hasVariant` y `Product`. Se usa `variesBy` cuando existe o `attributes` para identificar campos en la ficha y en `additionalProperty`. En su ausencia se examinan color, talla, material y patrón si están explícitos. Probar la estructura del sitio antes de habilitarlo.
5. Cuando el alcance y el tratamiento de datos estén validados, activar `approved_pilot` y conservar `reviewer` como `codex-chatgpt`. Ejecutar `python -m variants_research.main --input "ruta/al/export.csv" --brand "Marca" --limit 15`. Este modo hace consultas externas y usa la cuota de ChatGPT. La demostración integrada sigue siendo local.

**Cobertura del lector.** El ensayo XLSX interpreta HTML estático, JSON-LD y selectores Magento con una correspondencia explícita entre opciones y referencias. Puede seguir hasta tres redirecciones HTTPS validadas del mismo servidor. Las fichas que requieren ejecutar JavaScript o interpretar un PDF quedan pendientes de adaptación.

Los datos reales, archivos de estado y credenciales permanecen fuera del repositorio. Antes de publicar una versión se revisan los archivos y se ejecutan las pruebas desde un clon limpio.


## Asistencia en segundo plano

La investigación normal del export mixto utiliza el validador local. Codex interviene en conversación del portal, nombres de opción ambiguos, títulos de parents contrastados con nombres oficiales y agrupaciones cuyas referencias oficiales aparecen en fichas sin opciones. La identificación de una marca nueva y la autorización de su sitio siguen siendo una preparación explícita anterior a investigar. Los no encontrados y errores de acceso no se mandan a Codex para inventar evidencia.

Continuar con Codex mantiene la investigación y encola las revisiones sin esperar al modelo. Un único trabajador oculto procesa copias inmutables de las tareas. Solo el proceso principal incorpora respuestas compatibles en el siguiente punto seguro: al continuar, reconstruir o consultar la propuesta. El trabajador nunca modifica la propuesta, las evidencias originales ni el estado de investigación. Continuar sin IA deshabilita el encolado de nuevas consultas.

Hay un máximo de seis consultas por corrida, aunque la asistencia se inicie varias veces; se renueva al empezar otra corrida o al pedir la revisión de forma explícita. Las revisiones se envían al reunir 20 y, al terminar, las que queden: una consulta agrupa hasta 10 grupos o 20 familias de opciones/títulos. Si se alcanza el máximo, lo pendiente continúa en la siguiente corrida con IA. No se habilitan dos llamadas simultáneas a IA: la concurrencia es entre investigación y asistencia. La cola durable evita solicitudes duplicadas y conserva pendientes ante cuota, sesión o respuesta incompleta. Continuar con Codex permite reanudar la asistencia pausada. Las respuestas tardías se descartan si cambiaron los hechos. El caché de nombres está vinculado a nombres y valores; no se reutiliza tras modificar esa evidencia. Aclarar el nombre de una opción no invalida un título ya revisado.

Los títulos sugeridos solo pueden elegir nombres de familia acreditados; Python conserva SKU, referencias, barcodes y opciones y registra el cambio del título. Solo las separaciones propuestas requieren aprobación. La navegación conserva su pausa mínima de diez segundos y nunca se paraleliza por esta asistencia. Se registran llamadas y duración por escenario; tokens y cuota restante permanecen desconocidos, sin estimaciones ficticias.

Las pruebas automáticas deshabilitan el arranque real mediante VARIANTS_ASSISTANCE_AUTOSTART=0. Las rutas históricas de demo/piloto configurable se conservan como herramientas de ensayo; el flujo de producción descrito corresponde al export mixto del portal.


## Portal y lotes

La pantalla inicial ofrece 1: Script sin IA, y 2: Script con IA asistente. Tras elegir el archivo, 1 ejecuta todos los pendientes y 2 un lote: Enter acepta 20, o se escribe una cantidad personalizada. Escribe `ayuda` para ver las demás palabras: `revisar`, `resultados`, `detalle`, `abrir`, `estado`, `roadmap`, `sesión` y `salir`. El inicio muestra el archivo, los productos revisados y los que faltan. El resumen final trae solo los totales y lo que sigue; `detalle` explica cada producto y `abrir` abre la carpeta de los archivos. El detalle técnico completo sigue disponible en la línea de comandos con `--json`.

Los lotes recorren primero los productos elegibles aún no intentados y guardan cada resultado. Al final reintentan una sola vez los que fallaron por acceso o quedaron interrumpidos, empezando por el más antiguo. Un bloqueo se respeta un día antes de reintentar ese producto. Si una revalidación falla por acceso, se conserva el resultado anterior. Los casos investigados sin conclusión, o una familia con más de tres opciones que espera a la IA, pasan a requiere revisión con su motivo. Un bloqueo/challenge/cooldown detiene el lote; cuatro fallos de acceso consecutivos, ya con esas esperas, también lo detienen. No significa que todos los productos hayan quedado resueltos: el resumen distingue el final del alcance y las revisiones pendientes. Ctrl+C conserva el avance; la siguiente ejecución continúa sin repetir los productos que ya tienen respuesta.

El modo asistido mantiene la investigación local y encola revisiones sin esperar a Codex. El modo sin IA no encola nuevas consultas; un trabajador ya iniciado puede terminar su trabajo anterior.

CLI: python -m variants_research.main --input files/export.xlsx --run-export-batch --batch-size 20
Completo: sustituir --batch-size 20 por --all-pending. Añadir --local para deshabilitar nuevas consultas de IA.
