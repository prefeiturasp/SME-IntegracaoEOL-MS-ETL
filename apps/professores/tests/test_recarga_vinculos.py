"""Limites da transação de substituição dos vínculos de servidor."""

from collections.abc import Iterator

from django.db import IntegrityError, connections
from django.test import TransactionTestCase
from django.utils import timezone

from apps.professores.models import ServidorVinculo
from apps.professores.services.persistencia import _substituir_vinculos


class RecargaVinculosTest(TransactionTestCase):
    """Verifica a preservação da carga anterior durante a leitura."""

    databases = {"default", "professores_db"}

    def setUp(self) -> None:
        """Grava a versão anterior dos vínculos."""
        self.anterior = ServidorVinculo.objects.create(
            codigo_servidor=1,
            nome="Ana",
            cargo_base_id=1,
            origem="cargo_base",
            cargo_valido=True,
            unidade_valida=True,
        )

    def test_le_origem_fora_da_transacao(self) -> None:
        """Mantém dados visíveis até o fim da extração."""
        inicio = timezone.now()

        def lotes() -> Iterator[list[ServidorVinculo]]:
            """Produz vínculos antes da troca.

            Yields:
                Lotes com datas de início e RF.
            """
            for codigo in (2, 3):
                self.assertFalse(connections["professores_db"].in_atomic_block)
                self.assertEqual(ServidorVinculo.objects.get(), self.anterior)
                yield [
                    ServidorVinculo(
                        codigo_servidor=codigo,
                        nome="João",
                        codigo_rf="0000012",
                        inicio=inicio,
                        cargo_base_id=1,
                        origem="lotacao",
                        cargo_valido=True,
                        unidade_valida=True,
                    )
                ]

        self.assertEqual(_substituir_vinculos(ServidorVinculo, lotes()), 2)
        self.assertEqual(
            ServidorVinculo.objects.filter(
                inicio=inicio, codigo_rf="0000012", nome="João"
            ).count(),
            2,
        )

    def test_falha_ao_gravar_segundo_lote(self) -> None:
        """Reverte a exclusão e as inserções se um lote falhar."""
        with self.assertRaises(IntegrityError):
            _substituir_vinculos(
                ServidorVinculo, iter([[self.anterior], [ServidorVinculo()]])
            )
        self.assertEqual(ServidorVinculo.objects.get(), self.anterior)

    def test_falha_durante_leitura(self) -> None:
        """Mantém os dados originais se a extração parar entre lotes."""

        def lotes() -> Iterator[list[ServidorVinculo]]:
            """Simula perda de conexão.

            Yields:
                Primeiro lote válido.

            Raises:
                ConnectionError: Ao ler o segundo lote.
            """
            yield [self.anterior]
            raise ConnectionError

        with self.assertRaises(ConnectionError):
            _substituir_vinculos(ServidorVinculo, lotes())
        self.assertEqual(ServidorVinculo.objects.get(), self.anterior)
