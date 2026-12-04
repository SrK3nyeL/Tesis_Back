# Churn Intelligence Backend

Backend Django/DRF para el sistema inteligente de prediccion de abandono de clientes de telecomunicaciones. Implementa autenticacion, usuarios y roles, clientes, prediccion individual y masiva, trazabilidad de modelos, explicabilidad, exportacion CSV y dashboard web.

## Arquitectura

- `usuarios`: usuario personalizado, roles, login/logout por token, perfil y administracion.
- `clientes`: CRUD de clientes con las variables no sensibles del esquema IBM Telco.
- `predicciones`: entrenamiento reproducible, inferencia, lotes CSV/JSON, resultados, riesgos, metricas y explicaciones.
- `integraciones`: contrato público de datos, validación previa, plantilla CSV y endpoints estables para sistemas externos.
- `dashboard`: resumen REST y panel web protegido por sesion.
- `ml/artifacts`: pipeline serializado con preprocesamiento y clasificador; evita inconsistencias entre entrenamiento e inferencia.

## Puesta en marcha

En PowerShell:

```powershell
cd E:\Tesis\churn-backend
.\venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python manage.py migrate
python manage.py entrenar_modelo --dataset E:\Tesis\WA_Fn-UseC_-Telco-Customer-Churn.csv
python manage.py createsuperuser
python manage.py runserver
```

El dashboard queda en `http://127.0.0.1:8000/`, la API en `http://127.0.0.1:8000/api/v1/`, la documentación interactiva en `http://127.0.0.1:8000/api/docs/`, el administrador en `http://127.0.0.1:8000/admin/` y la prueba de salud en `http://127.0.0.1:8000/health/`.

## Interfaz web

La interfaz usa Django Templates y sesiones. Incluye:

- resumen ejecutivo con indicadores y clientes prioritarios;
- prediccion individual desde cliente registrado o formulario manual;
- procesamiento CSV con errores identificados por fila;
- CRUD y filtros de clientes;
- historial, filtros, detalle explicable y exportacion CSV;
- metricas, matriz de confusion, importancia de variables y versiones;
- gestion de usuarios restringida al rol administrador;
- navegacion adaptable para escritorio y dispositivos moviles.

Rutas principales: `/predecir/`, `/lotes/`, `/clientes/`, `/resultados/`, `/modelo/`, `/guia-datos/` y `/usuarios/`. La guía contiene el diccionario de las 20 columnas, valores permitidos, ejemplos, plantilla CSV y comandos para consumir la API.

Para PostgreSQL, copie `.env.example`, establezca `DB_ENGINE=postgresql` y complete las variables `DB_*`.

En desarrollo, SQLite espera hasta `SQLITE_TIMEOUT` segundos si otra conexion esta escribiendo. No deje transacciones abiertas en DataGrip u otro visor mientras carga lotes. Para concurrencia real o despliegue, use PostgreSQL.

## Autenticacion API

Solicitar token:

```http
POST /api/v1/auth/login/
Content-Type: application/json

{"username":"analista","password":"su-clave"}
```

Enviar luego `Authorization: Token <token>`. Cada inicio de sesión rota el token anterior, el token expira tras `API_TOKEN_TTL_HOURS` (24 horas por defecto) y el cierre de sesión lo revoca mediante `POST /api/v1/auth/logout/`.

## Endpoints principales

| Metodo | Ruta | Funcion |
|---|---|---|
| POST | `/api/v1/auth/login/` | Iniciar sesion y obtener token |
| GET/PATCH | `/api/v1/auth/perfil/` | Consultar o editar perfil |
| CRUD | `/api/v1/clientes/` | Administrar clientes |
| POST | `/api/v1/predicciones/individual/` | Generar una prediccion |
| POST | `/api/v1/predicciones/lote/` | Procesar CSV o lista JSON |
| GET | `/api/v1/predicciones/resultados/` | Historial y filtros |
| GET | `/api/v1/predicciones/resultados/{id}/explicacion/` | Factores individuales |
| GET | `/api/v1/predicciones/resultados/exportar/` | Exportar CSV |
| GET | `/api/v1/predicciones/modelo/activo/` | Metricas, matriz e importancia global |
| GET | `/api/v1/dashboard/resumen/` | Indicadores del dashboard |
| GET | `/api/v1/integracion/esquema/` | Contrato de datos legible por sistemas |
| GET | `/api/v1/integracion/plantilla.csv` | Descargar CSV válido de ejemplo |
| POST | `/api/v1/integracion/validar/` | Validar sin guardar una predicción |
| POST | `/api/v1/integracion/predicciones/` | Predicción para consumidores externos |
| POST | `/api/v1/integracion/predicciones/lote/` | Lote JSON o CSV para consumidores externos |
| GET | `/api/schema/` | Esquema OpenAPI descargable |
| GET | `/api/docs/` | Documentación Swagger UI interactiva |
| GET | `/api/redoc/` | Documentación ReDoc |

Filtros disponibles en resultados: `?riesgo=alto`, `?abandono=true`, `?cliente=CODIGO` y `?lote=UUID`.

## Ejemplo de prediccion

```json
{
  "customerID": "CLI-001",
  "gender": "Female",
  "SeniorCitizen": 0,
  "Partner": "Yes",
  "Dependents": "No",
  "tenure": 5,
  "PhoneService": "Yes",
  "MultipleLines": "No",
  "InternetService": "Fiber optic",
  "OnlineSecurity": "No",
  "OnlineBackup": "No",
  "DeviceProtection": "No",
  "TechSupport": "No",
  "StreamingTV": "Yes",
  "StreamingMovies": "Yes",
  "Contract": "Month-to-month",
  "PaperlessBilling": "Yes",
  "PaymentMethod": "Electronic check",
  "MonthlyCharges": 95.5,
  "TotalCharges": 477.5
}
```

