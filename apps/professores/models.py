"""Modelos do app professores - banco destino PROFESSORES_DB."""

import datetime

from django.db import models
from django.db.models import Q

_HELP_UE = "ID da unidade educacional — ref. domínio institucional."
_HELP_GRADE = "ID da escola_grade — ref. domínio pedagógico."
_HELP_COMP = "ID do componente curricular — ref. domínio curricular."
_HELP_TURMA = "ID da turma escolar — ref. domínio pedagógico."


def _data_chave_padrao() -> datetime.datetime:
    """Retorna data sentinela para chaves sem data informada."""
    return datetime.datetime(1900, 1, 1, tzinfo=datetime.UTC)


class Professor(models.Model):
    """Servidor público com perfil de professor na rede municipal."""

    codigo_rf = models.CharField(max_length=20, primary_key=True)
    nome = models.CharField(max_length=200)
    nome_social = models.CharField(
        max_length=200,
        null=True,  # NOSONAR nome_social:models:Professor
        blank=True,
    )
    cpf = models.CharField(
        max_length=14,
        null=True,  # NOSONAR cpf:models:Professor
        blank=True,
        help_text=(
            "cd_cpf_pessoa do servidor — retornado como CPF"
            " em consultas de perfil."
        ),
    )

    class Meta:

        app_label = "professores"
        db_table = "professor"
        verbose_name = "professor"
        verbose_name_plural = "professores"

    def __str__(self) -> str:
        return f"{self.codigo_rf} - {self.nome}"


class Cargo(models.Model):
    """Cargo cadastrado no EOL para contratos legados."""

    codigo_cargo = models.IntegerField(primary_key=True)
    nome_cargo = models.CharField(max_length=100)
    dt_cancelamento = models.DateField(null=True, blank=True)

    class Meta:
        app_label = "professores"
        db_table = "cargo"
        verbose_name = "cargo"
        verbose_name_plural = "cargos"
        indexes = [
            models.Index(fields=["dt_cancelamento"], name="idx_cargo_cancel"),
        ]

    def __str__(self) -> str:
        return f"{self.codigo_cargo} - {self.nome_cargo}"


class CargoConcurso(models.Model):
    """Cargos relacionados ao tipo de concurso."""

    codigo = models.IntegerField()
    descricao = models.CharField(max_length=40, null=True, blank=True)
    numero_processo = models.IntegerField()
    cargo = models.IntegerField()

    class Meta:
        db_table = "cargo_concurso"


