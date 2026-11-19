from django.contrib import admin

from .models import CredencialAPI


@admin.register(CredencialAPI)
class CredencialAPIAdmin(admin.ModelAdmin):
    list_display = ("nombre", "prefijo", "usuario", "activa", "expira_en", "ultimo_uso_en")
    list_filter = ("activa", "alcances")
    search_fields = ("nombre", "prefijo", "usuario__username", "usuario__email")
    readonly_fields = ("prefijo", "secreto_hash", "ultimo_uso_en", "creado_en")

    def has_add_permission(self, request):
        # El secreto solo puede mostrarse una vez; se crea mediante crear_credencial_api.
        return False
