# =====================================================================
# Comando: python manage.py descargar_csvs [--desde YYYY-MM] [--hasta YYYY-MM]
#
# Descarga el CSV de la ONC para cada mes en el rango pedido. Cada
# snapshot mensual se guarda como data/onc-YYYY-MM.csv.
#
# El endpoint que sirve los datos (export/csv) requiere los 7 params
# que el frontend de la ONC pasa, además del header Referer.
# =====================================================================
import datetime
import urllib.request
import urllib.error
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


URL_BASE = "https://delitosmexico.onc.org.mx/v1.0/export/csv"
USER_AGENT = "Mozilla/5.0 (TecniEnes ZonaSegura) ONC-export-script"
REFERER = "https://delitosmexico.onc.org.mx"

# Carpeta destino: data/ del proyecto.
DESTINO = Path(settings.BASE_DIR) / "data"


def meses_en_rango(desde: str, hasta: str):
    """Genera tuples (año, mes) desde 'YYYY-MM' a 'YYYY-MM' (incluyendo
    ambos extremos). Útil para iterar snapshots mensuales."""
    y1, m1 = map(int, desde.split("-"))
    y2, m2 = map(int, hasta.split("-"))
    cur = datetime.date(y1, m1, 1)
    fin = datetime.date(y2, m2, 1)
    while cur <= fin:
        yield cur.year, cur.month
        # Avanzar un mes (sin importar dateutil para mantener cero deps).
        if cur.month == 12:
            cur = cur.replace(year=cur.year + 1, month=1)
        else:
            cur = cur.replace(month=cur.month + 1)


def descargar_mes(year: int, month: int) -> bytes:
    """Hace la petición al endpoint con los 7 params requeridos."""
    params = (
        f"delito=0&year={year}&period={month}"
        "&inegiEntidad=0&inegiMunicipality=0&group=month&search="
    )
    url = f"{URL_BASE}?{params}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Referer": REFERER},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


class Command(BaseCommand):
    help = "Descarga los CSVs históricos de ONC mes a mes."

    def add_arguments(self, parser):
        parser.add_argument(
            "--desde", default="2024-01",
            help="Mes inicial en formato YYYY-MM (default: 2024-01).",
        )
        parser.add_argument(
            "--hasta", default="2026-04",
            help="Mes final en formato YYYY-MM (default: 2026-04).",
        )
        parser.add_argument(
            "--forzar", action="store_true",
            help="Re-descarga aunque el archivo ya exista.",
        )

    def handle(self, *args, **opts):
        DESTINO.mkdir(parents=True, exist_ok=True)
        desde, hasta = opts["desde"], opts["hasta"]
        forzar = opts["forzar"]

        total = 0
        saltados = 0
        descargados = 0
        fallos = []

        for year, month in meses_en_rango(desde, hasta):
            total += 1
            destino = DESTINO / f"onc-{year}-{month:02d}.csv"

            if destino.exists() and not forzar:
                self.stdout.write(f"  [SKIP] {destino.name} ya existe")
                saltados += 1
                continue

            try:
                contenido = descargar_mes(year, month)
                # Mínimo: que tenga más que solo la cabecera (~85 bytes).
                if len(contenido) < 1000:
                    self.stdout.write(self.style.WARNING(
                        f"  [VACIO] {destino.name} ({len(contenido)}b) — el servidor no devolvió datos"
                    ))
                    fallos.append(f"{year}-{month:02d}")
                    continue
                destino.write_bytes(contenido)
                lineas = contenido.count(b"\n")
                self.stdout.write(self.style.SUCCESS(
                    f"  [OK]   {destino.name} ({len(contenido):,}b, {lineas:,} filas)"
                ))
                descargados += 1
            except urllib.error.URLError as e:
                self.stderr.write(self.style.ERROR(
                    f"  [FAIL] {destino.name}: {e}"
                ))
                fallos.append(f"{year}-{month:02d}")

        # Reporte final.
        self.stdout.write(self.style.SUCCESS("\n=== DESCARGA TERMINADA ==="))
        self.stdout.write(f"  Total meses:  {total}")
        self.stdout.write(f"  Descargados:  {descargados}")
        self.stdout.write(f"  Ya existían:  {saltados}")
        if fallos:
            self.stdout.write(self.style.WARNING(
                f"  Fallidos: {len(fallos)} ({', '.join(fallos)})"
            ))
