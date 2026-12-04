import logging

from .models import CredencialAPI, RegistroAuditoria

logger = logging.getLogger("integraciones")


def registrar_evento(*, evento, resultado, request=None, usuario=None, request_id="",
                     recurso="", recurso_id="", detalle=None):
    """Registra metadatos operativos; nunca recibe cuerpos, tokens ni secretos."""
    if request is not None:
        usuario = usuario or (request.user if request.user.is_authenticated else None)
        request_id = request_id or request.headers.get("X-Request-ID", "")
        auth = getattr(request, "auth", None)
        prefix = auth.prefijo if isinstance(auth, CredencialAPI) else ""
    else:
        prefix = ""
    try:
        return RegistroAuditoria.objects.create(
            evento=evento,
            resultado=resultado,
            usuario=usuario,
            credencial_prefijo=prefix,
            request_id=request_id,
            recurso=recurso,
            recurso_id=str(recurso_id or ""),
            detalle=detalle or {},
        )
    except Exception:
        # Una indisponibilidad de la bitacora no debe duplicar ni interrumpir una
        # operacion ya completada, pero queda visible en el log de aplicacion.
        logger.exception("No se pudo registrar auditoria evento=%s", evento)
        return None