Tambien se puede predecir un cliente previamente registrado enviando solamente `{"cliente": 1}`. Para lotes, adjunte un CSV en el campo multipart `archivo` o envie `{"registros": [...]}`.

## API para sistemas externos

La integración usa el mismo pipeline, validaciones y persistencia que el frontend. Los usuarios humanos pueden solicitar un token en `/api/v1/auth/login/`. Para CRM, ERP u otros sistemas se recomienda crear una credencial expirable y revocable:

```powershell
python manage.py crear_credencial_api --usuario integrador --nombre "CRM principal" --dias 90 --alcances validate,predict,batch
```

La clave se muestra una sola vez y se envía como `Authorization: ApiKey ci_prefijo.secreto`. Los alcances disponibles son `validate`, `predict` y `batch`.

Puede incluir `X-Request-ID` para correlacionar la operación. El identificador queda persistido y funciona como clave de idempotencia: repetir la misma solicitud devuelve el resultado existente; reutilizarlo con datos diferentes devuelve HTTP 409.

```bash
curl -X POST http://127.0.0.1:8000/api/v1/integracion/predicciones/ \
  -H "Authorization: Token SU_TOKEN" \
  -H "Content-Type: application/json" \
  -H "X-Request-ID: CRM-2026-0001" \
  -d @cliente.json
```

Las operaciones devuelven `201` al crear, `400` si los datos no cumplen el contrato, `401` si falta autenticación y `503` si el modelo no está disponible. Los CSV se validan por extensión, tamaño, UTF-8, cabeceras y máximo de filas antes de procesarse. Los límites se configuran con `CHURN_MAX_BATCH_ROWS` y `CHURN_MAX_UPLOAD_BYTES`.

Las operaciones sensibles se registran en una bitácora de auditoría sin almacenar cuerpos, contraseñas, tokens ni secretos: inicio/cierre de sesión, creación o revocación de credenciales, validaciones, predicciones y lotes. Un administrador puede inspeccionarla desde Django Admin.

`/health/` comprueba que el proceso y la base de datos respondan. `/ready/` valida además que el artefacto del modelo esté cargable antes de aceptar tráfico de predicción.

## Entrenamiento y reproducibilidad

`entrenar_modelo` convierte `TotalCharges`, mantiene una prueba estratificada independiente del 20 % y ajusta imputacion, codificacion, escalado y balanceo solo con entrenamiento. Compara 10 configuraciones mediante validacion cruzada estratificada de cinco pliegues: baseline, regresion logistica, arbol, random forest, SVM calibrada, XGBoost, LightGBM y variantes con SMOTE (`random_state=42`).

La seleccion prioriza recall y F1 entre modelos que cumplen los KPI. Los hiperparametros y el umbral se eligen con predicciones *out-of-fold* del conjunto de entrenamiento. La prueba independiente se usa una sola vez al final; no interviene en la seleccion. El notebook de Colab queda como evidencia exploratoria y puede importar `ml.training`; Django usa exactamente el mismo artefacto y tambien acepta las claves historicas `modelo`, `umbral`, `nombre_modelo` y `columnas_entrada`.

Resultado actual del dataset incluido:

- accuracy: 0.7424
- precision: 0.5096
- recall: 0.7781
- F1-score: 0.6159
- ROC-AUC: 0.8415
- PR-AUC: 0.6339
- Capture@20: 0.4947
- Lift@20: 2.4803

El modelo final es `Logistic Regression - Tuned Balanced`, con `C=0.3`, peso positivo `2.8` y umbral OOF `0.51`; cumplio 8/8 KPI en prueba independiente. La version, configuracion, comparacion, metricas, matriz, intervalos bootstrap, calibracion e importancias quedan en el artefacto y en la base de datos. Los archivos auditables se generan en `ml/reports/` (`model_comparison.csv`, `threshold_analysis.csv`, `test_predictions.csv`, `metrics.json` y `TRAINING_SUMMARY.md`).

## Pruebas

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --file docs\openapi.yml --validate
coverage run manage.py test --verbosity 2
coverage report --fail-under=80
```

La suite actual contiene **65 pruebas** y alcanza **82.9 % de cobertura** de líneas/ramas según la configuración del proyecto. Cubre acceso protegido, rotación y expiración de tokens, roles y API keys, auditoría, idempotencia, aislamiento entre analistas, validación semántica, cabeceras CSV, clientes, predicción, recomendaciones de retención, recuperación de fallos en lotes, exportación segura, readiness, modelo, dashboard y compatibilidad Colab/Django.

La integración continua repite estas comprobaciones con SQLite y ejecuta la suite completa sobre PostgreSQL. Para levantar localmente el backend y PostgreSQL en contenedores:

```powershell
docker compose up --build
```

La trazabilidad completa de los casos CP-00 a CP-18 del documento se encuentra en
[`docs/MATRIZ_PRUEBAS.md`](docs/MATRIZ_PRUEBAS.md).
Los registros individuales con resultados, evidencias, incidencias y observaciones estan en
[`docs/REGISTRO_EJECUCION_CP00_CP18.md`](docs/REGISTRO_EJECUCION_CP00_CP18.md).

La preparación de un entorno público se documenta en [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).
