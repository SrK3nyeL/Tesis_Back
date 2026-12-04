# Despliegue seguro

Esta guía cubre la preparación de Django. El dominio, certificado TLS, servidor WSGI/ASGI y proxy inverso dependen de la infraestructura elegida.

## Inicio reproducible con Docker

El repositorio incluye una imagen de Django/Gunicorn y PostgreSQL 17 para validar portabilidad sin depender de SQLite:

```powershell
Copy-Item .env.production.example .env
docker compose up --build
```

Antes de usarlo fuera de una máquina local, reemplace `DJANGO_SECRET_KEY`, `DB_PASSWORD`, dominios y opciones HTTPS. El `docker-compose.yml` incluido publica HTTP local deliberadamente; TLS debe terminar en un proxy inverso y las variables seguras deben activarse en el despliegue real.

## 1. Configuración

Copie `.env.production.example` como `.env` en el servidor y reemplace todos los valores de ejemplo. Genere una clave segura sin guardarla en el historial del repositorio:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Requisitos mínimos:

- `DJANGO_DEBUG=False`;
- PostgreSQL con usuario exclusivo y contraseña propia;
- `SESSION_COOKIE_SECURE=True` y `CSRF_COOKIE_SECURE=True`;
- redirección HTTPS y HSTS únicamente después de comprobar el certificado;
- dominios exactos en `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` y `CORS_ALLOWED_ORIGINS`.

## 2. Preparación

```powershell
python manage.py check --deploy
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py createsuperuser
```

No utilice `manage.py runserver` para atender tráfico público. Ejecute `config.wsgi:application` o `config.asgi:application` con un servidor de producción y coloque un proxy HTTPS delante.

## 3. Cuenta de integración

Cree un usuario activo destinado al sistema consumidor y después una clave independiente:

```powershell
python manage.py crear_credencial_api --usuario integrador --nombre "CRM principal" --dias 90 --alcances validate,predict,batch
```

La clave se muestra una vez. Guárdela en el gestor de secretos del consumidor, nunca en código, capturas, hojas de cálculo o repositorios. También puede administrarse desde `/credenciales-api/` con un usuario administrador.

## 4. Comprobaciones

- `GET /health/`: proceso y base de datos disponibles.
- `GET /ready/`: base de datos y artefacto del modelo listos.
- `GET /api/v1/integracion/esquema/`: contrato de entrada.
- `GET /api/schema/`: contrato OpenAPI descargable.
- `GET /api/docs/`: documentación y pruebas interactivas Swagger UI.

Antes de desplegar una versión ejecute:

```powershell
python manage.py check --deploy
python manage.py makemigrations --check --dry-run
python manage.py spectacular --file docs\openapi.yml --validate
coverage run manage.py test
coverage report --fail-under=80
```

El flujo de CI ejecuta la suite con SQLite y PostgreSQL. La cobertura mínima aceptada es 80 %.

El balanceador debe enviar tráfico únicamente cuando `/ready/` responda HTTP 200.

## 5. Operación

- rote las API keys antes de su expiración;
- revoque inmediatamente claves comprometidas;
- conserve copias cifradas de PostgreSQL y pruebe restauraciones;
- supervise errores 401, 403, 409, 429 y 503;
- no registre cuerpos JSON, contraseñas, tokens ni API keys;
- mantenga el artefacto Joblib bajo control de acceso y verifique su procedencia.
- revise periódicamente la bitácora `RegistroAuditoria` desde Django Admin;
- confirme que el SHA-256 y el tamaño del artefacto coincidan con la versión aprobada;
- configure la retención de la bitácora y las copias de seguridad según la política institucional.
