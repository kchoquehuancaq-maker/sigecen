from pathlib import Path

from django.db import migrations

SQL = (Path(__file__).resolve().parent.parent / "sql" / "motor_validacion.sql").read_text(encoding="utf-8")

REGLAS = [
    ("RV-01", "Geometría inválida", "Polígonos que se cruzan a sí mismos o con anillos mal cerrados (ST_IsValid).", {}, "AREAS"),
    ("RV-02", "Superposición entre áreas", "Áreas que se superponen por encima de la tolerancia.", {"tolerancia_m2": 1}, "AREAS"),
    ("RV-03", "Huecos entre áreas", "Vacíos encerrados por las áreas; los grandes se revisan con criterio territorial.",
     {"area_min_m2": 1, "umbral_grande_m2": 10000}, "AREAS"),
    ("RV-04", "Código duplicado o con formato incorrecto", "Códigos vacíos, repetidos o que no cumplen el formato de la capa.", {}, "AREAS"),
    ("RV-05", "Área que cruza límites administrativos", "Áreas que abarcan más de un municipio o unidad administrativa.", {}, "AREAS"),
    ("RV-06", "Carga de viviendas fuera de rango", "Áreas con más o menos viviendas que el rango definido para la capa.",
     {"min": 80, "max": 150}, "AREAS"),
    ("RV-07", "Vivienda sin área asignada", "Viviendas geocodificadas que no caen dentro de ninguna área.", {}, "VIVIENDAS"),
    ("RV-08", "Astillas", "Partes de polígono con área menor al mínimo.", {"area_min_m2": 500}, "AREAS"),
]


def cargar_reglas(apps, schema_editor):
    Regla = apps.get_model("sig", "ReglaValidacion")
    for codigo, nombre, desc, par, aplica in REGLAS:
        Regla.objects.update_or_create(codigo=codigo, defaults=dict(
            nombre=nombre, descripcion=desc, parametros=par, aplica_a=aplica, activa=True))


class Migration(migrations.Migration):
    dependencies = [("sig", "0001_initial")]
    operations = [
        migrations.RunSQL(SQL, reverse_sql=migrations.RunSQL.noop),
        migrations.RunPython(cargar_reglas, migrations.RunPython.noop),
    ]
