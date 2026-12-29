"""Retira a projeção antiga do estado do Django sem apagar os dados."""

from django.db import migrations


class Migration(migrations.Migration):
    """Preserva a tabela para versões anteriores durante a transição."""

    dependencies = [("professores", "0037_servidor_vinculo")]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.DeleteModel(name="UsuarioEolServidor"),
            ],
        ),
    ]
