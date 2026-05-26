# =====================================================================
# Comando: python manage.py limpiar_csv
#
# Procesa TODOS los archivos data/onc-YYYY-MM.csv y genera por cada
# uno un data/onc-YYYY-MM-limpio.csv listo para 'importar_csv'.
#
# Limpiezas aplicadas en cada archivo:
#   1) Repara filas con 10 campos (coma sin escapar en el nombre del
#      municipio "Heroica Villa Tezoatlán..." de Oaxaca).
#   2) Descarta filas con tasa no numérica ("false" en municipios sin
#      geolocalización, ej. cve 16999 "No Especificado").
#   3) Castea tipos: cve y carpetas a int, tasa a float.
#   4) Imprime reporte por archivo + resumen total.
#
# Nota: si solo existe el CSV legacy data/onc-2026-04.csv, también
# se procesa para mantener compatibilidad con instalaciones previas.
# =====================================================================
import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


DATA_DIR = Path(settings.BASE_DIR) / "data"

COLUMNAS_ESPERADAS = [
    "inegi_entidad", "entidad", "inegi_municipio", "municipio",
    "id_delito", "delito", "carpetas", "tasa", "fecha",
]

COLUMNAS_SALIDA = [
    "cve_entidad", "entidad", "cve_municipio", "municipio",
    "id_delito", "delito", "carpetas", "tasa", "periodo",
]


def localizar_csvs() -> list[Path]:
    """Devuelve la lista de CSVs a procesar.

    Prioridad:
      1. Archivos onc-YYYY-MM.csv (snapshots por mes — formato nuevo).
      2. onc-2026-04.csv y onc-datos-abiertos.csv (formato legacy).
    """
    nuevos = sorted(DATA_DIR.glob("onc-[0-9][0-9][0-9][0-9]-[0-9][0-9].csv"))
    if nuevos:
        return nuevos
    legacy = [
        DATA_DIR / "onc-2026-04.csv",
        DATA_DIR / "onc-datos-abiertos.csv",
    ]
    return [p for p in legacy if p.exists()]


def procesar_archivo(entrada: Path, stdout):
    """Lee `entrada`, aplica limpiezas y escribe un -limpio.csv hermano.
    Devuelve un dict con métricas para el reporte agregado."""
    salida = entrada.with_name(entrada.stem + "-limpio.csv")

    total = 0
    reparadas = 0
    descartadas = 0
    validas = []
    entidades = set()
    municipios = set()
    delitos = set()
    periodos = set()

    with entrada.open(encoding="utf-8", newline="") as f:
        lector = csv.reader(f)
        cabecera = next(lector)
        if cabecera != COLUMNAS_ESPERADAS:
            stdout.write(f"  [{entrada.name}] cabecera inesperada, saltado")
            return None

        for fila in lector:
            total += 1
            # (1) Reparación de filas 10 cols.
            if len(fila) == 10:
                fila = fila[:3] + [fila[3] + "," + fila[4]] + fila[5:]
                reparadas += 1
            if len(fila) != 9:
                continue
            # (2)(3) Casting y descarte de tasa no numérica.
            try:
                reg = {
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
                descartadas += 1
                continue
            validas.append(reg)
            entidades.add(reg["cve_entidad"])
            municipios.add(reg["cve_municipio"])
            delitos.add(reg["id_delito"])
            periodos.add(reg["periodo"])

    with salida.open("w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUMNAS_SALIDA)
        escritor.writeheader()
        escritor.writerows(validas)

    return {
        "entrada": entrada.name,
        "salida": salida.name,
        "total": total,
        "reparadas": reparadas,
        "descartadas": descartadas,
        "validas": len(validas),
        "entidades": len(entidades),
        "municipios": len(municipios),
        "delitos": len(delitos),
        "periodos": sorted(periodos),
    }


class Command(BaseCommand):
    help = "Limpia todos los CSVs onc-YYYY-MM.csv en data/."

    def handle(self, *args, **opts):
        archivos = localizar_csvs()
        if not archivos:
            self.stderr.write(self.style.ERROR(
                f"No encontré CSVs en {DATA_DIR}/. Corre primero descargar_csvs."
            ))
            return

        resultados = []
        for entrada in archivos:
            self.stdout.write(f"\n→ Procesando {entrada.name}")
            r = procesar_archivo(entrada, self.stdout)
            if r:
                resultados.append(r)
                self.stdout.write(
                    f"  filas: {r['total']:,}  válidas: {r['validas']:,}  "
                    f"descartadas: {r['descartadas']}  reparadas: {r['reparadas']}  "
                    f"periodos: {','.join(r['periodos'])}"
                )

        # Resumen agregado.
        if not resultados:
            return
        total_validas = sum(r["validas"] for r in resultados)
        periodos = sorted({p for r in resultados for p in r["periodos"]})
        self.stdout.write(self.style.SUCCESS("\n=== LIMPIEZA TERMINADA ==="))
        self.stdout.write(f"  Archivos procesados:        {len(resultados)}")
        self.stdout.write(f"  Filas válidas totales:      {total_validas:,}")
        self.stdout.write(f"  Periodos únicos detectados: {len(periodos)} ({periodos[0]} … {periodos[-1]})")