class CargoBaseServidor(models.Model):
    """Nomeação/cargo base do servidor no quadro funcional."""

    id = models.BigAutoField(primary_key=True)
    professor = models.ForeignKey(
        Professor,
        on_delete=models.CASCADE,
        related_name="cargos_base",
        db_column="codigo_rf",
        db_constraint=False,
    )
    codigo_cargo = models.IntegerField(
        help_text="ID do cargo — ref. domínio RH/funcional.",
    )
    descricao_cargo = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Descrição do cargo (dc_cargo via JOIN cargo).",
    )
    situacao_funcional = models.IntegerField(
        null=True,
        blank=True,
        help_text=(
            "cd_situacao_funcional — usado em VerificarValidadeProfessorAsync"
            " (filtro situacao = 6)."
        ),
    )
    dt_posse = models.DateField(null=True, blank=True)
    dt_fim_nomeacao = models.DateField(null=True, blank=True)
    dt_cancelamento = models.DateField(null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "cargo_base_servidor"
        verbose_name = "cargo base do servidor"
        verbose_name_plural = "cargos base dos servidores"
        indexes = [
            models.Index(fields=["professor"], name="idx_cbs_professor"),
            models.Index(fields=["codigo_cargo"], name="idx_cbs_cargo"),
            models.Index(
                fields=["dt_fim_nomeacao"],
                name="idx_cbs_fim_nomeacao",
            ),
            models.Index(
                fields=["professor"],
                condition=Q(dt_fim_nomeacao__isnull=True),
                name="idx_cargobaseservidor_ativorf",
            ),
        ]

    def __str__(self) -> str:
        return f"CargoBase #{self.pk} RF={self.professor_id}"


class LotacaoServidor(models.Model):
    """Lotação do servidor em unidade educacional."""

    id = models.BigAutoField(primary_key=True)
    cargo_base = models.ForeignKey(
        CargoBaseServidor,
        on_delete=models.CASCADE,
        related_name="lotacoes",
        db_constraint=False,
    )
    codigo_unidade_educacao = models.CharField(
        max_length=20,
        help_text=_HELP_UE,
    )
    codigo_dre = models.CharField(max_length=20, null=True, blank=True)
    dt_inicio = models.DateField(null=True, blank=True)
    dt_fim = models.DateField(null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "lotacao_servidor"
        verbose_name = "lotação do servidor"
        verbose_name_plural = "lotações dos servidores"
        indexes = [
            models.Index(fields=["codigo_unidade_educacao"], name="idx_ls_ue"),
            models.Index(fields=["codigo_dre"], name="idx_ls_dre"),
            models.Index(fields=["dt_fim"], name="idx_ls_dt_fim"),
        ]


class FuncionarioCargo(models.Model):
    """Funcionário por cargo."""

    id = models.BigAutoField(primary_key=True)
    codigo_rf = models.CharField(max_length=20)
    nome = models.CharField(max_length=200)
    data_inicio = models.DateTimeField(null=True, blank=True)
    data_fim = models.DateTimeField(null=True, blank=True)
    cargo = models.CharField(max_length=100)
    codigo_cargo = models.IntegerField()

    class Meta:
        app_label = "professores"
        db_table = "funcionario_cargo"
        verbose_name = "funcionario por cargo"
        verbose_name_plural = "funcionarios por cargo"
        indexes = [
            models.Index(
                fields=["codigo_cargo"], name="idx_funcionario_cargo_codigo"
            ),
            models.Index(
                fields=["codigo_rf"], name="idx_funcionario_cargo_rf"
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "codigo_rf",
                    "codigo_cargo",
                    "data_inicio",
                    "data_fim",
                    "cargo",
                ],
                name="uq_funcionario_cargo_vinculo",
                nulls_distinct=False,
            ),
        ]


class FuncionarioVinculoFuncional(models.Model):
    """Vínculo funcional consolidado do servidor."""

    id = models.BigAutoField(primary_key=True)
    rf = models.CharField(max_length=20)
    cpf = models.CharField(max_length=14, null=True, blank=True)
    cd_cargo_base = models.IntegerField(null=True, blank=True)
    cargo_base = models.CharField(max_length=120, null=True, blank=True)
    cd_dre_cargo_base = models.CharField(max_length=20, null=True, blank=True)
    cd_ue_cargo_base = models.CharField(max_length=20, null=True, blank=True)
    ue_cargo_base = models.CharField(max_length=200, null=True, blank=True)
    tipo_vinculo_cargo_base = models.IntegerField(null=True, blank=True)
    data_inicio_cargo_base = models.DateTimeField(null=True, blank=True)
    cd_cargo_sobreposto = models.IntegerField(null=True, blank=True)
    cargo_sobreposto = models.CharField(max_length=120, null=True, blank=True)
    cd_dre_cargo_sobreposto = models.CharField(
        max_length=20,
        null=True,
        blank=True,
    )
    cd_ue_cargo_sobreposto = models.CharField(
        max_length=20,
        null=True,
        blank=True,
    )
    ue_cargo_sobreposto = models.CharField(
        max_length=200,
        null=True,
        blank=True,
    )
    tipo_vinculo_cargo_sobreposto = models.IntegerField(null=True, blank=True)
    data_inicio_cargo_sobreposto = models.DateTimeField(null=True, blank=True)
    cd_funcao_atividade = models.IntegerField(null=True, blank=True)
    funcao_atividade = models.CharField(max_length=120, null=True, blank=True)
    cd_dre_funcao_atividade = models.CharField(
        max_length=20,
        null=True,
        blank=True,
    )
    cd_ue_funcao_atividade = models.CharField(
        max_length=20,
        null=True,
        blank=True,
    )
    ue_funcao_atividade = models.CharField(
        max_length=200,
        null=True,
        blank=True,
    )
    tipo_vinculo_funcao_atividade = models.IntegerField(null=True, blank=True)
    data_inicio_funcao_atividade = models.DateTimeField(
        null=True,
        blank=True,
    )
    dt_cancelamento_funcao_atividade = models.DateTimeField(
        null=True,
        blank=True,
    )
    dt_fim_funcao_atividade = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        app_label = "professores"
        db_table = "funcionario_vinculo_funcional"
        verbose_name = "vínculo funcional do funcionário"
        verbose_name_plural = "vínculos funcionais dos funcionários"
        indexes = [
            models.Index(
                fields=["rf"],
                name="idx_func_vinc_func_rf",
            ),
            models.Index(
                fields=["rf", "cd_cargo_base"],
                name="idx_func_vinc_func_rf_cb",
            ),
            models.Index(
                fields=["cd_ue_cargo_base"],
                name="idx_func_vinc_func_ue_cb",
            ),
            models.Index(
                fields=["cd_dre_cargo_base"],
                name="idx_func_vinc_func_dre_cb",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "rf",
                    "cd_cargo_base",
                    "cd_ue_cargo_base",
                    "tipo_vinculo_cargo_base",
                    "cd_cargo_sobreposto",
                    "cd_ue_cargo_sobreposto",
                    "tipo_vinculo_cargo_sobreposto",
                    "cd_funcao_atividade",
                    "cd_ue_funcao_atividade",
                    "tipo_vinculo_funcao_atividade",
                ],
                name="uq_func_vinc_func_vinculo",
                nulls_distinct=False,
            ),
        ]


