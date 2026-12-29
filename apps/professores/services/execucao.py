"""Acompanhamento da execução e retomada por lote."""

import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from inspect import Parameter, signature
from typing import Any

from apps.eol_connection.libs.servico_eol import EOLService
from apps.professores.services.fases import _TABELAS_FULL_REFRESH

logger = logging.getLogger(__name__)


def _callback_aceita_linhas_lidas(callback: Callable[..., None]) -> bool:
    """Indica se callback de lote aceita o tamanho do chunk.

    Args:
        callback: Função chamada ao concluir um lote.

    Returns:
        Se a função aceita a contagem de linhas lidas.
    """
    try:
        parametros = signature(callback).parameters.values()
    except (TypeError, ValueError):
        return True

    posicionais = {
        Parameter.POSITIONAL_ONLY,
        Parameter.POSITIONAL_OR_KEYWORD,
    }
    total = 0
    for parametro in parametros:
        if parametro.kind == Parameter.VAR_POSITIONAL:
            return True
        if parametro.kind in posicionais:
            total += 1
    return total >= 3


def iterar_lotes(
    sql: str,
    parametros: list | dict | None,
    original: Callable,
    lotes_ignorados: int,
    nome: str,
    lote_counter: list[int],
    on_lote: Callable[..., None] | None,
) -> Iterator[list[tuple[Any, ...]]]:
    """Itera os lotes pendentes a partir do ponto de retomada.

    Args:
        sql: Consulta executada na origem.
        parametros: Valores dos parâmetros da consulta.
        original: Função de leitura dos lotes.
        lotes_ignorados: Quantidade de lotes já processados.
        nome: Nome da tabela da fase.
        lote_counter: Contador compartilhado de lotes processados.
        on_lote: Função chamada a cada lote lido.

    Yields:
        Lotes pendentes na ordem de leitura.
    """
    for i, chunk in enumerate(original(sql, parametros)):
        if i < lotes_ignorados:
            continue
        lote_counter[0] += 1
        yield chunk
        if on_lote is not None:
            if _callback_aceita_linhas_lidas(on_lote):
                on_lote(nome, lote_counter[0], len(chunk))
            else:
                on_lote(nome, lote_counter[0])


@dataclass
class ExecucaoProfessores:
    """Acompanha o progresso das tabelas de uma execução do ETL."""

    eol: EOLService
    pular_ate: str | None
    lote_inicial: int
    on_lote: Callable[..., None] | None
    on_tabela_iniciada: Callable[[str], None] | None
    on_tabela_concluida: Callable[[str, int], None] | None
    resultados: dict[str, int] = field(default_factory=dict, init=False)

    def executar_tabela(self, nome: str, metodo: Callable[[], int]) -> None:
        """Executa a carga de uma tabela e registra o total gravado.

        Args:
            nome: Nome da tabela de destino.
            metodo: Função de carga da tabela.
        """
        if self.pular_ate is not None:
            if self.pular_ate == nome:
                self.pular_ate = None
                self.lote_inicial = 0
            logger.info("[ETL PROF] Pulando %s (já concluída).", nome)
            return

        lote_inicial = (
            0 if nome in _TABELAS_FULL_REFRESH else self.lote_inicial
        )
        self.lote_inicial = 0

        if lote_inicial:
            logger.info(
                "[ETL PROF] %s: retomando do lote %d.",
                nome,
                lote_inicial + 1,
            )

        original_iter_query = self.eol.iter_query
        lote_counter = [lote_inicial]
        if self.on_tabela_iniciada is not None:
            self.on_tabela_iniciada(nome)

        def _iter_rastreavel(
            sql: str,
            parametros: list | dict | None = None,
        ) -> Iterator[list[tuple[Any, ...]]]:
            """Lê lotes com acompanhamento de progresso.

            Args:
                sql: Consulta executada na origem.
                parametros: Valores dos parâmetros da consulta.

            Returns:
                Iterador dos lotes pendentes.
            """
            return iterar_lotes(
                sql,
                parametros,
                original_iter_query,
                lote_inicial,
                nome,
                lote_counter,
                self.on_lote,
            )

        self.eol.iter_query = _iter_rastreavel  # type: ignore[method-assign]
        try:
            self.resultados[nome] = metodo()
        finally:
            self.eol.iter_query = original_iter_query  # type: ignore[method-assign]

        logger.info("[ETL PROF] %s: %d", nome, self.resultados[nome])
        if self.on_tabela_concluida is not None:
            self.on_tabela_concluida(nome, self.resultados[nome])
