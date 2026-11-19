from rest_framework.permissions import BasePermission

from .models import CredencialAPI


class TieneAlcanceIntegracion(BasePermission):
    message = "La credencial no posee el alcance requerido para esta operación."

    def has_permission(self, request, view):
        if not isinstance(request.auth, CredencialAPI):
            return True
        required = getattr(view, "required_scope", None)
        return not required or required in request.auth.alcances
