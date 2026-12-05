# PRD · Emergency Call Harness

Fecha de revisión: 2026-12-05. Alcance propuesto tras la devolución docente. Entorno local y Docker.

## Problema y producto

El operador de una simulación debe decidir qué información puede registrar cuando el audio es incompleto, la transcripción altera una dirección o la persona se contradice. La interfaz debe permitir escuchar la evidencia, corregir el registro y decidir si aprueba una propuesta de recursos ficticios. El harness controla qué información recibe cada agente, qué herramientas puede invocar y qué cambios requieren una acción humana.

## Punto de partida verificado

- Simulación de testigos por texto, Carta de Llamada con citas, historial y correcciones protegidas por el harness.
- API FastAPI, panel Streamlit, versiones en SQLite y laboratorio que reproduce los mismos turnos en tres configuraciones.
- 13 escenarios sintéticos, 81 pruebas automatizadas y recorridos de navegador verificados en local y en Docker. Evaluación con un modelo local y reglas locales documentada en el [informe](../reports/README.md).
- Ingreso de audio grabado local con STT, revisión por segmento y evidencia temporal. [Resultados del piloto](../reports/stt-piloto.md).
- Georef para direcciones públicas de prueba, flota ficticia con aprobación y cuatro skills de recepción. Entrada por micrófono y reproducción del testigo si el navegador tiene voz local en castellano.
- Docker con STT verificado en una VM Linux local. Se construyeron las imágenes, se comprobó la salud de la API y del panel y se procesó una grabación consentida dentro del contenedor.
- Primera tanda del cierre (2026-12-05):
  - Comparación de base, small y medium sobre 17 grabaciones, con WER del testigo separado del operador.
  - Anotación en borrador de las 17 grabaciones, pendiente de revisión humana.
  - Invalidación y reevaluación de los datos que dependen de un segmento corregido.
  - Georef desde la ubicación de la carta, con lista blanca y clasificación de resultados.
  - Flota de ocho unidades con distancia.
  - Árbol de skills validado, con seis nodos.
  - Página de voz con detección de habla, respuesta por oraciones y cancelación de la generación.
- Segunda tanda (2026-12-05):
  - Copiloto con herramientas tipadas: guía, Georef, flota y propuesta de unidad. El harness autoriza cada llamada y el copiloto no puede confirmar ni aprobar.
  - Evaluaciones reproducibles de despacho (9 casos), skills (3 variantes) y audio (transcripción automática contra humana).
  - Medición de latencia de voz en serie, guía para servir el modelo en la GPU del laboratorio y guion de la demo.
  - Los resultados con el modelo del laboratorio quedan pendientes de corrida.
