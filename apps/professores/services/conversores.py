"""Conversão das linhas de origem em registros do domínio."""

from typing import cast

from apps.professores.dtos.model_in import (
    AtribuicaoAulaIn,
    AtribuicaoExternoIn,
    CargoBaseServidorIn,
    CargoSobrepostoServidorIn,
    ContratoExternoIn,
    DisciplinaTurmaAtribuidaUeIn,
    FuncaoAtividadeCargoServidorIn,
    FuncionarioCargoIn,
    FuncionarioConectaFormacaoIn,
    FuncionarioConectaModalidadeEscolaIn,
    FuncionarioSistemaPerfilIn,
    FuncionarioUnidadeEducacionalIn,
    FuncionarioVinculoFuncionalIn,
    LaudoMedicoIn,
    LotacaoServidorIn,
    PessoaIn,
    ProfessorEscolaAnoIn,
    ProfessorIn,
    TurmaAtribuidaUeIn,
)

_QTD_CAMPOS_ATRIBUICAO_AULA_LEGADO = 18


_QTD_CAMPOS_ATRIBUICAO_AULA = 31


_QTD_CAMPOS_ATRIBUICAO_EXTERNO_LEGADO = 18


_QTD_CAMPOS_ATRIBUICAO_EXTERNO_ATUAL = 19


_QTD_CAMPOS_CARGO_BASE = 8


def _row_to_professor(row: tuple) -> dict:
    """Converta uma linha de professor.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return ProfessorIn(*row).to_domain().to_dict()


def _row_to_cargo_base(row: tuple) -> dict:
    """Converta uma linha de cargo base.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return _cargo_base_in(row).to_domain().to_dict()


def _cargo_base_in(row: tuple) -> CargoBaseServidorIn:
    """Monta os dados de entrada do cargo base.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Objeto de entrada com os campos da consulta.
    """
    return CargoBaseServidorIn(*row[:_QTD_CAMPOS_CARGO_BASE])


def _row_to_lotacao(row: tuple) -> dict:
    """Converta uma linha de lotação.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return LotacaoServidorIn(*row).to_domain().to_dict()


def _row_to_cargo_sobreposto(row: tuple) -> dict:
    """Converta uma linha de cargo sobreposto.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return CargoSobrepostoServidorIn(*row).to_domain().to_dict()


def _row_to_funcao_atividade(row: tuple) -> dict:
    """Converta uma linha de função atividade.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return FuncaoAtividadeCargoServidorIn(*row).to_domain().to_dict()


def _row_to_laudo(row: tuple) -> dict:
    """Converta uma linha de laudo médico.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return LaudoMedicoIn(*row).to_domain().to_dict()


def _row_to_pessoa(row: tuple) -> dict:
    """Converta uma linha de pessoa.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return PessoaIn(*row).to_domain().to_dict()


def _row_to_contrato_externo(row: tuple) -> dict:
    """Converta uma linha de contrato externo.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return ContratoExternoIn(*row).to_domain().to_dict()


def _row_to_atribuicao_aula(row: tuple) -> dict:
    """Normalize uma linha da extração sobre atribuições de aula.

    Args:
        row: Valores da atribuição na ordem da projeção do SQL.

    Returns:
        Dicionário com os campos da atribuição no destino.

    Raises:
        TypeError: Se a quantidade de valores for incompatível com o DTO.
        ValueError: Se uma data textual da turma atribuída for inválida.
    """
    return _atribuicao_aula_in(row).to_domain().to_dict()


def _atribuicao_aula_in(row: tuple) -> AtribuicaoAulaIn:
    """Monte o DTO de entrada a partir da linha retornada pelo EOL.

    Args:
        row: Valores posicionais da atribuição.

    Returns:
        DTO de entrada preenchido na ordem da projeção.

    Raises:
        TypeError: Se a quantidade de valores for incompatível com o DTO.
    """
    if len(row) == _QTD_CAMPOS_ATRIBUICAO_AULA_LEGADO:
        faltantes = _QTD_CAMPOS_ATRIBUICAO_AULA - len(row)
        row = row + (None,) * faltantes
    return AtribuicaoAulaIn(*row)


def _row_to_atribuicao_externo(row: tuple) -> dict:
    """Converta uma linha de atribuição externa.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return _atribuicao_externo_in(row).to_domain().to_dict()


def _atribuicao_externo_in(row: tuple) -> AtribuicaoExternoIn:
    """Monta os dados de entrada da atribuição externa.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Objeto de entrada com os campos da consulta.
    """
    if len(row) == _QTD_CAMPOS_ATRIBUICAO_EXTERNO_LEGADO:
        row = row + (None,) * (_QTD_CAMPOS_ATRIBUICAO_EXTERNO_ATUAL - len(row))
    return AtribuicaoExternoIn(*row)


def _row_to_funcionario(row: tuple) -> dict:
    """Converta linha de funcionario para dicionario de destino.

    Args:
        row: Linha retornada pela query consolidada.

    Returns:
        Dados prontos para persistencia no destino.
    """
    return FuncionarioUnidadeEducacionalIn(*row).to_domain().to_dict()


def _row_to_funcionario_cargo(row: tuple) -> dict:
    """Converta uma linha de cargo de funcionário.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return cast(dict, FuncionarioCargoIn(*row).to_domain().to_dict())


def _row_to_professor_escola_ano(row: tuple) -> dict:
    """Converta uma linha de professor por escola e ano.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return cast(dict, ProfessorEscolaAnoIn(*row).to_domain().to_dict())


def _row_to_funcionario_vinculo_funcional(row: tuple) -> dict:
    """Converta uma linha de vínculo funcional.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return cast(
        dict,
        FuncionarioVinculoFuncionalIn(*row).to_domain().to_dict(),
    )


def _row_to_funcionario_conecta_formacao(row: tuple) -> dict:
    """Converta uma linha de formação do funcionário.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return cast(
        dict,
        FuncionarioConectaFormacaoIn(*row).to_domain().to_dict(),
    )


def _row_to_funcionario_conecta_modalidade_escola(row: tuple) -> dict:
    """Converta uma linha de modalidade de escola.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return cast(
        dict,
        FuncionarioConectaModalidadeEscolaIn(*row).to_domain().to_dict(),
    )


def _row_to_funcionario_sistema_perfil(row: tuple) -> dict:
    """Converta uma linha de perfil de sistema.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return cast(dict, FuncionarioSistemaPerfilIn(*row).to_domain().to_dict())


def _row_to_turma_atribuida_ue(row: tuple) -> dict:
    """Converta uma linha de turma atribuída por unidade.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return cast(dict, TurmaAtribuidaUeIn(*row).to_domain().to_dict())


def _row_to_disciplina_turma_atribuida_ue(row: tuple) -> dict:
    """Converta uma linha de disciplina atribuída por unidade.

    Args:
        row: Colunas retornadas pela consulta de origem.

    Returns:
        Campos normalizados para gravação.
    """
    return cast(dict, DisciplinaTurmaAtribuidaUeIn(*row).to_domain().to_dict())
