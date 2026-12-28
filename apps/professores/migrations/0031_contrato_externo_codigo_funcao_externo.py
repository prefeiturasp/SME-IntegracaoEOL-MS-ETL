"""Persiste a função externa obtida do cadastro de funções do EOL."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Acrescenta função externa sem inferir valores para contratos existentes."""

    dependencies = [
        ("professores", "0030_reaplica_indices_atribuicao_aula"),
    ]

    operations = [
        migrations.AddField(
            model_name="contratoexterno",
            name="codigo_funcao_externo",
            field=models.IntegerField(blank=True, null=True),
        ),
    ]
