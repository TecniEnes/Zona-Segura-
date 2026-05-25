# =====================================================================
# Comando: python manage.py limpiar_csv
#
# Lee data/onc-2026-04.csv (CSV crudo descargado de la ONC, contiene
# las 32 entidades de México), aplica limpieza y filtra solo Michoacán.
# El resultado se guarda en data/michoacan-2026-04-limpio.csv, listo
# para ser consumido por el comando 'importar_csv'.
#
# Limpiezas aplicadas:
#   1) Se reparan las 17 filas con coma sin escapar en el municipio
#      "Heroica Villa Tezoatlán..." (Oaxaca). No afectan a Michoacán
#      pero el script debe ser robusto si más adelante se filtran
#      otros estados.
#   2) Se filtra entidad == "Michoacan" (en el CSV viene sin acento).
#   3) Se castean los tipos: cve y carpetas a int, tasa a float.
#   4) Se valida que existan 114 municipios (los esperados).
#   5) Se imprime un reporte resumido al final.
# =====================================================================
import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


# Rutas relativas al BASE_DIR del proyecto Django.
ENTRADA = Path(settings.BASE_DIR) / "data" / "onc-2026-04.csv"
SALIDA = Path(settings.BASE_DIR) / "data" / "michoacan-2026-04-limpio.csv"

# Columnas esperadas en el CSV de la ONC, en este orden exacto.
COLUMNAS = [
    "inegi_entidad", "entidad", "inegi_municipio", "municipio",
    "id_delito", "delito", "carpetas", "tasa", "fecha",
]


class Command(BaseCommand):
    help = "Limpia onc-2026-04.csv y genera michoacan-2026-04-limpio.csv."

    def handle(self, *args, **opts):
        # --- Validación de entrada ---
        if not ENTRADA.exists():
            self.stderr.write(self.style.ERROR(f"No existe: {ENTRADA}"))
            return

        # Contadores para el reporte final.
        total_leidas = 0
        filas_reparadas = 0
        filas_michoacan = []
        municipios_vistos = set()
        delitos_vistos = set()

        # --- Lectura cruda del CSV ---
        # Usamos el módulo csv estándar (no pandas) para tener control
        # fino sobre filas mal formadas sin tener que añadir más
        # dependencias al proyecto.
        with ENTRADA.open(encoding="utf-8", newline="") as f:
            lector = csv.reader(f)
            cabecera = next(lector)  # nos saltamos la primera fila

            # Validamos que la cabecera sea la esperada.
            if cabecera != COLUMNAS:
                self.stderr.write(self.style.ERROR(
                    f"Cabecera inesperada: {cabecera}"
                ))
                return

            for fila in lector:
                total_leidas += 1

                # --- (1) Reparación de filas con coma sin escapar ---
                # El municipio "Heroica Villa Tezoatlán De Segura Y Luna,
                # Cuna De La Independencia De Oaxaca" mete una coma
                # extra; csv.reader lo parte en 10 campos en lugar de 9.
                # Solución: unir cols [3] y [4] que son las partes
                # rotas del nombre del municipio.
                if len(fila) == 10:
                    fila = (
                        fila[:3]
                        + [fila[3] + "," + fila[4]]  # se vuelve a unir
                        + fila[5:]
                    )
                    filas_reparadas += 1

                # Si después de reparar sigue sin tener 9 campos,
                # la descartamos (no debería pasar con los datos actuales).
                if len(fila) != 9:
                    continue

                # --- (2) Filtro Michoacán ---
                # El CSV trae "Michoacan" sin acento; comparamos así.
                if fila[1] != "Michoacan":
                    continue

                # --- (3) Casting de tipos ---
                # Si algún campo numérico viene corrupto, saltamos la fila.
                try:
                    registro = {
                        "cve_entidad": int(fila[0]),
                        "entidad": fila[1],
                        "cve_municipio": int(fila[2]),
                        "municipio": fila[3].strip(),
                        "id_delito": int(fila[4]),
                        "delito": fila[5].strip(),
                        "carpetas": int(fila[6]),
                        "tasa": float(fila[7]),
                        "periodo": fila[8].strip(),
                    }
                except (ValueError, IndexError) as e:
                    self.stderr.write(self.style.WARNING(
                        f"Fila descartada por casting: {fila} ({e})"
                    ))
                    continue

                filas_michoacan.append(registro)
                municipios_vistos.add(
                    (registro["cve_municipio"], registro["municipio"])
                )
                delitos_vistos.add(
                    (registro["id_delito"], registro["delito"])
                )

        # --- Escritura del CSV limpio ---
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
            escritor.writerows(filas_michoacan)

        # --- Reporte final ---
        self.stdout.write(self.style.SUCCESS("\n=== LIMPIEZA TERMINADA ==="))
        self.stdout.write(f"  Filas leídas (totales):       {total_leidas:,}")
        self.stdout.write(f"  Filas reparadas (10→9 cols):  {filas_reparadas}")
        self.stdout.write(f"  Filas de Michoacán retenidas: {len(filas_michoacan):,}")
        self.stdout.write(f"  Municipios únicos:            {len(municipios_vistos)}")
        self.stdout.write(f"  Delitos únicos:               {len(delitos_vistos)}")
        self.stdout.write(f"  Salida: {SALIDA}")

        # Validación esperada: 114 municipios de Michoacán.
        if len(municipios_vistos) != 114:
            self.stdout.write(self.style.WARNING(
                f"  ⚠ Se esperaban 114 municipios y se vieron {len(municipios_vistos)}"
            ))
