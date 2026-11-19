from rest_framework.views import exception_handler

from integraciones.request_id import get_request_id


def api_exception_handler(exc, context):
    """Normaliza errores para que el frontend reciba siempre el mismo contrato."""
    response = exception_handler(exc, context)
    if response is not None:
        request_id = get_request_id(context.get("request"))
        response.data = {
            "error": True,
            "codigo": getattr(exc, "default_code", "error"),
            "detalle": response.data,
            "request_id": request_id,
        }
        response["X-Request-ID"] = request_id
        response["X-API-Version"] = "1.0"
        response["Cache-Control"] = "no-store"
    return response