class FuncionarioConectaFormacao(models.Model):
    """Funcionário elegível para consultas do Conecta Formação."""

    id = models.BigAutoField(primary_key=True)
    rf = models.CharField(max_length=20)
    nome = models.CharField(max_length=200)
    cpf = models.CharField(max_length=14, null=True, blank=True)
    cargo_codigo = models.IntegerField(null=True, blank=True)
    cargo = models.CharField(max_length=120, null=True, blank=True)
    cargo_dre_codigo = models.CharField(max_length=20, null=True, blank=True)
    cargo_ue_codigo = models.CharField(max_length=20, null=True, blank=True)
    funcao_codigo = models.IntegerField(null=True, blank=True)
    funcao = models.CharField(max_length=120, null=True, blank=True)
    funcao_dre_codigo = models.CharField(max_length=20, null=True, blank=True)
    funcao_ue_codigo = models.CharField(max_length=20, null=True, blank=True)
    tipo_vinculo = models.IntegerField(null=True, blank=True)
    codigo_modalidade = models.IntegerField(null=True, blank=True)
    ano_turma = models.CharField(max_length=10, null=True, blank=True)
    codigo_componente_curricular = models.IntegerField(null=True, blank=True)
    eh_tipo_jornada_jeif = models.BooleanField(default=False)

    class Meta:
        app_label = "professores"
        db_table = "funcionario_conecta_formacao"
        verbose_name = "funcionário do Conecta Formação"
        verbose_name_plural = "funcionários do Conecta Formação"
        indexes = [
            models.Index(
                fields=["rf"],
                name="idx_func_conecta_rf",
            ),
            models.Index(
                fields=["cargo_codigo"],
                name="idx_func_conecta_cargo",
            ),
            models.Index(
                fields=["funcao_codigo"],
                name="idx_func_conecta_funcao",
            ),
            models.Index(
                fields=["cargo_dre_codigo"],
                name="idx_func_conecta_dre",
            ),
            models.Index(
                fields=["codigo_modalidade", "ano_turma"],
                name="idx_func_conecta_mod_ano",
            ),
            models.Index(
                fields=["codigo_componente_curricular"],
                name="idx_func_conecta_comp",
            ),
            models.Index(
                fields=["cargo_codigo", "funcao_codigo"],
                name="idx_func_conecta_cargo_func",
            ),
            models.Index(
                fields=["cargo_ue_codigo"],
                name="idx_func_conecta_cargo_ue",
            ),
            models.Index(
                fields=["funcao_ue_codigo"],
                name="idx_func_conecta_func_ue",
            ),
            models.Index(
                fields=[
                    "codigo_modalidade",
                    "ano_turma",
                    "codigo_componente_curricular",
                ],
                name="idx_func_conecta_mod_ano_comp",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "rf",
                    "cargo_codigo",
                    "cargo_ue_codigo",
                    "funcao_codigo",
                    "funcao_ue_codigo",
                    "tipo_vinculo",
                    "codigo_modalidade",
                    "ano_turma",
                    "codigo_componente_curricular",
                ],
                name="uq_func_conecta_filtro",
                nulls_distinct=False,
            ),
        ]


class FuncionarioConectaModalidadeEscola(models.Model):
    """Modalidade atendida por unidade para consultas do Conecta Formação."""

    id = models.BigAutoField(primary_key=True)
    codigo_ue = models.CharField(max_length=20)
    codigo_modalidade = models.IntegerField()

    class Meta:
        app_label = "professores"
        db_table = "funcionario_conecta_modalidade_escola"
        verbose_name = "modalidade por unidade do Conecta Formação"
        verbose_name_plural = "modalidades por unidade do Conecta Formação"
        indexes = [
            models.Index(
                fields=["codigo_modalidade", "codigo_ue"],
                name="idx_func_conecta_mod_ue",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["codigo_ue", "codigo_modalidade"],
                name="uq_func_conecta_mod_ue",
            ),
        ]


class FuncionarioSistemaPerfil(models.Model):
    """Perfil de sistema associado ao login do funcionário."""

    id = models.BigAutoField(primary_key=True)
    login = models.CharField(max_length=500)
    nome_servidor = models.CharField(
        max_length=200,
        null=True,
        blank=True,
    )
    cpf = models.CharField(
        max_length=50,
        null=True,
        blank=True,
    )
    email = models.CharField(
        max_length=500,
        null=True,
        blank=True,
    )
    uad_codigo = models.CharField(
        max_length=20,
        null=True,
        blank=True,
    )
    perfil = models.UUIDField()
    sis_id = models.IntegerField()

    class Meta:
        app_label = "professores"
        db_table = "funcionario_sistema_perfil"
        verbose_name = "perfil de sistema do funcionario"
        verbose_name_plural = "perfis de sistema dos funcionarios"
        indexes = [
            models.Index(fields=["login"], name="idx_fsp_login"),
            models.Index(fields=["sis_id"], name="idx_fsp_sis_id"),
            models.Index(fields=["perfil"], name="idx_fsp_perfil"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["login", "perfil", "sis_id"],
                name="uq_fsp_login_perfil_sis",
            ),
        ]


