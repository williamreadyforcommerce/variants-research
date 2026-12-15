# Investigación de variantes de Apollo

## Propuesta técnica

Construir una herramienta local de consola en Python. Recibirá un archivo del equipo y una marca, revisará una muestra y producirá un único CSV de combinaciones verificadas. El programa nunca escribe en el PIM. SQLite conserva la evidencia, las decisiones, los pendientes y el progreso.

1. El lector preserva los identificadores como texto y valida una correspondencia de columnas acordada para el export local. Un producto puede tener varias filas. Antes de contar hay que reconocer las familias y sus variantes existentes.
2. Playwright abre la ficha oficial o el catálogo permitido. Si falta información, la IA puede elegir otra consulta entre las autorizadas por Python. Ante un desafío se registra el bloqueo y se pasa a la siguiente fuente permitida o a revisión.
3. La IA recibe solo el resumen del modelo y las evidencias relevantes. Responde con identificadores de evidencia y una decisión. Python comprueba identidad, combinación literal, procedencia, contradicciones y duplicados. La IA no genera SKU ni ejecuta acciones del navegador.
4. Cada producto se guarda en una transacción. Al reanudar se aprovechan páginas y decisiones guardadas. El CSV se reconstruye desde los resultados válidos y se reemplaza de forma atómica.

## Criterios iniciales de investigación

El motor aplica [las reglas del proyecto](../reglas/variantes.json) antes de interpretar la evidencia. El primer recorrido busca las combinaciones ya agrupadas por el fabricante. El segundo busca fichas individuales de la misma marca y modelo y compara sus referencias y atributos. La IA interpreta la evidencia y elige la siguiente consulta permitida. Python controla la navegación y verifica cada combinación exacta.

Un grupo admite entre una y tres opciones. Por ejemplo, Color, Voltaje y Potencia. Cada referencia tiene un valor por opción. Si aparece una cuarta dimensión, el grupo completo queda en revisión. La cantidad de valores de una opción no está limitada a tres.

SQLite conserva el texto y la huella de las reglas utilizadas. Si se actualizan, la nueva investigación empieza con la política revisada y las decisiones anteriores se conservan por separado.

## Decisiones pendientes

Usar únicamente el próximo export local elegido por el responsable. Confirmar la señal de optimización, el total de productos por marca, la relación padre-hijo y los identificadores alternos. Acordar la plantilla vigente de importación y las reglas para crear o relacionar SKU. Hasta entonces la salida lleva el nombre **de prueba** y la marca queda sin elegir.

## Cómo verificar la solución

Primero ejecutar una prueba reproducible sin datos de Apollo. Después contrastar manualmente los 10 a 20 productos del piloto con sus fuentes. Exigir evidencia directa para cada fila, cero combinaciones inventadas, cero duplicados y cero cambios en el PIM. Reanudar tras una interrupción debe producir el mismo CSV que una corrida continua. Un bloqueo o una búsqueda fallida nunca demuestra ausencia de variantes.

## Vía de IA

Se comprobó la sesión de ChatGPT con `codex login status` y se ejecutó una clasificación ficticia con `codex exec`, salida estructurada y permisos de solo lectura. Ante listas independientes de colores y tallas devolvió revisión y cero combinaciones. Esto valida la vía de consola en este equipo. Quedan por medir los límites de uso y la duración del piloto. El programa no activa facturación por API ni automatiza la interfaz de ChatGPT.

Referencias oficiales de OpenAI sobre [autenticación](https://developers.openai.com/codex/auth/), [ejecución no interactiva y salida estructurada](https://developers.openai.com/codex/noninteractive/) y [límites según el plan](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan).

El [roadmap](ROADMAP.md) detalla las condiciones para avanzar del prototipo al lote completo.
