# Registro de decisiones de arquitectura

Fecha de corte: 2026-12-04. Las decisiones propuestas describen el siguiente incremento. Las aceptadas corresponden al sistema implementado.

## ADR-001 · Agentes con propuestas tipadas y estado versionado

**Estado:** aceptada e implementada.

El runtime separa el contexto del llamante del historial que reciben los roles de análisis. Extractor y verificador trabajan con propuestas y citas de turnos observados. El código comprueba permisos, procedencia, citas y versión. SQLite guarda revisiones completas en una transacción. El operador conserva la autoridad sobre sus correcciones. La extracción directa opera sobre una copia en memoria para la evaluación.

Se descartó escribir desde la salida libre del modelo porque impide atribuir y reproducir los cambios. Una cita literal permite auditar el texto utilizado. La pertinencia semántica se evalúa aparte. Las corridas locales y los fallos inyectados están en el [informe](../reports/README.md).

## ADR-002 · Audio derivado a eventos de conversación

**Estado:** implementado para grabaciones locales con whisper.cpp y revisión manual. La captura de parciales y la diarización automática quedan pendientes. La etapa de audio se construyó y se verificó en Docker Engine 29.1.3 en una VM Ubuntu 24.04.5 local. Compose confirmó la salud de la API y del panel. La muestra consentida `espagnol_1.3` de 15,56 s devolvió HTTP 200 y un segmento con marcas de tiempo. La petición tardó 60 s en la VM de cuatro CPU virtuales. La compilación x86 utiliza opciones conservadoras de CPU para evitar instrucciones que algunas VM no exponen. Esa compatibilidad puede reducir el rendimiento. [Piloto](../reports/stt-piloto.md).

Conservar el ingreso por texto y añadir un adaptador local de STT. Cada segmento tendrá un ID, inicio y fin en milisegundos, texto, revisión, origen y hablante cuando pueda determinarse. Los parciales pertenecen a la vista de captura. Las propuestas con efectos persistentes sólo se basan en segmentos finalizados. Ante una revisión, invalidar propuestas dependientes y volver a evaluarlas con evidencia actualizada.

Procesar primero grabaciones. Se eligió [whisper.cpp](https://github.com/ggml-org/whisper.cpp) como proceso separado para medir rendimiento en CPU sin cambiar el entorno Python del harness. Se priorizan inferencia local, marcas de tiempo y medición por idioma. Los hablantes inciertos quedan explícitos hasta revisión. Ningún audio ni transcripción sensible se incluye en Git ni se envía a modelos externos.

## ADR-003 · Consultas geográficas de sólo lectura y CAD simulado

**Estado:** implementada para el ejercicio local. Georef está integrado con direcciones públicas predefinidas y el CAD guarda planes y unidades ficticias en SQLite. La propuesta usa un selector determinista sobre la categoría elegida por el operador.

Exponer operaciones diferenciadas para buscar candidatos, consultar unidades ficticias, proponer y aprobar. El candidato inicial es [Georef](https://www.argentina.gob.ar/georef/referencia-completa-de-la-api), con direcciones públicas preparadas para los escenarios argentinos. Las evaluaciones de grabaciones extranjeras pueden detenerse en extracción y evidencia. El contrato permite adaptar otro proveedor por jurisdicción si se justifica.

Conservar los resultados geográficos como candidatos con origen, lugar consultado y hora. Para la aprobación, comparar revisiones de incidente y plan, verificar confirmación humana y disponibilidad, y registrar las unidades y su nuevo estado en una sola transacción idempotente. Proponer no reserva unidades. El banco de pruebas usa respuestas registradas o fixtures para reproducir conflictos y respuestas ambiguas.

## ADR-004 · Carga progresiva de skills citadas y versionadas

**Estado:** implementada como suite educativa de cuatro nodos de recepción.

Definir un índice compacto y nodos con ID, versión, referencias, condición de entrada, campos a verificar y transiciones. El harness autoriza la carga puntual y registra el camino. El código valida transiciones y las exigencias de aprobación. Modelar la suite educativa a partir de referencias de recepción pública como [NENA-STA-020.2-2026](https://cdn.ymaws.com/www.nena.org/resource/resmgr/standards/standards1/NENA-STA-020.2-2026_911CallP.pdf), con paráfrasis y referencias por sección. La suite se limita a captura, verificación y aclaración de información.

Cargar el documento entero dificulta saber qué sección intervino. Una búsqueda vectorial plana recupera pasajes pero requiere una capa adicional para representar condiciones de entrada y cierre. El árbol ofrece una traza comparable y permite medir el costo de cada consulta.

## ADR-005 · Voz interactiva sobre la misma sesión

**Estado:** implementada la interacción por turnos. El operador puede interrumpir la reproducción local e iniciar el micrófono en una sola acción. El lector descarta eventos de la generación cancelada. La detección automática de habla durante la reproducción y la cancelación de inferencia quedan pendientes.

La UI captura audio y reproduce la voz del testigo ficticio sobre el mismo estado de conversación. Primero implementar turnos de micrófono. Para interrupciones, asociar el audio saliente y sus operaciones a un ID de generación. Cancelar la reproducción activa y descartar resultados tardíos de esa generación. Registrar tiempo al primer audio y eventos de cancelación en pruebas por separado.

El flujo grabado sigue siendo el control reproducible. La voz en vivo añade incertidumbre de tiempos y solapamientos que se medirá en su propio recorrido.

Prueba local de navegador. Con una voz de Edge en castellano, el reproductor notificó el inicio de voz a los 809 ms en un ensayo. El botón de interrupción abrió el micrófono de prueba. Una regresión separada comprueba que un evento tardío de la locución cancelada no vuelve a cambiar el estado. La medición puntual cubre el inicio de la síntesis después del clic, sin sumar STT ni inferencia.

## Política de actualización

Al implementar una decisión, actualizar su estado y enlazar código, prueba o reporte. Registrar nuevas elecciones de motor STT, corpus o proveedor cuando haya evidencia para aceptarlas. Si se reemplaza una decisión, conservar la anterior con una referencia a su sucesora.
