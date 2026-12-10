"""Testes de string representation dos modelos de professores."""

from django.db import models
from django.test import TestCase

from apps.professores.models import (
    Cargo,
    CargoBaseServidor,
    CargoConcurso,
    FuncionarioCargo,
    FuncionarioSistemaPerfil,
    FuncionarioUnidadeEducacional,
    Pessoa,
    Professor,
    UsuarioEolServidor,
)


class ProfessoresModelsTest(TestCase):
    """Testes para cobrir métodos __str__ do app professores."""

    def test_professor_str(self) -> None:
        """Verifica __str__ de Professor."""
        obj = Professor(codigo_rf="123456", nome="PROF TESTE")
        self.assertEqual(str(obj), "123456 - PROF TESTE")

    def test_cargo_meta_e_str(self) -> None:
        """Valida metadados e representação de Cargo."""
        obj = Cargo(codigo_cargo=3360, nome_cargo="DIRETOR")

        self.assertEqual(str(obj), "3360 - DIRETOR")
        meta = Cargo._meta
        self.assertEqual(meta.db_table, "cargo")
        self.assertEqual(meta.pk.name, "codigo_cargo")
        self.assertEqual(meta.get_field("nome_cargo").max_length, 100)
        self.assertTrue(meta.get_field("dt_cancelamento").null)
        self.assertIn(
            "idx_cargo_cancel", {indice.name for indice in meta.indexes}
        )

    def test_cargo_base_str(self) -> None:
        """Verifica __str__ de CargoBaseServidor."""
        p = Professor(codigo_rf="12345", nome="P")
        obj = CargoBaseServidor(id=1, professor=p)
        self.assertEqual(str(obj), "CargoBase #1 RF=12345")

    def test_cargo_concurso_campos(self) -> None:
        """Confere o contrato da tabela de cargos de concurso."""
        meta = CargoConcurso._meta
        self.assertEqual(meta.db_table, "cargo_concurso")
        self.assertIsInstance(meta.pk, models.BigAutoField)
        for nome in ("codigo", "numero_processo", "cargo"):
            campo = meta.get_field(nome)
            self.assertIsInstance(campo, models.IntegerField)
            self.assertFalse(campo.null)
        descricao = meta.get_field("descricao")
        self.assertEqual(descricao.max_length, 40)
        self.assertTrue(descricao.null)

    def test_pessoa_str(self) -> None:
        """Verifica __str__ de Pessoa."""
        obj = Pessoa(cpf="123.456.789-00", nome="PESSOA TESTE")
        self.assertEqual(str(obj), "123.456.789-00 - PESSOA TESTE")

    def test_pessoa_meta_dados_pessoais(self) -> None:
        """Valida campos pessoais opcionais de Pessoa."""
        meta = Pessoa._meta
        self.assertTrue(meta.get_field("nome_pai").null)
        self.assertEqual(meta.get_field("nome_pai").max_length, 200)
        self.assertTrue(meta.get_field("nome_mae").null)
        self.assertEqual(meta.get_field("nome_mae").max_length, 200)
        self.assertTrue(meta.get_field("data_nascimento").null)
        self.assertTrue(meta.get_field("rg").null)
        self.assertEqual(meta.get_field("rg").max_length, 30)
        self.assertTrue(meta.get_field("titulo_eleitoral").null)
        self.assertEqual(meta.get_field("titulo_eleitoral").max_length, 30)
        self.assertTrue(meta.get_field("pis_pasep").null)
        self.assertEqual(meta.get_field("pis_pasep").max_length, 30)

    def test_funcionario_meta(self) -> None:
        """Valida metadados de FuncionarioUnidadeEducacional."""
        meta = FuncionarioUnidadeEducacional._meta
        self.assertEqual(meta.db_table, "funcionario_unidade_educacional")
        self.assertEqual(meta.pk.name, "id")
        self.assertEqual(meta.get_field("codigo_rf").max_length, 20)
        self.assertFalse(meta.get_field("data_inicio").null)
        self.assertTrue(meta.get_field("data_fim").null)
        self.assertTrue(meta.get_field("dt_fim_nomeacao").null)
        self.assertTrue(meta.get_field("dt_fim_funcao_atividade").null)
        self.assertTrue(meta.get_field("origem_vinculo").null)
        self.assertFalse(meta.get_field("codigo_tipo_funcao_atividade").null)
        self.assertTrue(meta.get_field("codigo_cargo").null)
        self.assertTrue(meta.get_field("pessoa").null)
        self.assertFalse(meta.get_field("pessoa").db_constraint)
        self.assertTrue(meta.get_field("nome_ue").null)
        self.assertEqual(meta.get_field("nome_ue").max_length, 200)
        self.assertTrue(meta.get_field("tipo_funcionario_externo").null)
        self.assertEqual(
            meta.get_field("tipo_funcionario_externo").max_length, 100
        )
        self.assertTrue(meta.get_field("dc_funcao_externo").null)
        self.assertEqual(meta.get_field("dc_funcao_externo").max_length, 100)
        self.assertFalse(meta.get_field("supervisor_dre").null)
        self.assertFalse(meta.get_field("supervisor_dre").default)
        nomes_indices = {indice.name for indice in meta.indexes}
        self.assertIn("idx_funcionario_ue", nomes_indices)
        self.assertIn("idx_funcionario_cargo", nomes_indices)
        self.assertIn("idx_funcionario_rf", nomes_indices)
        self.assertIn("idx_funcionario_ue_cargo", nomes_indices)
        nomes_constraints = {
            constraint.name for constraint in meta.constraints
        }
        self.assertIn(
            "uq_funcionario_rf_ue_cargo_funcao_vinculo",
            nomes_constraints,
        )
        constraint = next(
            constraint
            for constraint in meta.constraints
            if constraint.name == "uq_funcionario_rf_ue_cargo_funcao_vinculo"
        )
        self.assertFalse(constraint.nulls_distinct)

    def test_funcionario_cargo_meta(self) -> None:
        """Valida metadados de FuncionarioCargo."""
        meta = FuncionarioCargo._meta
        self.assertEqual(meta.db_table, "funcionario_cargo")
        self.assertEqual(meta.pk.name, "id")
        self.assertEqual(meta.get_field("codigo_rf").max_length, 20)
        self.assertTrue(meta.get_field("data_inicio").null)
        self.assertTrue(meta.get_field("data_fim").null)
        nomes_indices = {indice.name for indice in meta.indexes}
        self.assertIn("idx_funcionario_cargo_codigo", nomes_indices)
        self.assertIn("idx_funcionario_cargo_rf", nomes_indices)
        nomes_constraints = {
            constraint.name for constraint in meta.constraints
        }
        self.assertIn("uq_funcionario_cargo_vinculo", nomes_constraints)
        constraint = next(
            constraint
            for constraint in meta.constraints
            if constraint.name == "uq_funcionario_cargo_vinculo"
        )
        self.assertFalse(constraint.nulls_distinct)

    def test_funcionario_sistema_perfil_meta(self) -> None:
        """Valida metadados de FuncionarioSistemaPerfil."""
        meta = FuncionarioSistemaPerfil._meta
        self.assertEqual(meta.db_table, "funcionario_sistema_perfil")
        self.assertEqual(meta.pk.name, "id")
        self.assertEqual(meta.get_field("login").max_length, 500)
        self.assertEqual(meta.get_field("nome_servidor").max_length, 200)
        self.assertTrue(meta.get_field("nome_servidor").null)
        self.assertEqual(meta.get_field("cpf").max_length, 50)
        self.assertTrue(meta.get_field("cpf").null)
        self.assertEqual(meta.get_field("email").max_length, 500)
        self.assertTrue(meta.get_field("email").null)
        self.assertEqual(meta.get_field("uad_codigo").max_length, 20)
        self.assertTrue(meta.get_field("uad_codigo").null)
        self.assertEqual(
            meta.get_field("perfil").get_internal_type(), "UUIDField"
        )
        self.assertEqual(
            meta.get_field("sis_id").get_internal_type(), "IntegerField"
        )
        nomes_indices = {indice.name for indice in meta.indexes}
        self.assertIn("idx_fsp_login", nomes_indices)
        self.assertIn("idx_fsp_sis_id", nomes_indices)
        self.assertIn("idx_fsp_perfil", nomes_indices)
        nomes_constraints = {
            constraint.name for constraint in meta.constraints
        }
        self.assertIn("uq_fsp_login_perfil_sis", nomes_constraints)

    def test_usuario_eol_servidor_meta_e_str(self) -> None:
        """Valide os metadados e a representação textual do servidor."""
        obj = UsuarioEolServidor(
            codigo_servidor=100,
            codigo_rf="0012345",
        )

        self.assertEqual(str(obj), "100 - 0012345")

        meta = UsuarioEolServidor._meta

        self.assertEqual(meta.db_table, "usuario_eol_servidor")
        self.assertIsInstance(meta.pk, models.BigAutoField)
        self.assertEqual(meta.get_field("codigo_rf").max_length, 7)
        self.assertEqual(meta.get_field("nome").max_length, 70)
        self.assertEqual(meta.get_field("cpf").max_length, 11)
        self.assertEqual(meta.get_field("tipo_laudo").max_length, 1)

        indices = {indice.name: indice.fields for indice in meta.indexes}

        self.assertEqual(
            indices["idx_ues_codigo_servidor"],
            ["codigo_servidor"],
        )
        self.assertEqual(
            indices["idx_ues_codigo_rf"],
            ["codigo_rf"],
        )
        self.assertEqual(
            indices["idx_ues_cpf"],
            ["cpf"],
        )
