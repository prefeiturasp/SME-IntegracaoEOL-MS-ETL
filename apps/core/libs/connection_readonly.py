"""Base para conexões somente-leitura com bancos SQL Server legados."""

import logging
import os
import time
from collections.abc import Iterator
from typing import Any

from django.conf import settings
from django.db import connections

logger = logging.getLogger(__name__)

# Valores padrão das variáveis de ambiente.
_DEFAULT_CHUNK_SIZE = int(os.getenv("EOL_CHUNK_SIZE", "10000"))
_DEFAULT_LOTE_MAXIMO = int(os.getenv("EOL_LOTE_MAXIMO", "0"))
_MAX_RETRY_CONEXAO = int(os.getenv("EOL_MAX_RETRY_CONEXAO", "3"))
_BACKOFF_MAX_SEGUNDOS = int(os.getenv("EOL_BACKOFF_MAX_SEGUNDOS", "30"))

# Erros que exigem o descarte da conexão.
_MARCAS_ERRO_CONEXAO = (
    "08s01",
    "10054",
    "communication link",
    "connection reset",
    "tcp provider",
    "server closed the connection",
    "connection is busy with results for another command",
)

WRITE_COMMANDS = {"insert", "update", "delete", "merge", "create", "drop"}


def _eh_erro_conexao(exc: Exception) -> bool:
    """Indica se a exceção representa queda de conexão recuperável."""
    mensagem = str(exc).lower()
    return any(marca in mensagem for marca in _MARCAS_ERRO_CONEXAO)


def _eh_tabela_inexistente(exc: Exception) -> bool:
    """Indica se a exceção é de tabela/objeto inexistente na origem."""
    mensagem = str(exc).lower()
    return "no such table" in mensagem or "invalid object name" in mensagem


class ConexaoSomenteLeituraError(Exception):
    """Indica tentativa de escrita no banco legado."""

    pass


