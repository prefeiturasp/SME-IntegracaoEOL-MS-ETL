"""Execução e acompanhamento das cargas de professores."""

import logging
from collections.abc import Callable

from apps.core.libs.base_etl_service import PhaseConfig
from apps.core.libs.thread_processor import ThreadPoolProcessor
from apps.eol_connection.libs.servico_eol import EOLService
from apps.institucional.libs.repositorio_core_sso import RepositorioCoreSSO
from apps.professores.dtos.model_in import (
    FuncionarioSistemaPerfilIn,
    FuncionarioUnidadeEducacionalIn,
)
from apps.professores.dtos.model_out import (
    AtribuicaoAulaOut,
    AtribuicaoExternoOut,
    CargoBaseServidorOut,
    FuncionarioSistemaPerfilOut,
    FuncionarioUnidadeEducacionalOut,
)
from apps.professores.models import (
    AdministradorEscola,
    AtribuicaoAula,
    AtribuicaoExterno,
    CargoBaseServidor,
    FuncionarioSistemaPerfil,
    FuncionarioUnidadeEducacional,
    ProfessorEscolaAno,
)
from apps.professores.queries import (
    SQL_ADMINISTRADORES_SGP,
    SQL_ATRIBUICOES_AULA,
    SQL_ATRIBUICOES_EXTERNO,
    SQL_CARGOS_BASE,
    SQL_CODIGOS_ESCOLAS_PROFESSORES_ANO,
    SQL_FUNCIONARIO_SISTEMA_PERFIL,
    SQL_FUNCIONARIOS_UNIDADE_EDUCACIONAL,
    SQL_PROFESSORES_ESCOLA_ANO,
)
from apps.professores.services.conversores import (
    _atribuicao_aula_in,
    _atribuicao_externo_in,
    _cargo_base_in,
    _row_to_professor_escola_ano,
)
from apps.professores.services.execucao import ExecucaoProfessores
from apps.professores.services.fases import (
    _params_cargo,
    configurar_fases,
)
from apps.professores.services.persistencia import (
    _full_refresh,
    _full_refresh_por_lote,
    _substituir_vinculos,
    _upsert_incremental,
)

logger = logging.getLogger(__name__)


_MARCADORES_ANO_LETIVO = {
    "/*FILTRO_ANO_LETIVO_ATRIBUICAO_AULA*/": "",
    "/*FILTRO_ANO_LETIVO_ATRIBUICAO_EXTERNO*/": "",
    "/*FILTRO_ANO_LETIVO_TURMAS_ATRIBUIDAS_UE*/": "",
    "/*FILTRO_ANO_LETIVO_DISCIPLINAS_TURMAS_ATRIBUIDAS_UE*/": "",
    "/*FILTRO_ANO_LETIVO_ESCOLAS_PROFESSORES_ANO*/": "",
    "/*FILTRO_ANO_LETIVO_PROFESSORES_ESCOLA_ANO*/": "",
    "/*FILTRO_ESCOLA_PROFESSORES_ESCOLA_ANO*/": "",
}


