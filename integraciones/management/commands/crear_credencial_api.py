from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from integraciones.models import CredencialAPI
from usuarios.models import Usuario


class Command(BaseCommand):
    help = "Crea una credencial API y muestra su secreto una sola vez."

    def add_arguments(self, parser):
        parser.add_argument("--usuario", required=True)
        parser.add_argument("--nombre", required=True)
        parser.add_argument("--dias", type=int, default=90)
        parser.add_argument("--alcances", default="validate,predict,batch")

    def handle(self, *args, **options):
        try:
            user = Usuario.objects.get(username=options["usuario"], is_active=True)
        except Usuario.DoesNotExist as exc:
            raise CommandError("El usuario no existe o está inactivo.") from exc
        if options["dias"] <= 0:
            raise CommandError("--dias debe ser mayor que cero.")
        scopes = [value.strip() for value in options["alcances"].split(",") if value.strip()]
        try:
            credential, raw_key = CredencialAPI.generar(
                usuario=user,
                nombre=options["nombre"],
                alcances=scopes,
                expira_en=timezone.now() + timedelta(days=options["dias"]),
            )
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Credencial creada: {credential.nombre}"))
        self.stdout.write(f"Expira: {credential.expira_en.isoformat()}")
        self.stdout.write(f"Alcances: {', '.join(credential.alcances)}")
        self.stdout.write(self.style.WARNING("Guarde esta clave ahora; no volverá a mostrarse:"))
        self.stdout.write(raw_key)
