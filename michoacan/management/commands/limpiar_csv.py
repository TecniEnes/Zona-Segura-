# =====================================================================
# Comando: python manage.py limpiar_csv
#
# Lee data/onc-2026-04.csv (CSV crudo de la ONC con las 32 entidades),
# aplica limpieza y guarda data/onc-2026-04-limpio.csv listo para
# ser consumido por el comando 'importar_csv'.
#
# Limpiezas aplicadas:
#   1) Se reparan las 17 filas con coma sin escapar en el municipio
#      "Heroica Villa Tezoatlán..." (Oaxaca).
#   2) Se descartan filas con tasa no numérica (en el CSV aparecen como
#      "false" para municipios sin geolocalización, ej. "No Especificado"
#      cve 16999 de Michoacán).
#   3) Se castean los tipos: cve y carpetas a int, tasa a float.
#   4) Se imprime un reporte resumido al final.
#
# Nota v2.1: este comando ya NO filtra por entidad — procesa las 32
# entidades. El filtro por Michoacán se hace en las vistas/queries que
# lo necesiten.
# =====================================================================
import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


ENTRADA = Path(settings.BASE_DIR) / "data" / "onc-2026-04.csv"
SALIDA = Path(settings.BASE_DIR) / "data" / "onc-2026-04-limpio.csv"

COLUMNAS_ESPERADAS = [
    "inegi_entidad", "entidad", "inegi_municipio", "municipio",
    "id_delito", "delito", "carpetas", "tasa", "fecha",
]


class Command(BaseCommand):
    help = "Limpia onc-2026-04.csv y genera onc-2026-04-limpio.csv (las 32 entidades)."

    def handle(self, *args, **opts):
        if not ENTRADA.exists():
            self.stderr.write(self.style.ERROR(f"No existe: {ENTRADA}"))
            return

        total_leidas = 0
        filas_reparadas = 0
        filas_descartadas_tasa = 0
        filas_validas = []
        entidades_vistas = set()
        municipios_vistos = set()
        delitos_vistos = set()

        with ENTRADA.open(encoding="utf-8", newline="") as f:
            lector = csv.reader(f)
            cabecera = next(lector)

            if cabecera != COLUMNAS_ESPERADAS:
                self.stderr.write(self.style.ERROR(
                    f"Cabecera inesperada: {cabecera}"
                ))
                return

            for fila in lector:
                total_leidas += 1

                # --- (1) Reparación filas 10 cols ---
                # El nombre del municipio "Heroica Villa Tezoatlán De
                # Segura Y Luna, Cuna De La Independencia De Oaxaca"
                # contiene una coma sin escapar y se parte en 2 campos.
                if len(fila) == 10:
                    fila = (
                        fila[:3]
                        + [fila[3] + "," + fila[4]]
                        + fila[5:]
                    )
                    filas_reparadas += 1

                if len(fila) != 9:
                    continue

                # --- (2) Casting de tipos ---
                # Si tasa viene como "false" (municipios sin geo), la
                # fila se descarta — no aporta al mapa.
                try:
                    registro = {
                        "cve_entidad": int(fila[0]),
                        "entidad": fila[1].strip(),
                        "cve_municipio": int(fila[2]),
                        "municipio": fila[3].strip(),
                        "id_delito": int(fila[4]),
                        "delito": fila[5].strip(),
                        "carpetas": int(fila[6]),
                        "tasa": float(fila[7]),
                        "periodo": fila[8].strip(),
                    }
                except ValueError:
                    filas_descartadas_tasa += 1
                    continue

                filas_validas.append(registro)
                entidades_vistas.add(registro["cve_entidad"])
                municipios_vistos.add(registro["cve_municipio"])
                delitos_vistos.add(registro["id_delito"])

        # --- Escritura ---
        SALIDA.parent.mkdir(parents=True, exist_ok=True)
        with SALIDA.open("w", encoding="utf-8", newline="") as f:
            escritor = csv.DictWriter(
                f,
                fieldnames=[
                    "cve_entidad", "entidad", "cve_municipio", "municipio",
                    "id_delito", "delito", "carpetas", "tasa", "periodo",
                ],
            )
            escritor.writeheader()
            escritor.writerows(filas_validas)

        # --- Reporte ---
        self.stdout.write(self.style.SUCCESS("\n=== LIMPIEZA TERMINADA ==="))
        self.stdout.write(f"  Filas leídas (totales):       {total_leidas:,}")
        self.stdout.write(f"  Filas reparadas (10→9 cols):  {filas_reparadas}")
        self.stdout.write(f"  Filas descartadas (tasa NaN): {filas_descartadas_tasa}")
        self.stdout.write(f"  Filas válidas retenidas:      {len(filas_validas):,}")
        self.stdout.write(f"  Entidades únicas:             {len(entidades_vistas)}")
        self.stdout.write(f"  Municipios únicos:            {len(municipios_vistos)}")
        self.stdout.write(f"  Delitos únicos:               {len(delitos_vistos)}")
        self.stdout.write(f"  Salida: {SALIDA}")

        if len(entidades_vistas) != 32:
            self.stdout.write(self.style.WARNING(
                f"  ⚠ Se esperaban 32 entidades y se vieron {len(entidades_vistas)}"
            ))
