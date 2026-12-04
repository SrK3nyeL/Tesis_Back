from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("predicciones", "0003_loteprediccion_request_hash_and_more"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="versionmodelo",
            constraint=models.UniqueConstraint(
                condition=models.Q(("activo", True)),
                fields=("activo",),
                name="unique_active_model_version",
            ),
        ),
    ]
