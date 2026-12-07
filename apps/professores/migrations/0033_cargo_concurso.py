"""Cria a tabela de cargos de concurso."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Persiste as linhas de cargos de concurso no banco de Professores."""

    dependencies = [
        ("professores", "0032_contrato_externo_descricoes"),
    ]

    operations = [
        migrations.CreateModel(
            name="CargoConcurso",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("codigo", models.IntegerField()),
                (
                    "descricao",
                    models.CharField(blank=True, max_length=40, null=True),
                ),
                ("numero_processo", models.IntegerField()),
                ("cargo", models.IntegerField()),
            ],
            options={"db_table": "cargo_concurso"},
        ),
    ]
