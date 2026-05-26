# =====================================================================
# Comando: python manage.py importar_csv
#
# Lee TODOS los data/onc-*-limpio.csv generados por 'limpiar_csv' y
# vuelca su contenido a la base de datos. Soporta múltiples snapshots
# (un archivo por mes).
#
# Idempotencia: para cada periodo distinto encontrado, borra primero
# los RegistroDelito existentes de ese periodo y los re-crea. Permite
# re-ejecutar la carga sin generar duplicados.
# =====================================================================
import csv
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from michoacan.models import Entidad, Municipio, Delito, RegistroDelito


# Catálogo canónico INEGI (32 entidades con acentos correctos).
# Override de los nombres del CSV (que vienen sin acentos).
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

DELITOS_AGREGADOS = {"Total de delitos"}

DATA_DIR = Path(settings.BASE_DIR) / "data"


def localizar_csvs_limpios() -> list[Path]:
    """Devuelve los CSVs *-limpio.csv en orden cronológico."""
    return sorted(DATA_DIR.glob("onc-*-limpio.csv"))


class Command(BaseCommand):
    help = "Importa todos los onc-*-limpio.csv a la base de datos."

    def handle(self, *args, **opts):
        archivos = localizar_csvs_limpios()
        if not archivos:
            self.stderr.write(self.style.ERROR(
                "No encontré onc-*-limpio.csv en data/. Corre primero: python manage.py limpiar_csv"
            ))
            return

        # Cargamos todas las filas de todos los archivos a memoria; el
        # snapshot completo (28 meses ≈ 1.2M filas) son ~120MB en RAM,
        # manejable para la EC2 t2.micro/t3.micro.
        filas_por_periodo = defaultdict(list)
        for entrada in archivos:
            with entrada.open(encoding="utf-8") as f:
                for f_dict in csv.DictReader(f):
                    filas_por_periodo[f_dict["periodo"]].append(f_dict)

        if not filas_por_periodo:
            self.stderr.write(self.style.ERROR("Todos los CSVs limpios están vacíos."))
            return

        total_filas = sum(len(v) for v in filas_por_periodo.values())
        self.stdout.write(
            f"Encontré {len(filas_por_periodo)} periodo(s) "
            f"({sorted(filas_por_periodo)[0]} … {sorted(filas_por_periodo)[-1]}), "
            f"{total_filas:,} filas totales."
        )

        # Importación transaccional: si algo falla, no quedan a medias.
        with transaction.atomic():

            # (1) Catálogo Entidades (32, una sola vez).
            entidades = {}
            for cve, nombre in ENTIDADES_CANONICAS.items():
                ent, _ = Entidad.objects.get_or_create(
                    cve_inegi=cve, defaults={"nombre": nombre},
                )
                entidades[cve] = ent

            # (2) Catálogos Municipio + Delito a partir de todas las filas.
            municipios = {m.cve_inegi: m for m in Municipio.objects.all()}
            delitos = {d.id_delito: d for d in Delito.objects.all()}

            for filas in filas_por_periodo.values():
                for f in filas:
                    cve_m = int(f["cve_municipio"])
                    if cve_m not in municipios:
                        cve_e = int(f["cve_entidad"])
                        municipios[cve_m] = Municipio.objects.create(
                            cve_inegi=cve_m,
                            nombre=f["municipio"],
                            entidad=entidades[cve_e],
                        )
                    id_d = int(f["id_delito"])
                    if id_d not in delitos:
                        delitos[id_d] = Delito.objects.create(
                            id_delito=id_d,
                            nombre=f["delito"],
                            es_total_agregado=f["delito"] in DELITOS_AGREGADOS,
                        )

            # (3) RegistroDelito por periodo, con idempotencia.
            for periodo, filas in sorted(filas_por_periodo.items()):
                borrados, _ = RegistroDelito.objects.filter(periodo=periodo).delete()
                if borrados:
                    self.stdout.write(f"  Borrados {borrados:,} registros previos de {periodo}.")

                registros = [
                    RegistroDelito(
                        municipio=municipios[int(f["cve_municipio"])],
                        delito=delitos[int(f["id_delito"])],
                        periodo=periodo,
                        carpetas=int(f["carpetas"]),
                        tasa=float(f["tasa"]),
                    )
                    for f in filas
                ]
                RegistroDelito.objects.bulk_create(registros, batch_size=2000)
                self.stdout.write(f"  [{periodo}] insertados {len(registros):,}")

        # Reporte final.
        self.stdout.write(self.style.SUCCESS("\n=== IMPORTACIÓN TERMINADA ==="))
        self.stdout.write(f"  Entidades:                 {Entidad.objects.count()}")
        self.stdout.write(f"  Municipios:                {Municipio.objects.count():,}")
        self.stdout.write(f"  Delitos:                   {Delito.objects.count()}")
        self.stdout.write(f"  Registros totales:         {RegistroDelito.objects.count():,}")
        periodos_en_db = list(
            RegistroDelito.objects.values_list("periodo", flat=True).distinct().order_by("periodo")
        )
        self.stdout.write(f"  Periodos en DB ({len(periodos_en_db)}): {periodos_en_db[0]} … {periodos_en_db[-1]}")