class EtlProfessoresService:
    """Orquestra o ETL completo do dominio PROFESSORES_DB."""

    def __init__(
        self,
        eol: EOLService | None = None,
        anos_letivos: list[int] | None = None,
        core_sso: RepositorioCoreSSO | None = None,
    ) -> None:
        """Inicializa o serviço.

        Args:
            eol: Cliente usado para consultar o EOL.
            anos_letivos: Anos letivos aplicados ao filtro incremental.
            core_sso: Repositório CoreSSO.
        """
        self.eol = eol or EOLService()
        self.core_sso = core_sso or RepositorioCoreSSO()
        self._anos_letivos = (
            [int(ano) for ano in anos_letivos] if anos_letivos else None
        )
        self.ultima_fase_concluida: int = 0
        self._fases = configurar_fases()
        self._fases_por_nome = {fase.nome: fase for fase in self._fases}

    def _sql_com_filtro_ano_letivo(self, consulta: str) -> str:
        """Aplica o recorte de anos letivos quando informado.

        Args:
            consulta: Texto base usado na carga.

        Returns:
            Texto com recorte aplicado quando houver anos letivos.
        """
        filtros = _MARCADORES_ANO_LETIVO
        if self._anos_letivos is not None:
            anos = ", ".join(str(ano) for ano in self._anos_letivos)
            filtros = {
                "/*FILTRO_ANO_LETIVO_ATRIBUICAO_AULA*/": (
                    f"AND aa.an_atribuicao IN ({anos})"
                ),
                "/*FILTRO_ANO_LETIVO_ATRIBUICAO_EXTERNO*/": (
                    f"AND ae.an_atribuicao IN ({anos})"
                ),
                "/*FILTRO_ANO_LETIVO_TURMAS_ATRIBUIDAS_UE*/": (
                    f"AND AnoLetivo IN ({anos})"
                ),
                "/*FILTRO_ANO_LETIVO_DISCIPLINAS_TURMAS_ATRIBUIDAS_UE*/": (
                    f"AND tau.AnoLetivo IN ({anos})"
                ),
                "/*FILTRO_ANO_LETIVO_PROFESSORES_ESCOLA_ANO*/": (
                    f"AND turma_escola.an_letivo IN ({anos})"
                ),
                "/*FILTRO_ANO_LETIVO_ESCOLAS_PROFESSORES_ANO*/": (
                    f"AND turma_escola.an_letivo IN ({anos})"
                ),
            }
        for marcador, filtro in filtros.items():
            consulta = consulta.replace(marcador, filtro)
        return consulta

    def _sql_professores_escola_ano(
        self, codigo_escola: str | None = None
    ) -> str:
        """Monta consulta de professores por escola e ano.

        Args:
            codigo_escola: Código EOL da escola consultada.

        Returns:
            Consulta com os filtros aplicáveis.
        """
        consulta = self._sql_com_filtro_ano_letivo(SQL_PROFESSORES_ESCOLA_ANO)
        filtro = "AND turma_escola.cd_escola = %s" if codigo_escola else ""
        return consulta.replace(
            "/*FILTRO_ESCOLA_PROFESSORES_ESCOLA_ANO*/", filtro
        )

    def _codigos_escolas_professores_ano(self) -> list[str]:
        """Lista escolas para carga de professores por escola e ano.

        Returns:
            Códigos EOL das escolas encontradas.
        """
        consulta = self._sql_com_filtro_ano_letivo(
            SQL_CODIGOS_ESCOLAS_PROFESSORES_ANO
        )
        return [
            str(row[0]).strip() for row in self.eol.executar_query(consulta)
        ]

    def _parametros_fase(self, nome: str) -> list[int] | None:
        """Retorna parâmetros posicionais da fase, quando existirem.

        Args:
            nome: Nome da tabela da fase.

        Returns:
            Códigos de cargo ou None para consultas sem parâmetros.
        """
        if nome in {
            "professor",
            "cargo_base_servidor",
            "cargo_sobreposto_servidor",
            "funcao_atividade_cargo_servidor",
            "laudo_medico",
        }:
            return _params_cargo()
        return None

    def _sql_fase(self, config: PhaseConfig) -> str:
        """Retorna SQL da fase com filtros anuais aplicáveis.

        Args:
            config: Configuração da leitura e da gravação.

        Returns:
            Consulta com os filtros da fase.
        """
        if config.nome in {
            "turma_atribuida_ue",
            "disciplina_turma_atribuida_ue",
        }:
            return self._sql_com_filtro_ano_letivo(config.sql)
        return config.sql

    def _popular_config(self, nome: str) -> int:
        """Executa uma fase padronizada por PhaseConfig.

        Args:
            nome: Nome da tabela da fase.

        Returns:
            Quantidade de registros gravados.
        """
        config = self._fases_por_nome[nome]
        if config.modo_escrita == "full_refresh":
            return self._popular_config_full_refresh(config)
        return self._popular_config_upsert(config)

    def _popular_config_upsert(self, config: PhaseConfig) -> int:
        """Executa carga incremental descrita por PhaseConfig.

        Args:
            config: Configuração da leitura e da gravação.

        Returns:
            Quantidade de registros gravados.
        """
        total = 0
        parametros = self._parametros_fase(config.nome)
        with ThreadPoolProcessor(prefixo_log=f"PROF:{config.nome}") as proc:
            for chunk in self.eol.iter_query(
                self._sql_fase(config), parametros
            ):
                out_objs = proc.processar(
                    chunk,
                    lambda r: config.dto_in(*r).to_domain(),
                )
                total += _upsert_incremental(
                    config.model_class,
                    config.table_name,
                    [o.to_dict() for o in out_objs],
                    list(config.update_fields),
                    list(config.unique_fields),
                )
        return total

    def _popular_config_full_refresh(self, config: PhaseConfig) -> int:
        """Executa carga full-refresh descrita por PhaseConfig.

        Args:
            config: Configuração da leitura e da gravação.

        Returns:
            Quantidade de registros gravados.
        """
        parametros = self._parametros_fase(config.nome)
        with ThreadPoolProcessor(prefixo_log=f"PROF:{config.nome}") as proc:
            gravar = (
                _substituir_vinculos
                if config.nome == "servidor_vinculo"
                else _full_refresh_por_lote
            )
            return gravar(
                config.model_class,
                (
                    [
                        config.model_class(**o.to_dict())
                        for o in proc.processar(
                            chunk,
                            lambda r: config.dto_in(*r).to_domain(),
                        )
                    ]
                    for chunk in self.eol.iter_query(
                        self._sql_fase(config), parametros
                    )
                ),
            )

    def popular_professores(self) -> int:
        """Popula a tabela Professor.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("professor")

    def popular_cargos(self) -> int:
        """Popula a tabela Cargo por lote.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("cargo")

    def popular_cargos_concurso(self) -> int:
        """Popula a tabela de cargos de concurso.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("cargo_concurso")

    def popular_pessoas(self) -> int:
        """Popula a tabela Pessoa.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("pessoa")

    def popular_cargos_base(self) -> int:
        """Popula a tabela CargoBaseServidor.

        Returns:
            Quantidade de registros gravados.
        """
        total = 0
        with ThreadPoolProcessor(
            prefixo_log="PROF:cargo_base_servidor"
        ) as proc:
            for chunk in self.eol.iter_query(SQL_CARGOS_BASE, _params_cargo()):
                out_objs: list[CargoBaseServidorOut] = proc.processar(
                    chunk,
                    lambda r: _cargo_base_in(r).to_domain(),
                )
                total += _upsert_incremental(
                    CargoBaseServidor,
                    "cargo_base_servidor",
                    [o.to_dict() for o in out_objs],
                    [
                        "professor_id",
                        "codigo_cargo",
                        "descricao_cargo",
                        "situacao_funcional",
                        "dt_posse",
                        "dt_fim_nomeacao",
                        "dt_cancelamento",
                    ],
                )
        return total

    def popular_contratos_externos(self) -> int:
        """Popula a tabela ContratoExterno.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("contrato_externo")

    def popular_lotacoes(self) -> int:
        """Popula a tabela LotacaoServidor por lote.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("lotacao_servidor")

    def popular_cargos_sobrepostos(self) -> int:
        """Popula a tabela CargoSobrepostoServidor por lote.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("cargo_sobreposto_servidor")

    def popular_funcoes_atividade(self) -> int:
        """Popula a tabela FuncaoAtividadeCargoServidor por lote.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("funcao_atividade_cargo_servidor")

    def popular_laudos(self) -> int:
        """Popula a tabela LaudoMedico por lote.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("laudo_medico")

    def popular_atribuicoes_aula(self) -> int:
        """Popula a tabela AtribuicaoAula via hash incremental.

        Returns:
            Quantidade de registros gravados.
        """
        total = 0
        with ThreadPoolProcessor(prefixo_log="PROF:atribuicao_aula") as proc:
            for chunk in self.eol.iter_query(
                self._sql_com_filtro_ano_letivo(SQL_ATRIBUICOES_AULA),
                _params_cargo(),
            ):
                out_objs: list[AtribuicaoAulaOut] = proc.processar(
                    chunk,
                    lambda r: _atribuicao_aula_in(r).to_domain(),
                )
                total += _upsert_incremental(
                    AtribuicaoAula,
                    "atribuicao_aula",
                    [o.to_dict() for o in out_objs],
                    [
                        "cargo_base_id",
                        "codigo_unidade_educacao",
                        "codigo_turma_escola",
                        "descricao_turma_escola",
                        "codigo_turma_escola_grade_programa",
                        "codigo_grade",
                        "codigo_componente_curricular",
                        "descricao_componente_curricular",
                        "codigo_serie_grade",
                        "ano_escolar",
                        "ano_atribuicao",
                        "codigo_etapa_ensino",
                        "dt_atribuicao_aula",
                        "dt_disponibilizacao_aulas",
                        "dt_disponibilizacao_aulas_origem",
                        "dt_inicio_turma",
                        "dt_fim_turma",
                        "codigo_motivo_disponibilizacao",
                        "dt_cancelamento",
                        "codigo_dre",
                        "nome_dre",
                        "abreviacao_dre",
                        "nome_unidade_educacional",
                        "codigo_tipo_escola",
                        "codigo_tipo_turma",
                        "modalidade",
                        "codigo_modalidade",
                        "semestre",
                        "duracao_turno",
                        "tipo_turno",
                        "codigo_rf",
                        "cargo_professor",
                        "tem_etapa_atribuida",
                        "tem_turma_atribuida",
                        "tem_turma_disponibilizada",
                        "ano_serie_disponibilizada",
                        "codigo_etapa_ensino_grade",
                        "tipo_escola_atribuicao",
                        "tipo_unidade_atribuicao",
                        "unidade_atribuicao_valida",
                        "componente_ativo",
                        "data_atribuicao_origem",
                        "data_inicio_atribuicao",
                        "data_fim_turma",
                    ],
                )
        return total

    def popular_atribuicoes_externo(self) -> int:
        """Popula a tabela AtribuicaoExterno via hash incremental.

        Returns:
            Quantidade de registros gravados.
        """
        total = 0
        with ThreadPoolProcessor(
            prefixo_log="PROF:atribuicao_externo"
        ) as proc:
            for chunk in self.eol.iter_query(
                self._sql_com_filtro_ano_letivo(SQL_ATRIBUICOES_EXTERNO)
            ):
                out_objs: list[AtribuicaoExternoOut] = proc.processar(
                    chunk,
                    lambda r: _atribuicao_externo_in(r).to_domain(),
                )
                total += _upsert_incremental(
                    AtribuicaoExterno,
                    "atribuicao_externo",
                    [o.to_dict() for o in out_objs],
                    [
                        "contrato_externo_id",
                        "codigo_unidade_educacao",
                        "codigo_turma_escola",
                        "descricao_turma_escola",
                        "codigo_grade",
                        "codigo_componente_curricular",
                        "descricao_componente_curricular",
                        "codigo_serie_grade",
                        "codigo_turma_escola_grade_programa",
                        "ano_escolar",
                        "ano_atribuicao",
                        "codigo_etapa_ensino",
                        "dt_atribuicao",
                        "dt_disponibilizacao",
                        "dt_inicio_turma",
                        "dt_fim_turma",
                        "codigo_motivo_disponibilizacao_externo",
                        "dt_cancelamento",
                    ],
                )
        return total

    def popular_funcionarios(self) -> int:
        """Popula funcionario por UE.

        Returns:
            Quantidade de linhas inseridas.
        """
        total = 0
        FuncionarioUnidadeEducacional.objects.using(
            "professores_db"
        ).all().delete()
        with ThreadPoolProcessor(
            prefixo_log="PROF:funcionario_unidade_educacional"
        ) as proc:
            for chunk in self.eol.iter_query(
                SQL_FUNCIONARIOS_UNIDADE_EDUCACIONAL, _params_cargo()
            ):
                out_objs: list[FuncionarioUnidadeEducacionalOut] = (
                    proc.processar(
                        chunk,
                        lambda r: FuncionarioUnidadeEducacionalIn(
                            *r
                        ).to_domain(),
                    )
                )
                total += _upsert_incremental(
                    FuncionarioUnidadeEducacional,
                    "funcionario_unidade_educacional",
                    [o.to_dict() for o in out_objs],
                    [
                        "nome",
                        "nome_social",
                        "cpf",
                        "codigo_ue",
                        "codigo_dre",
                        "data_inicio",
                        "data_fim",
                        "dt_fim_nomeacao",
                        "dt_fim_funcao_atividade",
                        "origem_vinculo",
                        "codigo_cargo",
                        "cargo",
                        "codigo_tipo_funcao_atividade",
                        "pessoa_id",
                        "nome_ue",
                        "tipo_funcionario_externo",
                        "dc_funcao_externo",
                        "supervisor_dre",
                        "eh_professor",
                        "esta_afastado",
                        "funcao_externo",
                        "tipo_funcao_externo",
                    ],
                    [
                        "codigo_rf",
                        "codigo_ue",
                        "codigo_cargo",
                        "codigo_tipo_funcao_atividade",
                        "data_inicio",
                        "data_fim",
                        "funcao_externo",
                        "tipo_funcao_externo",
                    ],
                )
        return total

    def popular_funcionarios_cargos(self) -> int:
        """Popula funcionários por cargo.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("funcionario_cargo")

    def popular_professores_escola_ano(self) -> int:
        """Popula professores por escola e ano.

        Returns:
            Quantidade de registros gravados.
        """
        destino = ProfessorEscolaAno.objects.using("professores_db")
        consultas: list[tuple[str, list[str] | None]]
        if self._anos_letivos is None:
            destino.all().delete()
            consultas = [(self._sql_professores_escola_ano(), None)]
        else:
            destino.filter(ano_letivo__in=self._anos_letivos).delete()
            consultas = [
                (
                    self._sql_professores_escola_ano(codigo_escola),
                    [codigo_escola, codigo_escola],
                )
                for codigo_escola in self._codigos_escolas_professores_ano()
            ]

        total = 0
        for consulta, parametros in consultas:
            for chunk in self.eol.iter_query(consulta, parametros):
                objs = [
                    ProfessorEscolaAno(**_row_to_professor_escola_ano(row))
                    for row in chunk
                ]
                if objs:
                    criados = destino.bulk_create(
                        objs,
                        batch_size=500,
                        ignore_conflicts=True,
                    )
                    total += len(criados)
        return total

    def popular_funcionarios_vinculos_funcionais(self) -> int:
        """Popula vínculos funcionais consolidados por funcionário.

        Returns:
            Quantidade de vínculos funcionais gravados.
        """
        return self._popular_config("funcionario_vinculo_funcional")

    def popular_funcionarios_conecta_modalidade_escola(self) -> int:
        """Popula modalidades por unidade para o Conecta Formação.

        Returns:
            Quantidade de modalidades por unidade gravadas.
        """
        return self._popular_config("funcionario_conecta_modalidade_escola")

    def popular_funcionarios_conecta_formacao(self) -> int:
        """Popula funcionários elegíveis para o Conecta Formação.

        Returns:
            Quantidade de funcionários gravados.
        """
        return self._popular_config("funcionario_conecta_formacao")

    def popular_funcionarios_sistema_perfil(self) -> int:
        """Carrega os perfis dos funcionários por sistema.

        Returns:
            Quantidade de registros gravados.
        """
        rows = self.core_sso.factory.executar_consulta(
            SQL_FUNCIONARIO_SISTEMA_PERFIL
        )
        with ThreadPoolProcessor(
            prefixo_log="PROF:funcionario_sistema_perfil"
        ) as proc:
            out_objs: list[FuncionarioSistemaPerfilOut] = proc.processar(
                rows,
                lambda r: FuncionarioSistemaPerfilIn(*r).to_domain(),
            )
        return _upsert_incremental(
            FuncionarioSistemaPerfil,
            "funcionario_sistema_perfil",
            [o.to_dict() for o in out_objs],
            ["nome_servidor", "cpf", "email", "uad_codigo"],
            ["login", "perfil", "sis_id"],
        )

    def popular_turmas_atribuidas_ue(self) -> int:
        """Popula turmas atribuídas por vínculo do funcionário com UE.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("turma_atribuida_ue")

    def popular_disciplinas_turmas_atribuidas_ue(self) -> int:
        """Popula disciplinas atribuídas por vínculo do funcionário com UE.

        Returns:
            Quantidade de registros gravados.
        """
        return self._popular_config("disciplina_turma_atribuida_ue")

    def popular_administradores_sgp(self) -> int:
        """Popula administradores SGP do CoreSSO.

        Returns:
            Quantidade de registros inseridos.
        """
        try:
            logger.info(
                "Iniciando sincronização de administradores SGP do CoreSSO"
            )

            rows = self.core_sso.factory.executar_consulta(
                SQL_ADMINISTRADORES_SGP
            )

            dados = [
                AdministradorEscola(codigo_ue=str(row[0]), rf_login=row[1])
                for row in rows
            ]

            total = _full_refresh(AdministradorEscola, dados)
            total_escolas = len({d.codigo_ue for d in dados})

            logger.info(
                f"Sincronizados {total} administradores "
                f"em {total_escolas} escolas"
            )

            return total

        except Exception:
            logger.exception("Erro ao sincronizar administradores SGP")
            return 0

    def popular_servidores_vinculos(self) -> int:
        """Substitui os vínculos em uma transação independente das aulas.

        Returns:
            Quantidade de linhas gravadas no banco de professores.
        """
        return self._popular_config("servidor_vinculo")

    def _fase_1(
        self,
        executar_tabela: Callable[[str, Callable[[], int]], None],
    ) -> None:
        """Fase 1 — tabelas sem dependências internas.

        Args:
            executar_tabela: Função que executa e acompanha cada carga.
        """
        logger.info("[ETL PROF] === Fase 1: Professores, Cargos e Pessoas ===")
        executar_tabela("professor", self.popular_professores)
        executar_tabela("cargo", self.popular_cargos)
        executar_tabela("cargo_concurso", self.popular_cargos_concurso)
        executar_tabela("pessoa", self.popular_pessoas)
        executar_tabela(
            "administrador_escola", self.popular_administradores_sgp
        )
        self.ultima_fase_concluida = 1
        logger.info("[ETL PROF] Fase 1 concluída.")

    def _fase_2(
        self,
        executar_tabela: Callable[[str, Callable[[], int]], None],
    ) -> None:
        """Fase 2 — vínculos cargo/contrato (dependem da fase 1).

        Args:
            executar_tabela: Função que executa e acompanha cada carga.
        """
        logger.info("[ETL PROF] === Fase 2: Vínculos ===")
        executar_tabela("cargo_base_servidor", self.popular_cargos_base)
        executar_tabela("contrato_externo", self.popular_contratos_externos)
        self.ultima_fase_concluida = 2
        logger.info("[ETL PROF] Fase 2 concluída.")

    def _fase_3(
        self,
        executar_tabela: Callable[[str, Callable[[], int]], None],
    ) -> None:
        """Fase 3 — atribuições e bloqueios (dependem da fase 2).

        Args:
            executar_tabela: Função que executa e acompanha cada carga.
        """
        logger.info("[ETL PROF] === Fase 3: Atribuições e Bloqueios ===")
        executar_tabela("lotacao_servidor", self.popular_lotacoes)
        executar_tabela(
            "cargo_sobreposto_servidor", self.popular_cargos_sobrepostos
        )
        executar_tabela(
            "funcao_atividade_cargo_servidor",
            self.popular_funcoes_atividade,
        )
        executar_tabela("laudo_medico", self.popular_laudos)
        executar_tabela("atribuicao_aula", self.popular_atribuicoes_aula)
        executar_tabela("atribuicao_externo", self.popular_atribuicoes_externo)
        self.ultima_fase_concluida = 3
        logger.info("[ETL PROF] Fase 3 concluída.")

    def _fase_4(
        self,
        executar_tabela: Callable[[str, Callable[[], int]], None],
    ) -> None:
        """Executa fase final de funcionarios.

        Args:
            executar_tabela: Callback de execucao com auditoria/checkpoint.
        """
        logger.info("[ETL PROF] === Fase 4: Funcionarios ===")
        executar_tabela(
            "funcionario_unidade_educacional", self.popular_funcionarios
        )
        executar_tabela("funcionario_cargo", self.popular_funcionarios_cargos)
        executar_tabela(
            "funcionario_vinculo_funcional",
            self.popular_funcionarios_vinculos_funcionais,
        )
        executar_tabela(
            "funcionario_conecta_modalidade_escola",
            self.popular_funcionarios_conecta_modalidade_escola,
        )
        executar_tabela(
            "funcionario_conecta_formacao",
            self.popular_funcionarios_conecta_formacao,
        )
        executar_tabela(
            "funcionario_sistema_perfil",
            self.popular_funcionarios_sistema_perfil,
        )
        executar_tabela(
            "turma_atribuida_ue", self.popular_turmas_atribuidas_ue
        )
        executar_tabela(
            "disciplina_turma_atribuida_ue",
            self.popular_disciplinas_turmas_atribuidas_ue,
        )
        executar_tabela(
            "professor_escola_ano", self.popular_professores_escola_ano
        )
        executar_tabela("servidor_vinculo", self.popular_servidores_vinculos)
        self.ultima_fase_concluida = 4
        logger.info("[ETL PROF] Fase 4 concluida.")

    def executar(
        self,
        fase_inicial: int = 1,
        pular_ate: str | None = None,
        lote_inicial: int = 0,
        on_lote: Callable[..., None] | None = None,
        on_tabela_iniciada: Callable[[str], None] | None = None,
        on_tabela_concluida: Callable[[str, int], None] | None = None,
    ) -> dict[str, int]:
        """Executa as fases de carga do domínio de professores.

        Args:
            fase_inicial: Número da primeira fase a executar.
            pular_ate: Última tabela já concluída.
            lote_inicial: Quantidade de lotes já concluídos na tabela pendente.
            on_lote: Função chamada a cada lote lido.
            on_tabela_iniciada: Função chamada antes da carga de uma tabela.
            on_tabela_concluida: Função chamada após a carga de uma tabela.

        Returns:
            Quantidade de registros gravados por tabela.
        """
        execucao = ExecucaoProfessores(
            self.eol,
            pular_ate,
            lote_inicial,
            on_lote,
            on_tabela_iniciada,
            on_tabela_concluida,
        )
        logger.info(
            "[ETL PROF] Iniciando carga a partir da fase %d...", fase_inicial
        )
        if fase_inicial <= 1:
            self._fase_1(execucao.executar_tabela)
            execucao.pular_ate = None  # fases seguintes rodam completas

        if fase_inicial <= 2:
            self._fase_2(execucao.executar_tabela)
            execucao.pular_ate = None

        if fase_inicial <= 3:
            self._fase_3(execucao.executar_tabela)

        if fase_inicial <= 4:
            self._fase_4(execucao.executar_tabela)

        total = sum(execucao.resultados.values())
        logger.info(
            "[ETL PROF] Concluído. Linhas alteradas: %d (fases %d-4).",
            total,
            fase_inicial,
        )
        return execucao.resultados
