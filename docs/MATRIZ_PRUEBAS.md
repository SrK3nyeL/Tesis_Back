# Matriz de trazabilidad de pruebas CP-00 a CP-18

La matriz vincula los casos definidos en la tesis con pruebas automatizadas y evidencias reproducibles. Las fichas de ejecución completas están en [`REGISTRO_EJECUCION_CP00_CP18.md`](REGISTRO_EJECUCION_CP00_CP18.md) y las capturas verificables de cada caso en [`evidencias/pruebas/INDICE.md`](evidencias/pruebas/INDICE.md).

| Código y nombre | Tipo | Precondición y datos | Resultado esperado | Trazabilidad | Evidencia automatizada | Estado |
|---|---|---|---|---|---|---|
| CP-00 Disponibilidad básica | Humo | Prototipo y configuración disponibles | API, base de datos y modelo responden | RNF-0014; HU-02, HU-05 | `test_cp00_disponibilidad_basica` | Aprobado |
| CP-01 Inicio de sesión | Funcional | Usuario activo; credenciales válidas e inválidas | Acceso válido; rechazo de datos incorrectos | HU-01; RF-0001; CU-01 | `AutenticacionTests` | Aprobado |
| CP-02 Carga de datos | Funcional, integración | CSV conforme al esquema Telco | La carga se acepta y reconoce | HU-02; RF-0002, RF-0003; CU-02 | `test_cp02_carga_csv_con_esquema_valido` | Aprobado |
| CP-03 Validación y predicción individual | Funcional, integración | Modelo; registro válido e inválido | Devuelve clase, probabilidad y riesgo solo para datos válidos | HU-05; RF-0003 a RF-0007; CU-03; RNF-0009, RNF-0012 | Pruebas de predicción y `test_cp03_tipo_incompatible_no_ejecuta_modelo` | Aprobado |
| CP-04 Procesamiento por lotes | Funcional, integración | CSV con filas válidas e inválidas | Procesa válidas e identifica errores por fila | HU-06; RF-0002, RF-0003, RF-0008; CU-04 | `test_cp04_lote_csv_parcial_identifica_fila_invalida` | Aprobado |
| CP-05 Consulta de resultados | Funcional, integración | Predicciones guardadas | Presenta clasificación, probabilidad y riesgo | HU-07; RF-0007, RF-0009; CU-05 | `test_cp05_consulta_presenta_resultado_completo` | Aprobado |
| CP-06 Clientes en riesgo | Funcional | Resultados con varios riesgos | El filtro devuelve solo el riesgo solicitado | HU-07; RF-0007, RF-0009, RF-0010; CU-06 | `test_cp06_filtro_devuelve_solo_clientes_del_riesgo_solicitado` | Aprobado |
| CP-07 Métricas y matriz | Funcional, evaluación | Experimento y versión identificados | Métricas y TP/TN/FP/FN coinciden con el artefacto | HU-04, HU-08; RF-0011, RF-0012; CU-07; RNF-0003, RNF-0012 | `test_cp07_metricas_y_matriz_corresponden_a_version` | Aprobado |
| CP-08 Factores y explicación | Funcional | Modelo interpretable | Explicación vinculada a predicción y versión | HU-09; RF-0013, RF-0014; CU-08, CU-09; RNF-0011 | `test_cp08_explicacion_individual_y_factores_globales` | Aprobado |
| CP-09 Dashboard | Funcional, sistema | API con resultados y métricas | Indicadores web coinciden con la API | HU-11; RF-0010, RF-0011, RF-0013, RF-0015; CU-10; RNF-0001 | Prueba CP-09 y `DashboardTests` | Aprobado |
| CP-10 Exportación | Funcional | Resultados y usuario autorizado | CSV documentado y sujeto a filtros | HU-10; RF-0016; CU-11 | `test_cp10_exportacion_respeta_filtro_y_columnas` | Aprobado |
| CP-11 Cierre y acceso protegido | Funcional, seguridad | Sesión o token activo | Invalida el acceso y rechaza solicitudes anónimas | HU-01; RF-0001, RF-0017; CU-01, CU-12; RNF-0013 | Pruebas de logout y acceso protegido | Aprobado |
| CP-12 Preparación reproducible | Integración, inspección | Dataset y semilla identificados | Pipeline ajustado con train; test separado | HU-03, HU-04; RF-0004; RNF-0002 a RNF-0005; RT-02 a RT-04 | Prueba CP-12 y metadatos del artefacto | Aprobado |
| CP-13 Evaluación independiente | Evaluación | 10 candidatos; CV estratificada; prueba separada | Selección por KPI, recall y F1, no solo accuracy | HU-04, HU-08; RF-0011, RF-0012; RNF-0002, RNF-0003, RNF-0005, RNF-0012; RT-01, RT-05 a RT-10 | Prueba CP-13, `model_comparison.csv` y `metrics.json` | Aprobado, 8/8 KPI |
| CP-14 Rendimiento | Rendimiento | 20 inferencias; lote de 25 | Promedio individual <0.50 s; lote <10 s | RF-0005, RF-0008; RNF-0008 | `test_cp14_rendimiento_inferencia_bajo_umbral_declarado` | Aprobado localmente |
| CP-15 Privacidad | Inspección, funcional | Solicitudes, respuestas y exportaciones | No expone credenciales ni PII adicional | RF-0002, RF-0009, RF-0016; RNF-0010, RNF-0013 | `test_cp15_privacidad_no_expone_credenciales_ni_pii_extra` | Aprobado |
| CP-16 Portabilidad | Sistema, inspección | Dependencias e instrucciones | Arranca con SQLite o PostgreSQL sin infraestructura propietaria | RNF-0007, RNF-0015 | `test_cp16_portabilidad_tiene_dependencias_y_configuracion_local` | Aprobado |
| CP-17 Mantenibilidad y documentación | Inspección | Código y documentación | Componentes localizables y etapas reproducibles | RNF-0006, RNF-0015 | `test_cp17_mantenibilidad_y_documentacion_modular` | Aprobado |
| CP-18 Consistencia | Integración, regresión | Misma entrada, pipeline y modelo | Resultados idénticos antes y después de recargar | RF-0005, RF-0006, RF-0009; RNF-0002, RNF-0012 | Prueba CP-18 y prueba de compatibilidad Colab | Aprobado |

## Criterio de evaluación del modelo

La selección se realiza en entrenamiento mediante validación cruzada estratificada de cinco pliegues. El ajuste de hiperparámetros y del umbral usa probabilidades *out-of-fold*. La prueba independiente del 20 % se consulta una sola vez al final y se registra con intervalos bootstrap al 95 %. Esto evita seleccionar el modelo mirando el conjunto de prueba.

CP-14 es una regresión de rendimiento local, no una prueba formal de capacidad. Para producción debe complementarse con concurrencia, p50/p95/p99, hardware y tasa de errores.

## Control de calidad transversal

Además de los 19 casos trazables, la suite valida rotación y caducidad de tokens, auditoría sin datos sensibles, coherencia entre servicios contratados, rechazo de columnas CSV desconocidas y transición segura de lotes ante fallos inesperados. La ejecución del 02/12/2026 aprobó 65/65 pruebas con 82.9 % de cobertura; el flujo de CI exige al menos 80 % y repite la suite sobre PostgreSQL.