- Decisiones del equipo (2026-12-05):
  - Llamadas de [Kaggle](https://www.kaggle.com/datasets/louisteitelbaum/911-recordings): confirmar primero las condiciones de uso; la licencia publicada figura como desconocida.
  - START: el docente sugirió explorar protocolos como START. El equipo propone una adaptación educativa al teléfono en la que el sistema recomienda y el operador decide ([ADR-007](ADR.md#adr-007--recomendación-start-adaptada-al-teléfono)). ESI queda fuera.
  - ASAPS: era opcional y se descartó porque el registro de NIST no funciona.

## Experiencia y criterios de aceptación

| Área | Qué se entregará | Qué se comprueba |
|---|---|---|
| Audio grabado · prioridad 1 | Importación local y STT con marcas de tiempo. La carta enlaza cada propuesta al fragmento de audio y a una revisión de su transcripción. | Ante una altura mal transcripta, el operador puede escuchar el segmento, corregirla y seguir el flujo. Una revisión de STT obliga a reevaluar las propuestas que dependían de ella. |
| Geocodificación · prioridad 1 | Herramienta tipada que devuelve candidatos de un geocodificador real para direcciones de prueba. Usa la localidad cuando está disponible y soporta cero candidatos, ambigüedad y caída del servicio. | Un resultado geográfico aporta un candidato. El registro distingue si el operador confirmó el lugar del incidente. La consulta externa se limita a direcciones públicas de prueba, sin enviar audio ni texto de llamadas. |
| CAD simulado · prioridad 1 | Incidentes sintéticos, flota finita, disponibilidad y planes versionados. El agente consulta y propone. El operador aprueba, corrige o rechaza. | Proponer no cambia la flota. Aprobar relee la versión del plan, la ubicación confirmada y la disponibilidad en una transacción. Una unidad ocupada por otro incidente produce un conflicto. Repetir la misma aprobación no asigna dos veces. |
| Skills · prioridad 1 | Árbol con 4 o 5 módulos educativos basados en SOPs públicos de recepción. Cada módulo incluye fuente, versión, condiciones de entrada, evidencia requerida y transiciones. | El agente recibe primero un índice breve y carga sólo el nodo pertinente. La traza registra nodo y versión. La demo cubre verificación de ubicación, referencia ambigua, información contradictoria y reconexión simulada. |
| Voz en vivo · prioridad 2 | El operador habla con un testigo ficticio. Primera iteración por turnos con micrófono, STT y voz sintetizada propia. Después se prueba la interrupción durante la reproducción. | Se mide el tiempo hasta la primera respuesta audible. Si se cancela una respuesta, el harness descarta su salida tardía y distingue el audio interrumpido del turno confirmado. |
| Reproducción y entrega | Panel local, fixtures sintéticos, Docker, informe y trazas. | La demo reproduce una llamada de prueba, muestra una reparación por ruido y verifica en el contenedor que una aprobación cambia sólo el estado del simulador. |

El alcance educativo cubre recepción y gestión de información. El sistema utiliza una flota ficticia y carece de conexiones con centros de emergencia, telecomunicaciones o despachadores reales. Las skills no asignan prioridad médica, hacen diagnósticos ni generan instrucciones clínicas.

## Datos y experimento

El objetivo es anotar 15–20 llamadas grabadas aptas para evaluación. Se conserva el origen de cada muestra: llamada espontánea, audio escenificado o diálogo sintético. La meta de llamadas espontáneas depende de verificar procedencia, permisos de procesamiento y condiciones de acceso. Si el conjunto elegible queda corto, se completa el experimento con audio escenificado y se informa cada subconjunto. [Registro de fuentes](data-sources.md)

1. Seleccionar un piloto de tres clips y anotar hablante, marcas temporales, estado esperado por turno y errores en datos críticos. Registrar idioma, duración, ruido, solapamientos, cortes y si el incidente queda localizable.
2. Comparar audio idéntico con transcripción automática y referencia humana, usando las mismas versiones del extractor, skills y anotaciones. Informar WER y errores de atribución del lugar, calle, número o intersección. Marcar los fragmentos ininteligibles de forma explícita.
3. Comparar extracción directa, controles estructurales y verificación semántica sobre las mismas propuestas. Añadir la carga progresiva como comparación separada con el mismo contenido de referencia. Medir valores sin respaldo, omisiones, tokens, latencia y nodos cargados.
4. Evaluar el CAD sólo con ejercicios sintéticos. Inyectar ubicación ambigua, geocoder caído, revisión vencida y dos aprobaciones que compiten por una unidad. Registrar resultados por caso.
5. Informar la latencia de voz y el manejo de interrupciones como prueba interactiva separada. No sumar esos resultados a la exactitud del análisis de grabaciones.

## Orden de implementación

1. Contrato de segmentos, piloto de STT local y reproducción con evidencia temporal.
2. Herramienta de geocodificación, flota finita y aprobación transaccional en un recorrido completo.
3. Skills de recepción y ampliación de la evaluación anotada.
4. Voz con turnos, prueba de interrupciones y verificación de Docker.

El éxito de la demo consiste en observar una transcripción con un dato dudoso, revisar la evidencia, recuperar una ubicación candidata y aprobar un plan ficticio. Una segunda llamada debe mostrar por qué ese mismo recurso ya no está disponible.

Las decisiones técnicas, su estado y su justificación se registran en el [ADR](ADR.md).
