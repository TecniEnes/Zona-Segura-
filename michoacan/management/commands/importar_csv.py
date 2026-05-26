# =====================================================================
# Comando: python manage.py importar_csv
#
# Lee data/onc-2026-04-limpio.csv (generado por 'limpiar_csv') y vuelca
# su contenido a la base de datos en los modelos Entidad, Municipio,
# Delito y RegistroDelito.
#
# Es idempotente para el periodo: si se vuelve a correr para el mismo
# periodo, primero borra los RegistroDelito de ese periodo y los re-crea.
# Los catálogos (Entidad, Municipio, Delito) se crean con get_or_create.
# =====================================================================
import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from michoacan.models import Entidad, Municipio, Delito, RegistroDelito


# Catálogo canónico INEGI con nombres en español acentuados.
# El CSV de la ONC trae nombres sin acentos ("Michoacan", "Ciudad de Mexico").
# El match se hace por cve_inegi (numérico, estable); para guardar usamos
# las formas canónicas de abajo para que el frontend se vea correcto.
ENTIDADES_CANONICAS = {
    1: "Aguascalientes",
    2: "Baja California",
    3: "Baja California Sur",
    4: "Campeche",
    5: "Coahuila de Zaragoza",
    6: "Colima",
    7: "Chiapas",
    8: "Chihuahua",
    9: "Ciudad de México",
    10: "Durango",
    11: "Guanajuato",
    12: "Guerrero",
    13: "Hidalgo",
    14: "Jalisco",
    15: "México",
    16: "Michoacán de Ocampo",
    17: "Morelos",
    18: "Nayarit",
    19: "Nuevo León",
    20: "Oaxaca",
    21: "Puebla",
    22: "Querétaro",
    23: "Quintana Roo",
    24: "San Luis Potosí",
    25: "Sinaloa",
    26: "Sonora",
    27: "Tabasco",
    28: "Tamaulipas",
    29: "Tlaxcala",
    30: "Veracruz de Ignacio de la Llave",
    31: "Yucatán",
    32: "Zacatecas",
}

# Delitos cuyo nombre indica un agregado (no un delito individual).
DELITOS_AGREGADOS = {"Total de delitos"}

ENTRADA = Path(settings.BASE_DIR) / "data" / "onc-2026-04-limpio.csv"


class Command(BaseCommand):
    help = "Importa onc-2026-04-limpio.csv a la base de datos (32 entidades)."

    def handle(self, *args, **opts):
        if not ENTRADA.exists():
            self.stderr.write(self.style.ERROR(
                f"No existe {ENTRADA}. Corre primero: python manage.py limpiar_csv"
            ))
            return

        with ENTRADA.open(encoding="utf-8") as f:
            filas = list(csv.DictReader(f))

        if not filas:
            self.stderr.write(self.style.ERROR("El CSV limpio está vacío."))
            return

        periodo = filas[0]["periodo"]
        self.stdout.write(f"Importando {len(filas):,} filas del periodo {periodo}...")

        with transaction.atomic():

            # --- (1) Catálogo de Entidades ---
            # Se crean las 32 con nombres acentuados canónicos.
            entidades = {}
            for cve, nombre in ENTIDADES_CANONICAS.items():
                ent, _ = Entidad.objects.get_or_create(
                    cve_inegi=cve,
                    defaults={"nombre": nombre},
                )
                entidades[cve] = ent

            # --- (2) Catálogo de Municipios ---
            # Cada municipio queda vinculado a su entidad por cve_inegi.
            municipios = {}
            for f in filas:
                cve_m = int(f["cve_municipio"])
                if cve_m in municipios:
                    continue
                cve_e = int(f["cve_entidad"])
                municipios[cve_m], _ = Municipio.objects.get_or_create(
                    cve_inegi=cve_m,
                    defaults={
                        "nombre": f["municipio"],
                        "entidad": entidades[cve_e],
                    },
                )

            # --- (3) Catálogo de Delitos ---
            delitos = {}
            for f in filas:
                id_d = int(f["id_delito"])
                if id_d in delitos:
                    continue
                delitos[id_d], _ = Delito.objects.get_or_create(
                    id_delito=id_d,
                    defaults={
                        "nombre": f["delito"],
                        "es_total_agregado": f["delito"] in DELITOS_AGREGADOS,
                    },
                )

            # --- (4) Registros: idempotencia por borrado del periodo ---
            borrados, _ = RegistroDelito.objects.filter(periodo=periodo).delete()
            if borrados:
                self.stdout.write(f"  Borrados {borrados:,} registros previos del periodo {periodo}.")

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

            # bulk_create con batch para no inflar la memoria.
            RegistroDelito.objects.bulk_create(registros, batch_size=1000)

        # --- Reporte ---
        self.stdout.write(self.style.SUCCESS("\n=== IMPORTACIÓN TERMINADA ==="))
        self.stdout.write(f"  Entidades en DB:        {Entidad.objects.count()}")
        self.stdout.write(f"  Municipios en DB:       {Municipio.objects.count()}")
        self.stdout.write(f"  Delitos en DB:          {Delito.objects.count()}")
        self.stdout.write(f"  Registros para {periodo}: {RegistroDelito.objects.filter(periodo=periodo).count():,}")
        michoacan_count = Municipio.objects.filter(entidad__cve_inegi=16).count()
        self.stdout.write(f"  Municipios de Michoacán: {michoacan_count}")
