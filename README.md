# Variantes de Apollo

**Versión 0.1.0 · Ensayo local con productos ficticios.** La demostración comprueba el recorrido desde un CSV hasta un único archivo de prueba, con trazabilidad y reanudación en SQLite. No escribe en el PIM, no usa Drive y no consulta fabricantes reales. El export local, la marca, los sitios, las reglas para SKU nuevos y el formato final están pendientes.

[Propuesta técnica](PROPUESTA.md) · [Roadmap de implementación](ROADMAP.md) · [Resultados de las pruebas](PRUEBAS.md)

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
python main.py --input "demo/products.csv" --brand "Marca Demo" --limit 12
```

La prueba usa las páginas HTML de `demo/` mediante interceptación local de Playwright y un clasificador simulado reproducible. No necesita cuenta ni Internet tras la instalación. Para evitar mezclar datos, esta versión acepta solo la ruta del ejemplo y su marca ficticia. Sin límite se procesan únicamente los 12 casos del ejemplo. La corrida real permanece deshabilitada.

Al finalizar se muestra el resumen y la ruta a `runs/<huella>/`. Allí quedan dos archivos.

- **variantes_de_prueba.csv** contiene exclusivamente combinaciones admitidas por el validador. No importar. Para revisar los ceros iniciales, abrir como texto o importar las columnas como texto.
- **estado.sqlite3** conserva `products` con el estado, el motivo y la secuencia de consultas, `cache` con solicitudes y respuestas de página o decisión y `variants` con los valores aceptados antes del control de colisiones. El CSV incluye únicamente productos cuyo estado final sea `confirmed`.

Para reanudar, repetir el mismo comando. Si cambia el conjunto de productos, el código de validación, las fuentes o el perfil de la prueba, se usa otra carpeta. En esta versión la caché se comparte dentro del mismo alcance. Una llamada interrumpida sin respuesta persistida queda en revisión para impedir una repetición accidental. Ejecutar una sola instancia por carpeta.

## Inspeccionar un caso

En SQLite se puede seguir el rastro desde un SKU hasta el extracto y la respuesta que justifican su estado.

```sql
SELECT p.sku, p.status, p.reason, c.kind, c.request, c.response
FROM products AS p
JOIN json_each(p.trace) AS step
JOIN cache AS c ON c.key = coalesce(
  json_extract(step.value, '$.page'), json_extract(step.value, '$.decision')
)
WHERE p.sku = '0009'
ORDER BY step.key;
```

## Validar la versión

```powershell
python -m pip check
python -m unittest discover -s tests -v
```

Las pruebas no invocan Codex. Para validar el adaptador de consola de forma independiente, `python comprobar_codex.py` envía **un caso ficticio** con dos combinaciones a la sesión de ChatGPT existente. Consume uso de esa sesión y requiere conexión. Rechaza una sesión de clave API. No está incluido en las pruebas automáticas.

## Qué falta para datos reales

1. Reemplazar el contrato de ensayo de `catalog.py` por un lector comprobado con el export local y las relaciones entre productos. Acordar la selección estable del piloto por identificadores y la exclusión de variantes existentes.
2. Definir en `browser.py` el plan permitido por marca y el extractor real. El adaptador actual lee una tabla HTML estática con dos atributos y una declaración explícita de configuración única. No interpreta PDF ni selectores dinámicos.
3. Adaptar el vocabulario, las dimensiones y los controles de identidad de `review.py`. Enlazar la sesión comprobada de Codex con la ejecución del piloto, con identidad de versión propia para la caché. Verificar qué datos pueden enviarse y los límites de la sesión.
4. Ajustar el almacenamiento y la salida al contrato aprobado. Validar el piloto manualmente antes de habilitar el lote. La invocación objetivo será `python main.py --input "ruta/al/export" --brand "Marca" --limit 20` y, tras la aprobación, la misma sin límite.

Los datos reales, archivos de estado y credenciales se conservan fuera del repositorio. Antes de publicar una versión, comprobar la lista de archivos en Git y ejecutar las pruebas desde un clon limpio.
