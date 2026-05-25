# =====================================================================
# Comando: python manage.py importar_csv
#
# Lee data/michoacan-2026-04-limpio.csv (generado previamente por el
# comando 'limpiar_csv') y vuelca su contenido a la base de datos
# en los modelos Municipio, Delito y RegistroDelito.
#
# Es idempotente: si se vuelve a correr para el mismo periodo, primero
# borra los RegistroDelito de ese periodo y luego los re-crea. Esto
# permite re-ejecutar la carga sin generar duplicados ni errores de
# unique_together.
#
# Catálogos (Municipio, Delito): se usan get_or_create para no
# borrarlos — son estables y otros periodos los compartirán.
# =====================================================================
import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from michoacan.models import Municipio, Delito, RegistroDelito


# Lista oficial de delitos agregados (suman varias categorías).
# Estos se marcan con el flag es_total_agregado=True para
# distinguirlos de delitos individuales al graficar.
DELITOS_AGREGADOS = {"Total de delitos"}

# Ruta al CSV limpio.
ENTRADA = Path(settings.BASE_DIR) / "data" / "michoacan-2026-04-limpio.csv"


class Command(BaseCommand):
    help = "Importa michoacan-2026-04-limpio.csv a la base de datos."

    def handle(self, *args, **opts):
        # --- Validación de entrada ---
        if not ENTRADA.exists():
            self.stderr.write(self.style.ERROR(
                f"No existe {ENTRADA}. Corre primero: python manage.py limpiar_csv"
            ))
            return

        # --- Lectura del CSV limpio ---
        # Es pequeño (~2k filas), lo cargamos completo en memoria.
        with ENTRADA.open(encoding="utf-8") as f:
            filas = list(csv.DictReader(f))

        if not filas:
            self.stderr.write(self.style.ERROR("El CSV limpio está vacío."))
            return

        # Asumimos que todas las filas son del mismo periodo (cierto
        # para el dataset actual). Lo tomamos de la primera fila.
        periodo = filas[0]["periodo"]
        self.stdout.write(f"Importando {len(filas):,} filas del periodo {periodo}...")

        # Toda la importación va dentro de una transacción: si algo
        # falla a mitad, no quedan datos parciales en la DB.
        with transaction.atomic():

            # --- (1) Catálogo de Municipios ---
            # Se construye una sola vez. get_or_create devuelve el
            # objeto si ya existe o lo crea si no.
            municipios = {}
            for f in filas:
                cve = int(f["cve_municipio"])
                if cve not in municipios:
                    municipios[cve], _ = Municipio.objects.get_or_create(
                        cve_inegi=cve,
                        defaults={"nombre": f["municipio"]},
                    )

            # --- (2) Catálogo de Delitos ---
            delitos = {}
            for f in filas:
                id_d = int(f["id_delito"])
                if id_d not in delitos:
                    delitos[id_d], _ = Delito.objects.get_or_create(
                        id_delito=id_d,
                        defaults={
                            "nombre": f["delito"],
                            "es_total_agregado": f["delito"] in DELITOS_AGREGADOS,
                        },
                    )

            # --- (3) Registros de delito ---
            # Borramos los registros existentes del mismo periodo para
            # que la operación sea idempotente. Luego hacemos bulk_create.
            borrados, _ = RegistroDelito.objects.filter(periodo=periodo).delete()
            if borrados:
                self.stdout.write(f"  Borrados {borrados} registros previos del periodo {periodo}.")

            # Construimos la lista de instancias (sin guardar todavía).
            registros = [
                RegistroDelito(
                    municipio=municipios[int(f["cve_municipio"])],
                    delito=delitos[int(f["id_delito"])],
                    periodo=f["periodo"],
                    carpetas=int(f["carpetas"]),
                    tasa=float(f["tasa"]),
                )
                for f in filas
            ]

            # bulk_create es muy eficiente: hace un solo INSERT con
            # todos los registros en lugar de uno por fila.
            RegistroDelito.objects.bulk_create(registros, batch_size=500)

        # --- Reporte final ---
        self.stdout.write(self.style.SUCCESS("\n=== IMPORTACIÓN TERMINADA ==="))
        self.stdout.write(f"  Municipios en DB:       {Municipio.objects.count()}")
        self.stdout.write(f"  Delitos en DB:          {Delito.objects.count()}")
        self.stdout.write(f"  Registros para {periodo}: {RegistroDelito.objects.filter(periodo=periodo).count()}")
