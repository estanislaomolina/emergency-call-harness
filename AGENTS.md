# Reglas del proyecto

- Desarrollar el simulador educativo según el alcance descrito en el README y registrar el estado de las decisiones en el ADR. Conservar el modo de texto durante la incorporación de audio. La cantidad de escenarios es ampliable.
- Mantener el repositorio privado. Versionar únicamente código propio o dependencias con licencia apropiada. Excluir credenciales, bases locales, sesiones, grabaciones privadas, datos personales y materiales de terceros de origen privado.
- El llamante sólo recibe su ficha. El extractor y el verificador reciben el diálogo ya ocurrido. Las expectativas anotadas pertenecen exclusivamente al evaluador.
- Mantener las escrituras de los agentes detrás de herramientas tipadas y del control de versiones. Sólo el operador puede confirmar o corregir un campo. Cada cambio conserva su evidencia o su autoría humana.
- Mantener la vía de evaluación sin validadores aislada de las sesiones interactivas. Separar validación estructural, evaluación semántica y decisión humana. Evitar diagnósticos, indicaciones clínicas, priorización de recursos y despacho real. La única priorización admitida es la recomendación START adaptada al teléfono: sale de respuestas citadas del testigo y sólo el operador elige la categoría. El CAD simulado exige aprobación humana y opera sobre una flota ficticia.
- Conservar la entrada offline y distinguir claramente resultados de reglas, modelos, simulaciones de fallo y mediciones reales. No publicar números sin ejecutar la comparación correspondiente.
- No imponer un proveedor externo. Requerir configuración explícita para enviar la conversación a una API. Evitar registrar secretos o textos en logs técnicos.
- Verificar los cambios por las entradas de uso normales, con pytest y la evaluación reproducible. Documentar cómo ejecutar el proyecto y las limitaciones verificadas.
