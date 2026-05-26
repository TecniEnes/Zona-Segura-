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

        self.stdout.write(
            f"Encontré {len(archivos)} CSV(s) limpios para procesar."
        )

        # Estrategia de memoria: procesamos UN archivo a la vez (un
        # periodo ≈ 42k filas ≈ ~10 MB en RAM). Antes cargábamos los
        # 28 a la vez (~500 MB) y la t2.micro de 1 GB hacía OOM.
        # Cada periodo va en su propia transacción atómica: si uno
        # falla, los anteriores ya están commiteados (más robusto que
        # una sola transacción gigante).

        # Catálogo Entidades: una sola vez al inicio.
        entidades = {}
        with transaction.atomic():
            for cve, nombre in ENTIDADES_CANONICAS.items():
                ent, _ = Entidad.objects.get_or_create(
                    cve_inegi=cve, defaults={"nombre": nombre},
                )
                entidades[cve] = ent

        # Catálogos Municipio + Delito: se rellenan incrementalmente
        # a medida que aparecen filas nuevas.
        municipios = {m.cve_inegi: m for m in Municipio.objects.all()}
        delitos = {d.id_delito: d for d in Delito.objects.all()}

        for entrada in archivos:
            with entrada.open(encoding="utf-8") as f:
                # csv.DictReader ya es un iterador (no carga todo en RAM
                # de golpe). Pero abajo lo materializamos por periodo
                # porque necesitamos hacer bulk_create.
                filas = list(csv.DictReader(f))

            if not filas:
                self.stdout.write(f"  [{entrada.name}] vacío, saltado")
                continue

            periodo = filas[0]["periodo"]

            with transaction.atomic():
                # Rellenar catálogos con cualquier municipio/delito nuevo
                # que aparezca en este archivo.
                for fila in filas:
                    cve_m = int(fila["cve_municipio"])
                    if cve_m not in municipios:
                        cve_e = int(fila["cve_entidad"])
                        municipios[cve_m] = Municipio.objects.create(
                            cve_inegi=cve_m,
                            nombre=fila["municipio"],
                            entidad=entidades[cve_e],
                        )
                    id_d = int(fila["id_delito"])
                    if id_d not in delitos:
                        delitos[id_d] = Delito.objects.create(
                            id_delito=id_d,
                            nombre=fila["delito"],
                            es_total_agregado=fila["delito"] in DELITOS_AGREGADOS,
                        )

                # Idempotencia: borrar registros previos del periodo.
                borrados, _ = RegistroDelito.objects.filter(periodo=periodo).delete()
                if borrados:
                    self.stdout.write(
                        f"  [{periodo}] borrados {borrados:,} previos"
                    )

                # Construir e insertar en bulk.
                registros = [
                    RegistroDelito(
                        municipio=municipios[int(fila["cve_municipio"])],
                        delito=delitos[int(fila["id_delito"])],
                        periodo=periodo,
                        carpetas=int(fila["carpetas"]),
                        tasa=float(fila["tasa"]),
                    )
                    for fila in filas
                ]
                RegistroDelito.objects.bulk_create(registros, batch_size=2000)
                self.stdout.write(
                    f"  [{periodo}] insertados {len(registros):,} registros"
                )

            # Liberar memoria entre archivos.
            del filas, registros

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
