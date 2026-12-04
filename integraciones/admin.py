from django.contrib import admin

from .models import CredencialAPI, RegistroAuditoria


@admin.register(CredencialAPI)
class CredencialAPIAdmin(admin.ModelAdmin):
    list_display = ("nombre", "prefijo", "usuario", "activa", "expira_en", "ultimo_uso_en")
    list_filter = ("activa", "alcances")
    search_fields = ("nombre", "prefijo", "usuario__username", "usuario__email")
    readonly_fields = ("prefijo", "secreto_hash", "ultimo_uso_en", "creado_en")

    def has_add_permission(self, request):
        # El secreto solo puede mostrarse una vez; se crea mediante crear_credencial_api.
        return False


@admin.register(RegistroAuditoria)
class RegistroAuditoriaAdmin(admin.ModelAdmin):
    list_display = ("creado_en", "evento", "resultado", "usuario", "request_id", "recurso", "recurso_id")
    list_filter = ("evento", "resultado", "creado_en")
    search_fields = ("request_id", "recurso_id", "usuario__username", "credencial_prefijo")
    readonly_fields = (
        "evento", "resultado", "usuario", "credencial_prefijo", "request_id",
        "recurso", "recurso_id", "detalle", "creado_en",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
