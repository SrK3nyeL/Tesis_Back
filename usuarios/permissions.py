from rest_framework.permissions import BasePermission

from .models import Usuario


def puede_ver_global(user):
    return bool(
        user.is_authenticated
        and (user.is_staff or user.rol in {Usuario.Rol.INVESTIGADOR, Usuario.Rol.ADMINISTRADOR})
    )


class EsAdministrador(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user.is_authenticated
            and (request.user.is_staff or request.user.rol == Usuario.Rol.ADMINISTRADOR)
        )


class EsInvestigadorOAdministrador(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user.is_authenticated
            and request.user.rol in {Usuario.Rol.INVESTIGADOR, Usuario.Rol.ADMINISTRADOR}
        )
