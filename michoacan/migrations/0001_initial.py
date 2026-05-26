# =====================================================================
# Migración inicial de la app "michoacan".
#
# Crea las 4 tablas del esquema:
#   - Entidad           (32 entidades federativas)
#   - Delito            (17 tipos de delito ONC)
#   - Municipio         (2,469 municipios MX, FK a Entidad)
#   - RegistroDelito    (carpetas y tasa por municipio-delito-periodo)
#
# La migración es declarativa (sin RunPython). Para poblar las tablas
# usa los comandos: limpiar_csv + importar_csv.
# =====================================================================
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Entidad",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("cve_inegi", models.IntegerField(unique=True)),
                ("nombre", models.CharField(max_length=80)),
            ],
            options={
                "verbose_name": "Entidad federativa",
                "verbose_name_plural": "Entidades federativas",
                "ordering": ["nombre"],
            },
        ),
        migrations.CreateModel(
            name="Delito",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("id_delito", models.IntegerField(unique=True)),
                ("nombre", models.CharField(max_length=80)),
                ("es_total_agregado", models.BooleanField(default=False)),
            ],
            options={
                "verbose_name": "Tipo de delito",
                "verbose_name_plural": "Tipos de delito",
                "ordering": ["nombre"],
            },
        ),
        migrations.CreateModel(
            name="Municipio",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("cve_inegi", models.IntegerField(unique=True)),
                ("nombre", models.CharField(max_length=120)),
                (
                    "entidad",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="municipios",
                        to="michoacan.entidad",
                    ),
                ),
            ],
            options={
                "verbose_name": "Municipio",
                "verbose_name_plural": "Municipios",
                "ordering": ["nombre"],
            },
        ),
        migrations.CreateModel(
            name="RegistroDelito",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("periodo", models.CharField(max_length=7)),
                ("carpetas", models.IntegerField()),
                ("tasa", models.FloatField()),
                (
                    "delito",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="registros",
                        to="michoacan.delito",
                    ),
                ),
                (
                    "municipio",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="registros",
                        to="michoacan.municipio",
                    ),
                ),
            ],
            options={
                "verbose_name": "Registro de delito",
                "verbose_name_plural": "Registros de delito",
                "ordering": ["municipio__nombre"],
                "indexes": [
                    models.Index(
                        fields=["periodo", "delito"],
                        name="idx_reg_periodo_delito",
                    ),
                ],
                "unique_together": {("municipio", "delito", "periodo")},
            },
        ),
    ]
