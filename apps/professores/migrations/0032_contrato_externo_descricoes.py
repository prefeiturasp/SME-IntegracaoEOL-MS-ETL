"""Acrescenta descrições da função e do tipo de funcionário externo."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Armazena as descrições opcionais dos catálogos de contratos."""

    dependencies = [
        ("professores", "0031_contrato_externo_codigo_funcao_externo"),
    ]

    operations = [
        migrations.AddField(
            model_name="contratoexterno",
            name="dc_funcao_externo",
            field=models.CharField(blank=True, max_length=100, null=True),
        ),
        migrations.AddField(
            model_name="contratoexterno",
            name="dc_tipo_funcionario_externo",
            field=models.CharField(blank=True, max_length=100, null=True),
        ),
    ]