class CargoSobrepostoServidor(models.Model):
    """Cargo sobreposto exercido sobre o cargo base."""

    id = models.BigAutoField(primary_key=True)
    cargo_base = models.ForeignKey(
        CargoBaseServidor,
        on_delete=models.CASCADE,
        related_name="cargos_sobrepostos",
        db_constraint=False,
    )
    codigo_cargo = models.IntegerField(
        help_text="ID do cargo sobreposto — ref. domínio RH/funcional.",
    )
    codigo_unidade_local_servico = models.CharField(
        max_length=20,
        help_text="ID da UE onde o cargo sobreposto é exercido.",
    )
    dt_fim_cargo_sobreposto = models.DateField(null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "cargo_sobreposto_servidor"
        verbose_name = "cargo sobreposto do servidor"
        verbose_name_plural = "cargos sobrepostos dos servidores"
        indexes = [
            models.Index(
                fields=["dt_fim_cargo_sobreposto"],
                name="idx_css_dt_fim",
            ),
        ]


class FuncaoAtividadeCargoServidor(models.Model):
    """Função de atividade exercida pelo servidor em determinada unidade."""

    id = models.BigAutoField(primary_key=True)
    cargo_base = models.ForeignKey(
        CargoBaseServidor,
        on_delete=models.CASCADE,
        related_name="funcoes_atividade",
        db_constraint=False,
    )
    codigo_unidade_local_servico = models.CharField(
        max_length=20,
        help_text="ID da UE onde a função é exercida.",
    )
    dt_fim_funcao_atividade = models.DateField(null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "funcao_atividade_cargo_servidor"
        verbose_name = "função de atividade do cargo do servidor"
        verbose_name_plural = "funções de atividade dos cargos dos servidores"


class LaudoMedico(models.Model):
    """Registro de laudo médico que impede atribuição de aulas ao servidor."""

    id = models.BigAutoField(primary_key=True)
    cargo_base = models.ForeignKey(
        CargoBaseServidor,
        on_delete=models.CASCADE,
        related_name="laudos_medicos",
        db_constraint=False,
    )

    class Meta:

        app_label = "professores"
        db_table = "laudo_medico"
        verbose_name = "laudo médico"
        verbose_name_plural = "laudos médicos"


class Pessoa(models.Model):
    """Pessoa física que atua como professor contratado (externo)."""

    codigo_pessoa = models.BigIntegerField(primary_key=True)
    cpf = models.CharField(max_length=14, unique=True)
    nome = models.CharField(max_length=200)
    nome_social = models.CharField(
        max_length=200,
        null=True,  # NOSONAR nome_social:models:Pessoa
        blank=True,
    )
    nome_pai = models.CharField(max_length=200, null=True, blank=True)
    nome_mae = models.CharField(max_length=200, null=True, blank=True)
    data_nascimento = models.DateField(null=True, blank=True)
    rg = models.CharField(max_length=30, null=True, blank=True)
    titulo_eleitoral = models.CharField(max_length=30, null=True, blank=True)
    pis_pasep = models.CharField(max_length=30, null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "pessoa"
        verbose_name = "pessoa"
        verbose_name_plural = "pessoas"

    def __str__(self) -> str:
        return f"{self.cpf} - {self.nome}"


class ContratoExterno(models.Model):
    """Contrato de professor externo/terceirizado com a rede municipal."""

    codigo_contrato = models.BigIntegerField(primary_key=True)
    pessoa = models.ForeignKey(
        Pessoa,
        on_delete=models.CASCADE,
        related_name="contratos",
        db_constraint=False,
    )
    codigo_tipo_funcao = models.IntegerField(
        help_text="ID do tipo de função do funcionário externo.",
    )
    codigo_funcao_externo = models.IntegerField(null=True, blank=True)
    dc_funcao_externo = models.CharField(max_length=100, null=True, blank=True)
    dc_tipo_funcionario_externo = models.CharField(
        max_length=100, null=True, blank=True
    )
    codigo_unidade_educacao = models.CharField(
        max_length=20,
        help_text=_HELP_UE,
    )
    dt_cancelamento = models.DateField(null=True, blank=True)
    codigo_motivo_desligamento = models.IntegerField(null=True, blank=True)
    codigo_tipo_escola = models.IntegerField(null=True, blank=True)
    codigo_tipo_ue = models.IntegerField(null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "contrato_externo"
        verbose_name = "contrato externo"
        verbose_name_plural = "contratos externos"
        indexes = [
            models.Index(fields=["codigo_unidade_educacao"], name="idx_ce_ue"),
            models.Index(
                fields=["dt_cancelamento"],
                name="idx_ce_cancelamento",
            ),
        ]


class AtribuicaoAula(models.Model):
    """Atribuição de aula a um servidor no EOL."""

    id = models.BigAutoField(primary_key=True)
    cargo_base = models.ForeignKey(
        CargoBaseServidor,
        on_delete=models.CASCADE,
        related_name="atribuicoes",
        db_constraint=False,
    )
    codigo_unidade_educacao = models.CharField(
        max_length=20,
        null=True,
        blank=True,
        help_text=_HELP_UE,
    )
    codigo_turma_escola = models.BigIntegerField(
        null=True,
        blank=True,
        help_text=_HELP_TURMA,
    )
    codigo_turma_escola_grade_programa = models.BigIntegerField(
        null=True,
        blank=True,
        help_text="ID da grade/programa da turma.",
    )
    descricao_turma_escola = models.CharField(
        max_length=200,
        null=True,
        blank=True,
        help_text="Descrição da turma escolar.",
    )
    codigo_grade = models.IntegerField(
        null=True,
        blank=True,
        help_text=_HELP_GRADE,
    )
    codigo_componente_curricular = models.IntegerField(
        null=True,
        blank=True,
        help_text=_HELP_COMP,
    )
    descricao_componente_curricular = models.CharField(
        max_length=200,
        null=True,
        blank=True,
        help_text="Descrição do componente curricular.",
    )
    codigo_serie_grade = models.IntegerField(
        null=True,
        blank=True,
        help_text="ID de série-grade — ref. domínio pedagógico.",
    )
    ano_escolar = models.CharField(max_length=5, null=True, blank=True)
    ano_atribuicao = models.IntegerField(null=True, blank=True)
    codigo_etapa_ensino = models.IntegerField(null=True, blank=True)
    dt_atribuicao_aula = models.DateField(null=True, blank=True)
    dt_disponibilizacao_aulas = models.DateField(
        null=True,
        blank=True,
        help_text=(
            "Data efetiva de fim da atribuição: quando a origem não informa "
            "a disponibilização, assume a data de fim da turma."
        ),
    )
    dt_disponibilizacao_aulas_origem = models.DateField(
        null=True,
        blank=True,
        help_text=(
            "Data de disponibilização como consta na origem, sem "
            "substituição. O nulo distingue a atribuição ainda ativa."
        ),
    )
    dt_inicio_turma = models.DateField(null=True, blank=True)
    dt_fim_turma = models.DateField(null=True, blank=True)
    codigo_motivo_disponibilizacao = models.IntegerField(null=True, blank=True)
    dt_cancelamento = models.DateField(null=True, blank=True)
    codigo_dre = models.CharField(max_length=20, null=True, blank=True)
    nome_dre = models.CharField(max_length=200, null=True, blank=True)
    abreviacao_dre = models.CharField(max_length=100, null=True, blank=True)
    nome_unidade_educacional = models.CharField(
        max_length=200, null=True, blank=True
    )
    codigo_tipo_escola = models.IntegerField(null=True, blank=True)
    codigo_tipo_turma = models.IntegerField(null=True, blank=True)
    modalidade = models.CharField(max_length=50, null=True, blank=True)
    codigo_modalidade = models.IntegerField(null=True, blank=True)
    semestre = models.IntegerField(null=True, blank=True)
    duracao_turno = models.IntegerField(null=True, blank=True)
    tipo_turno = models.IntegerField(null=True, blank=True)
    codigo_rf = models.CharField(max_length=20, null=True, blank=True)
    cargo_professor = models.BooleanField(default=True, db_default=True)
    tem_etapa_atribuida = models.BooleanField(default=False, db_default=False)
    tem_turma_atribuida = models.BooleanField(default=False, db_default=False)
    tem_turma_disponibilizada = models.BooleanField(
        default=False, db_default=False
    )
    ano_serie_disponibilizada = models.CharField(
        max_length=10, null=True, blank=True
    )
    codigo_etapa_ensino_grade = models.IntegerField(null=True, blank=True)
    # A unidade da atribuição pode ser diferente da escola da turma.
    tipo_escola_atribuicao = models.IntegerField(null=True)
    tipo_unidade_atribuicao = models.IntegerField(null=True)
    unidade_atribuicao_valida = models.BooleanField(null=True)
    componente_ativo = models.BooleanField(null=True)
    data_atribuicao_origem = models.DateTimeField(null=True)
    data_inicio_atribuicao = models.DateTimeField(null=True, blank=True)
    data_fim_turma = models.DateTimeField(null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "atribuicao_aula"
        verbose_name = "atribuição de aula"
        verbose_name_plural = "atribuições de aulas"
        indexes = [
            models.Index(
                fields=["codigo_rf", "ano_atribuicao"], name="idx_aa_rf_ano"
            ),
            models.Index(fields=["codigo_unidade_educacao"], name="idx_aa_ue"),
            models.Index(
                fields=["codigo_unidade_educacao", "ano_atribuicao"],
                name="idx_aa_ue_ano",
            ),
            models.Index(fields=["codigo_turma_escola"], name="idx_aa_turma"),
            models.Index(
                fields=["codigo_componente_curricular"],
                name="idx_aa_componente",
            ),
            models.Index(fields=["ano_atribuicao"], name="idx_aa_ano"),
            models.Index(
                fields=["dt_cancelamento"],
                name="idx_aa_cancelamento",
            ),
        ]


class AtribuicaoExterno(models.Model):
    """Atribuição de aulas ao professor externo/contratado."""

    id = models.BigAutoField(primary_key=True)
    contrato_externo = models.ForeignKey(
        ContratoExterno,
        on_delete=models.CASCADE,
        related_name="atribuicoes",
        db_constraint=False,
    )
    codigo_unidade_educacao = models.CharField(
        max_length=20,
        help_text=_HELP_UE,
    )
    codigo_turma_escola = models.BigIntegerField(
        null=True,
        blank=True,
        help_text=_HELP_TURMA,
    )
    descricao_turma_escola = models.CharField(
        max_length=200,
        null=True,
        blank=True,
        help_text="Descrição da turma escolar.",
    )
    codigo_grade = models.IntegerField(
        help_text=_HELP_GRADE,
    )
    codigo_componente_curricular = models.IntegerField(
        help_text=_HELP_COMP,
    )
    descricao_componente_curricular = models.CharField(
        max_length=200,
        null=True,
        blank=True,
        help_text="Descrição do componente curricular.",
    )
    codigo_serie_grade = models.IntegerField(
        null=True,
        blank=True,
        help_text="ID de série-grade — ref. domínio pedagógico.",
    )
    codigo_turma_escola_grade_programa = models.BigIntegerField(
        null=True,
        blank=True,
        help_text="ID da grade/programa da turma.",
    )
    ano_escolar = models.CharField(max_length=5, null=True, blank=True)
    ano_atribuicao = models.IntegerField()
    codigo_etapa_ensino = models.IntegerField(null=True, blank=True)
    dt_atribuicao = models.DateField()
    dt_disponibilizacao = models.DateField(null=True, blank=True)
    dt_inicio_turma = models.DateField(null=True, blank=True)
    dt_fim_turma = models.DateField(null=True, blank=True)
    codigo_motivo_disponibilizacao_externo = models.IntegerField(
        null=True, blank=True
    )
    dt_cancelamento = models.DateField(null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "atribuicao_externo"
        verbose_name = "atribuição de professor externo"
        verbose_name_plural = "atribuições de professores externos"
        indexes = [
            models.Index(fields=["codigo_unidade_educacao"], name="idx_ae_ue"),
            models.Index(fields=["codigo_turma_escola"], name="idx_ae_turma"),
            models.Index(
                fields=["codigo_componente_curricular"],
                name="idx_ae_componente",
            ),
            models.Index(fields=["ano_atribuicao"], name="idx_ae_ano"),
            models.Index(
                fields=["dt_cancelamento"],
                name="idx_ae_cancelamento",
            ),
        ]


class ProfessorEscolaAno(models.Model):
    """Professor vinculado à escola por turma e componente."""

    id = models.BigAutoField(primary_key=True)
    origem = models.CharField(max_length=20)
    codigo_escola = models.CharField(max_length=20, help_text=_HELP_UE)
    ano_letivo = models.IntegerField()
    codigo_turma = models.BigIntegerField(help_text=_HELP_TURMA)
    codigo_rf = models.CharField(max_length=20)
    codigo_componente_curricular = models.IntegerField(help_text=_HELP_COMP)
    nome = models.CharField(max_length=200)
    cargo = models.CharField(max_length=100, null=True, blank=True)
    cpf = models.CharField(max_length=14, null=True, blank=True)
    data_inicio_exercicio = models.DateTimeField(null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "professor_escola_ano"
        verbose_name = "professor por escola e ano"
        verbose_name_plural = "professores por escola e ano"
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "origem",
                    "codigo_escola",
                    "ano_letivo",
                    "codigo_turma",
                    "codigo_rf",
                    "codigo_componente_curricular",
                    "cargo",
                    "cpf",
                    "data_inicio_exercicio",
                ],
                name="uq_prof_esc_ano_legado",
            )
        ]
        indexes = [
            models.Index(
                fields=["codigo_escola", "ano_letivo"],
                name="idx_prof_esc_ano_ue_ano",
            ),
            models.Index(fields=["codigo_rf"], name="idx_prof_esc_ano_rf"),
        ]


class FuncionarioUnidadeEducacional(models.Model):
    """Funcionario consolidado por unidade educacional."""

    id = models.BigAutoField(primary_key=True)
    codigo_rf = models.CharField(max_length=20)
    nome = models.CharField(max_length=200)
    nome_social = models.CharField(max_length=200, null=True, blank=True)
    cpf = models.CharField(
        max_length=14,
        null=True,
        blank=True,
    )
    codigo_ue = models.CharField(max_length=20)
    codigo_dre = models.CharField(max_length=20, null=True, blank=True)
    data_inicio = models.DateTimeField(default=_data_chave_padrao)
    data_fim = models.DateTimeField(null=True, blank=True)
    dt_fim_nomeacao = models.DateTimeField(null=True, blank=True)
    dt_fim_funcao_atividade = models.DateTimeField(null=True, blank=True)
    origem_vinculo = models.CharField(max_length=30, null=True, blank=True)
    codigo_cargo = models.IntegerField(null=True, blank=True)
    cargo = models.CharField(max_length=100, null=True, blank=True)
    codigo_tipo_funcao_atividade = models.IntegerField(default=0)
    eh_professor = models.BooleanField(default=False)
    esta_afastado = models.BooleanField(default=False)
    funcao_externo = models.IntegerField(default=0)
    tipo_funcao_externo = models.IntegerField(default=0)
    nome_ue = models.CharField(max_length=200, null=True, blank=True)
    tipo_funcionario_externo = models.CharField(
        max_length=100, null=True, blank=True
    )
    dc_funcao_externo = models.CharField(max_length=100, null=True, blank=True)
    supervisor_dre = models.BooleanField(default=False)
    pessoa = models.ForeignKey(
        Pessoa,
        on_delete=models.DO_NOTHING,
        null=True,
        blank=True,
        db_constraint=False,
    )

    class Meta:

        app_label = "professores"
        db_table = "funcionario_unidade_educacional"
        verbose_name = "funcionario"
        verbose_name_plural = "funcionarios"
        indexes = [
            models.Index(fields=["codigo_ue"], name="idx_funcionario_ue"),
            models.Index(fields=["codigo_dre"], name="idx_funcionario_dre"),
            models.Index(
                fields=["codigo_cargo"], name="idx_funcionario_cargo"
            ),
            models.Index(fields=["codigo_rf"], name="idx_funcionario_rf"),
            models.Index(
                fields=["codigo_ue", "codigo_cargo"],
                name="idx_funcionario_ue_cargo",
            ),
            models.Index(
                fields=["codigo_dre", "codigo_cargo"],
                name="idx_funcionario_dre_cargo",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "codigo_rf",
                    "codigo_ue",
                    "codigo_cargo",
                    "codigo_tipo_funcao_atividade",
                    "data_inicio",
                    "data_fim",
                    "funcao_externo",
                    "tipo_funcao_externo",
                ],
                name="uq_funcionario_rf_ue_cargo_funcao_vinculo",
                nulls_distinct=False,
            ),
        ]


class TurmaAtribuidaUe(models.Model):
    """Turma atribuída por vínculo do funcionário com UE."""

    id = models.BigAutoField(primary_key=True)
    codigo_escola = models.CharField(max_length=6)
    codigo_turma = models.BigIntegerField()
    ano_letivo = models.IntegerField()
    modalidade = models.CharField(max_length=15, null=True, blank=True)
    semestre = models.IntegerField(null=True, blank=True)
    codigo_modalidade = models.IntegerField(null=True, blank=True)
    codigo_dre = models.CharField(max_length=6, null=True, blank=True)
    dre = models.CharField(max_length=60, null=True, blank=True)
    dre_abreviacao = models.CharField(max_length=60, null=True, blank=True)
    ue = models.CharField(max_length=60, null=True, blank=True)
    ue_abreviacao = models.CharField(max_length=60, null=True, blank=True)
    nome_turma = models.CharField(max_length=15, null=True, blank=True)
    ano = models.CharField(max_length=18, null=True, blank=True)
    tipo_ue = models.CharField(max_length=25, null=True, blank=True)
    codigo_tipo_ue = models.IntegerField(null=True, blank=True)
    codigo_tipo_escola = models.IntegerField(null=True, blank=True)
    tipo_escola = models.CharField(max_length=12, null=True, blank=True)
    duracao_turno = models.IntegerField(null=True, blank=True)
    tipo_turno = models.IntegerField(null=True, blank=True)
    usuario_rf = models.CharField(max_length=10)
    cargo = models.IntegerField(null=True, blank=True)
    cargo_sobreposto = models.IntegerField(null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "turma_atribuida_ue"
        verbose_name = "turma atribuída por UE"
        verbose_name_plural = "turmas atribuídas por UE"
        indexes = [
            models.Index(fields=["usuario_rf"], name="idx_tau_usuario_rf"),
            models.Index(fields=["codigo_escola"], name="idx_tau_cod_ue"),
            models.Index(fields=["codigo_dre"], name="idx_tau_cod_dre"),
            models.Index(fields=["cargo"], name="idx_tau_cargo"),
            models.Index(
                fields=["cargo_sobreposto"], name="idx_tau_cargo_sobreposto"
            ),
        ]


class DisciplinaTurmaAtribuidaUe(models.Model):
    """Disciplina atribuída por vínculo do funcionário com UE."""

    id = models.BigAutoField(primary_key=True)
    codigo_escola = models.CharField(max_length=6)
    codigo_turma = models.BigIntegerField()
    ano_letivo = models.IntegerField()
    usuario_rf = models.CharField(max_length=10)
    codigo_componente_curricular = models.IntegerField()
    descricao_componente_curricular = models.CharField(max_length=200)
    codigo_componente_curricular_pai = models.IntegerField(
        null=True,
        blank=True,
    )
    regencia = models.BooleanField(default=False)
    codigo_componente_territorio_saber = models.IntegerField(
        null=True,
        blank=True,
    )
    territorio_saber = models.BooleanField(default=False)
    codigo_dre = models.CharField(max_length=6, null=True, blank=True)
    codigo_tipo_escola = models.IntegerField(null=True, blank=True)
    tipo_escola = models.CharField(max_length=12, null=True, blank=True)
    cargo = models.IntegerField(null=True, blank=True)
    cargo_sobreposto = models.IntegerField(null=True, blank=True)

    class Meta:

        app_label = "professores"
        db_table = "disciplina_turma_atribuida_ue"
        verbose_name = "disciplina atribuída por vínculo com UE"
        verbose_name_plural = "disciplinas atribuídas por vínculo com UE"
        indexes = [
            models.Index(
                fields=["usuario_rf", "codigo_turma"],
                name="idx_dtau_rf_turma",
            ),
            models.Index(
                fields=["codigo_turma", "codigo_componente_curricular"],
                name="idx_dtau_turma_comp",
            ),
            models.Index(fields=["ano_letivo"], name="idx_dtau_ano"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "usuario_rf",
                    "codigo_turma",
                    "codigo_componente_curricular",
                    "cargo",
                    "cargo_sobreposto",
                ],
                name="uq_dtau_rf_turma_comp_cargo",
            )
        ]


class AdministradorEscola(models.Model):
    """Administradores SGP por escola.

    Armazena logins/RFs de usuários com perfil de administrador SGP
    em cada unidade educacional. Dados sincronizados do CoreSSO.
    """

    codigo_ue = models.CharField(
        max_length=20,
        db_index=True,
        help_text="Código EOL da unidade educacional.",
    )
    rf_login = models.CharField(
        max_length=50,
        help_text="RF/Login do administrador no sistema SGP.",
    )
    data_sincronizacao = models.DateTimeField(
        auto_now=True,
        help_text="Data/hora da última sincronização do CoreSSO.",
    )

    class Meta:
        app_label = "professores"
        db_table = "administrador_escola"
        verbose_name = "administrador SGP da escola"
        verbose_name_plural = "administradores SGP das escolas"
        indexes = [
            models.Index(fields=["codigo_ue"], name="idx_adm_escola_ue"),
        ]

    def __str__(self) -> str:
        return f"{self.rf_login} @ {self.codigo_ue}"


class ServidorVinculo(models.Model):
    """Registra uma origem de vínculo associada à nomeação do servidor."""

    id = models.BigAutoField(primary_key=True)
    codigo_servidor = models.IntegerField(db_index=True)
    codigo_rf = models.CharField(max_length=20, null=True, db_index=True)
    nome = models.CharField(max_length=200)
    cpf = models.CharField(max_length=14, null=True, db_index=True)
    cargo_base_id = models.BigIntegerField(db_index=True)
    codigo_cargo = models.IntegerField(null=True)
    cargo_valido = models.BooleanField()
    origem = models.CharField(max_length=24)
    codigo_ue = models.CharField(max_length=20, null=True)
    tipo_escola = models.IntegerField(null=True)
    tipo_unidade = models.IntegerField(null=True)
    unidade_valida = models.BooleanField()
    tem_referencia_tipo_3 = models.BooleanField(default=False)
    inicio = models.DateTimeField(null=True)
    fim = models.DateTimeField(null=True)
    cancelamento = models.DateTimeField(null=True)
    cargo_sobreposto_id = models.BigIntegerField(null=True)
    codigo_funcao = models.IntegerField(null=True)
    codigo_laudo = models.BigIntegerField(null=True)
    tipo_laudo = models.CharField(max_length=1, null=True)

    class Meta:
        db_table = "servidor_vinculo"

    def __str__(self) -> str:
        """Identifica a nomeação e a origem do vínculo."""
        return f"{self.cargo_base_id} - {self.origem}"


class UsuarioEolServidor(models.Model):
    """Dados do usuário EOL, cargos e funções de atividade."""

    id = models.BigAutoField(primary_key=True)

    codigo_rf = models.CharField(
        max_length=7, null=True, blank=True
    )  # NOSONAR
    nome = models.CharField(max_length=70, null=True, blank=True)  # NOSONAR
    cpf = models.CharField(max_length=11, null=True, blank=True)  # NOSONAR
    codigo_servidor = models.IntegerField()

    tipo_laudo = models.CharField(
        max_length=1, null=True, blank=True
    )  # NOSONAR
    data_cessacao_laudo = models.DateTimeField(null=True, blank=True)

    cargo_id = models.IntegerField()
    codigo_cargo_sobreposto_referencia = models.IntegerField(
        null=True, blank=True
    )
    cargo_base_id = models.IntegerField()
    codigo_componente_curricular = models.IntegerField(null=True, blank=True)
    tipo_escola_cargo_base = models.IntegerField(null=True, blank=True)
    data_atribuicao = models.DateTimeField(null=True, blank=True)
    cargo_base = models.IntegerField()
    tipo_unidade_educacao_base = models.IntegerField(null=True, blank=True)

    cargo_sobreposto_id = models.IntegerField(null=True, blank=True)
    cargo_sobreposto_objeto_id = models.IntegerField(null=True, blank=True)
    tipo_escola_cargo_sobreposto = models.IntegerField(null=True, blank=True)
    codigo_cargo_sobreposto = models.IntegerField(null=True, blank=True)
    tipo_unidade_educacao_sobre = models.IntegerField(null=True, blank=True)

    codigo_funcao_atividade = models.IntegerField(null=True, blank=True)
    tipo_escola_funcao_atividade = models.IntegerField(null=True, blank=True)
    tipo_unidade_educacao_funcao_atividade = models.IntegerField(
        null=True, blank=True
    )

    class Meta:
        app_label = "professores"
        db_table = "usuario_eol_servidor"
        verbose_name = "usuário EOL do servidor"
        verbose_name_plural = "usuários EOL dos servidores"
        indexes = [
            models.Index(
                fields=["codigo_servidor"],
                name="idx_ues_codigo_servidor",
            ),
            models.Index(
                fields=["codigo_rf"],
                name="idx_ues_codigo_rf",
            ),
            models.Index(
                fields=["cpf"],
                name="idx_ues_cpf",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.codigo_servidor} - {self.codigo_rf}"