class ReadOnlySQLServerConnectionFactory:
    """Base para criar conexões READ ONLY com bancos legados SQL Server."""

    def __init__(
        self,
        db_alias: str,
        chunk_size: int | None = None,
        lote_maximo: int | None = None,
    ) -> None:
        """Inicializa validando se o banco existe no settings.DATABASES."""
        if (
            db_alias not in settings.DATABASES
            or not settings.DATABASES[db_alias]
        ):
            raise ValueError(
                f"Banco '{db_alias}' nao configurado em settings.DATABASES"
            )
        self.db_alias = db_alias
        self.chunk_size = chunk_size or _DEFAULT_CHUNK_SIZE
        self.lote_maximo = lote_maximo or _DEFAULT_LOTE_MAXIMO

    def obter_conexao(self) -> Any:
        """Retorna uma conexao utilizando o alias configurado."""
        return connections[self.db_alias]

    def _descartar_conexao_invalida(self, exc: Exception) -> bool:
        """Fecha a conexão quando o erro exige reconexão.

        Args:
            exc: Erro recebido durante a leitura.

        Returns:
            True se a conexão foi descartada.
        """
        if not _eh_erro_conexao(exc):
            return False
        connections[self.db_alias].close()
        return True

    def executar_consulta(
        self,
        sql: str,
        parametros: list | dict | None = None,
        chunk_size: int | None = None,
    ) -> list[tuple[Any, ...]]:
        """Lê o resultado completo da consulta em lotes.

        Args:
            sql: Consulta de leitura.
            parametros: Valores dos parâmetros da consulta.
            chunk_size: Quantidade de registros por lote.

        Returns:
            Registros na ordem da consulta.

        Raises:
            Exception: Se a execução ou a leitura da consulta falhar.
        """
        chunk_size = chunk_size or self.chunk_size

        try:
            with self.obter_conexao().cursor() as cursor:
                if parametros:
                    valores = (
                        tuple(parametros)
                        if isinstance(parametros, list)
                        else parametros
                    )
                    cursor.execute(sql, valores)
                else:
                    cursor.execute(sql)

                rows: list[tuple[Any, ...]] = []
                while lote := cursor.fetchmany(chunk_size):
                    rows.extend(lote)
                    logger.info(
                        "[%s] fetch: %d registros carregados",
                        self.db_alias,
                        len(rows),
                    )
                return rows

        except Exception as exc:
            self._descartar_conexao_invalida(exc)
            if _eh_tabela_inexistente(exc):
                logger.warning(
                    "[%s] Tabela não encontrada na origem: %s",
                    self.db_alias,
                    exc,
                )
            else:
                logger.exception(
                    "[%s] Erro ao executar consulta", self.db_alias
                )
            raise

    def iter_consulta(
        self,
        sql: str,
        parametros: list | dict | None = None,
        chunk_size: int | None = None,
    ) -> Iterator[list[tuple[Any, ...]]]:
        """Executa consulta e faz yield de um chunk por vez.

        Permite que o chamador processe cada lote imediatamente, sem
        acumular todos os resultados em memória antes de começar o ETL.

        Args:
            sql: Consulta de leitura.
            parametros: Valores dos parâmetros da consulta.
            chunk_size: Quantidade de registros por lote.

        Yields:
            Lotes de registros na ordem da consulta.

        Raises:
            Exception: Se a leitura falhar após entregar dados, se a falha
                não for transitória ou se as tentativas se esgotarem.
        """
        parametros = parametros or {}
        chunk_size = chunk_size or self.chunk_size

        tentativa = 0
        entregou_lote = False
        while True:
            try:
                for lote in self._gerar_lotes(sql, parametros, chunk_size):
                    entregou_lote = True
                    yield lote
                return
            except Exception as exc:
                if _eh_tabela_inexistente(exc):
                    logger.warning(
                        "[%s] Tabela não encontrada na consulta iterativa:"
                        " %s",
                        self.db_alias,
                        exc,
                    )
                    raise
                if (
                    not self._descartar_conexao_invalida(exc)
                    or entregou_lote
                    or tentativa >= _MAX_RETRY_CONEXAO
                ):
                    logger.exception(
                        "[%s] Erro ao executar consulta iterativa",
                        self.db_alias,
                    )
                    raise
                tentativa += 1
                espera = min(2**tentativa, _BACKOFF_MAX_SEGUNDOS)
                logger.warning(
                    "[%s] Conexão EOL perdida (%s). Tentativa %d/%d —"
                    " reconectando em %ds e refazendo a consulta.",
                    self.db_alias,
                    exc,
                    tentativa,
                    _MAX_RETRY_CONEXAO,
                    espera,
                )
                time.sleep(espera)

    def _gerar_lotes(
        self,
        sql: str,
        parametros: list | dict,
        chunk_size: int,
    ) -> Iterator[list[tuple[Any, ...]]]:
        """Executa a consulta e faz yield dos lotes via fetchmany."""
        with self.obter_conexao().cursor() as cursor:
            if parametros:
                cursor.execute(sql, parametros)
            else:
                cursor.execute(sql)

            iteracao = 0
            total = 0
            while True:
                lote = cursor.fetchmany(chunk_size)
                if not lote:
                    break
                iteracao += 1
                total += len(lote)
                logger.info(
                    "[%s] fetch: lote %d — %d registros acumulados",
                    self.db_alias,
                    iteracao,
                    total,
                )
                yield lote
                if self.lote_maximo and iteracao >= self.lote_maximo:
                    logger.info(
                        "[%s] iter: limite de %d lote(s) atingido"
                        " — interrompendo query",
                        self.db_alias,
                        self.lote_maximo,
                    )
                    break

    def executar_comando(self, sql: str) -> list[tuple[Any, ...]]:
        """Executa comando SQL de leitura (bloqueia escrita)."""
        comando = sql.lower()

        if any(c in comando for c in WRITE_COMMANDS):
            logger.error("[%s] Tentativa de escrita bloqueada", self.db_alias)
            raise ConexaoSomenteLeituraError(
                f"Operacao de escrita nao permitida no banco {self.db_alias}"
            )

        return self.executar_consulta(sql)
