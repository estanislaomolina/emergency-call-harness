# Evaluación reproducible

La corrida comparativa cubrió 13 conversaciones sintéticas y 205 comparaciones de campos por configuración. Se usó Qwen2.5-1.5B-Instruct Q4_K_M con llama.cpp b12939, temperatura 0 y salida restringida por esquema. La extracción por turno fue compartida. Los resultados son comparaciones literales sobre escenarios conocidos.

| Configuración | Aciertos | Valores incorrectos | Omisiones | Llamadas al modelo | Tokens | Tiempo acumulado |
|---|---:|---:|---:|---:|---:|---:|
| Directa | 103 | 89 | 13 | 41 | 14.323 | 584 s |
| Controles estructurales | 105 | 63 | 37 | 41 | 14.323 | 584 s |
| Controles y verificador | 105 | 60 | 40 | 103 | 27.053 | 767 s |

Los controles rechazaron 78 propuestas. Con el verificador se rechazaron 79. Una propuesta puede afectar varios turnos, por lo que los rechazos y los cambios de estado se cuentan por separado. El tiempo incluye una imputación de la extracción compartida a cada configuración. Las mediciones corresponden al laboratorio y excluyen llamante y asistente. Los cuatro roles se ejecutaron juntos en otra prueba interactiva por API con dos versiones de la llamada del kiosco.

La corrida con reglas locales obtuvo 192/205 coincidencias en las tres configuraciones. Los seis fallos inyectados comprobaron que el harness conservó intacta la carta. Las diferencias de redacción pueden contar como errores en esta métrica. No se evaluó el uso en emergencias reales.

- [Corrida comparativa con modelo local](modelo-local.json)
- [Corrida con reglas locales](offline.json)
