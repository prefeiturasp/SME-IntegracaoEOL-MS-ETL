"""Recuperação de conexões ODBC com resultados pendentes."""

from unittest.mock import patch

from django.test import SimpleTestCase

from apps.core.libs.connection_readonly import (
    ReadOnlySQLServerConnectionFactory,
)

_OCUPADA = "HY000 Connection is busy with results for another command"


class ConexaoOcupadaTest(SimpleTestCase):
    """Testa descarte e reabertura do cursor de origem."""

    def setUp(self) -> None:
        """Prepara uma conexão sem acessar a origem."""
        self.fabrica = ReadOnlySQLServerConnectionFactory("default")
        self.conexao = self.enterContext(
            patch("apps.core.libs.connection_readonly.connections")
        )["default"]
        self.cursor = self.conexao.cursor.return_value.__enter__.return_value
        self.espera = self.enterContext(
            patch("apps.core.libs.connection_readonly.time.sleep")
        )

    def test_reabre_antes_do_primeiro_lote(self) -> None:
        """Refaz a consulta uma vez após descartar a conexão ocupada."""
        self.cursor.execute.side_effect = [RuntimeError(_OCUPADA), None]
        self.cursor.fetchmany.side_effect = [[(1,)], []]
        self.assertEqual(
            list(self.fabrica.iter_consulta("SELECT 1")), [[(1,)]]
        )
        self.conexao.close.assert_called_once()
        self.assertEqual(self.cursor.execute.call_count, 2)

    def test_falha_depois_do_primeiro_lote(self) -> None:
        """Propaga falha parcial sem reenviar registros já entregues."""
        self.cursor.fetchmany.side_effect = [[(1,)], RuntimeError(_OCUPADA)]
        lotes = self.fabrica.iter_consulta("SELECT 1")
        self.assertEqual(next(lotes), [(1,)])
        with self.assertRaisesRegex(RuntimeError, "HY000"):
            next(lotes)
        self.conexao.close.assert_called_once()
        self.cursor.execute.assert_called_once()
        self.espera.assert_not_called()

    def test_consulta_direta_descarta_conexao_ocupada(self) -> None:
        """Evita que a próxima consulta reutilize uma conexão ocupada."""
        self.cursor.execute.side_effect = RuntimeError(_OCUPADA)
        with self.assertRaisesRegex(RuntimeError, "HY000"):
            self.fabrica.executar_consulta("SELECT 1")
        self.conexao.close.assert_called_once()

    def test_erro_sql_nao_transitorio(self) -> None:
        """Não trata todo HY000 como indisponibilidade da conexão."""
        self.cursor.execute.side_effect = RuntimeError("HY000 conversão")
        with self.assertRaisesRegex(RuntimeError, "conversão"):
            list(self.fabrica.iter_consulta("SELECT 1"))
        self.conexao.close.assert_not_called()
        self.espera.assert_not_called()
