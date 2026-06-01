# Pablo 
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 TecniEnes — ENES Morelia, UNAM

# =====================================================================
# Modelos de la app "michoacan".
#
# El CSV original (data/onc-2026-04.csv) tiene una fila por cada
# combinación de (municipio, delito, periodo) con sus métricas
# "carpetas" (carpetas de investigación abiertas) y "tasa" (por
# cada 100 mil habitantes).
#
# Normalizamos esa estructura en 3 tablas para evitar duplicar
# nombres de municipios/delitos en cada fila y para poder hacer
# consultas eficientes desde la API:
#
#     Municipio  ─┐
#                 ├──< RegistroDelito (carpetas, tasa, periodo)
#     Delito    ─┘
#
# Solo hay 1 periodo en la fuente actual ("2026-04"), pero dejamos
# la columna periodo para que en el futuro se puedan cargar más
# snapshots sin cambiar el esquema.
# =====================================================================
from django.db import models


class Entidad(models.Model):
    """Una entidad federativa de México (32 en total). Catálogo a nivel
    estado, usado por la vista nacional y como agrupador de municipios."""

    # Clave INEGI de la entidad (1 a 32). Ejemplo: 16 = Michoacán de Ocampo.
    cve_inegi = models.IntegerField(unique=True)

    # Nombre legible. En el CSV de la ONC viene sin acentos
    # ("Michoacan"); aquí guardamos la forma con acentos para el frontend.
    nombre = models.CharField(max_length=80)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "Entidad federativa"
        verbose_name_plural = "Entidades federativas"

    def __str__(self):
        return f"{self.nombre} ({self.cve_inegi:02d})"


class Municipio(models.Model):
    """Un municipio. La DB carga los 2,469 municipios del país (todas las
    entidades) pero el foco del estudio particular es Michoacán (113)."""

    # FK a su entidad federativa. on_delete=PROTECT porque borrar una
    # entidad y dejar municipios huérfanos sería un bug semántico, no
    # un caso esperado.
    entidad = models.ForeignKey(
        Entidad,
        on_delete=models.PROTECT,
        related_name="municipios",
    )

    # Clave INEGI del municipio (5 dígitos: 2 entidad + 3 municipio).
    # Ejemplo: 16001 = Acuitzio (Michoacán municipio 001).
    # La marcamos unique para evitar duplicados al re-importar.
    cve_inegi = models.IntegerField(unique=True)

    # Nombre legible del municipio.
    nombre = models.CharField(max_length=120)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "Municipio"
        verbose_name_plural = "Municipios"

    def __str__(self):
        return f"{self.nombre} ({self.cve_inegi})"


class Delito(models.Model):
    """Un tipo de delito catalogado por la ONC (17 en total: 16 delitos
    individuales + 1 agregado 'Total de delitos')."""

    # ID interno del delito según la ONC. Ejemplo: 1100 = Homicidio doloso.
    id_delito = models.IntegerField(unique=True)

    # Nombre legible. Ejemplo: "Homicidio doloso".
    nombre = models.CharField(max_length=80)

    # True solo para la categoría "Total de delitos" (es una suma,
    # no un delito en sí). Permite excluirla al graficar individuales.
    es_total_agregado = models.BooleanField(default=False)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "Tipo de delito"
        verbose_name_plural = "Tipos de delito"

    def __str__(self):
        return self.nombre


class RegistroDelito(models.Model):
    """Una fila del CSV: para un municipio + delito + periodo, cuántas
    carpetas se abrieron y cuál fue la tasa por 100k habitantes."""

    # Relaciones a las dos tablas de catálogo.
    # on_delete=CASCADE: si borras un municipio o delito, sus registros
    # también desaparecen (consistencia).
    municipio = models.ForeignKey(
        Municipio,
        on_delete=models.CASCADE,
        related_name="registros",
    )
    delito = models.ForeignKey(
        Delito,
        on_delete=models.CASCADE,
        related_name="registros",
    )

    # Periodo en formato "YYYY-MM". Lo guardamos como string para
    # mantener simpleza (no necesitamos aritmética de fechas).
    periodo = models.CharField(max_length=7)

    # Métricas de la ONC.
    carpetas = models.IntegerField()  # nº absoluto de carpetas de investigación
    tasa = models.FloatField()        # carpetas por cada 100,000 habitantes

    class Meta:
        # Garantiza que no se duplique el mismo trío (municipio, delito, periodo).
        # Importante para que la re-importación sea idempotente.
        unique_together = ("municipio", "delito", "periodo")

        # Índice compuesto: la consulta más frecuente del frontend es
        # "dame todos los registros del periodo X para el delito Y" (para
        # colorear el mapa). Este índice la hace casi instantánea.
        # El name explícito hace la migración predecible.
        indexes = [
            models.Index(
                fields=["periodo", "delito"],
                name="idx_reg_periodo_delito",
            ),
        ]

        ordering = ["municipio__nombre"]
        verbose_name = "Registro de delito"
        verbose_name_plural = "Registros de delito"

    def __str__(self):
        return f"{self.municipio.nombre} | {self.delito.nombre} | {self.periodo}"
