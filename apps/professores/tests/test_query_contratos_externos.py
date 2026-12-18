"""Valida o enriquecimento de contratos com funções vindas do EOL."""

import sqlite3

from django.test import SimpleTestCase

from apps.professores.queries import SQL_CONTRATOS_EXTERNOS


class QueryContratosExternosTest(SimpleTestCase):
    """Executa a consulta sobre um cadastro de funções sem códigos fixos."""

    def test_enriquece_sem_filtrar_cancelamento_ou_desligamento(self) -> None:
        """Mantém contratos de todas as funções e transporta seus estados."""
        with sqlite3.connect(":memory:") as banco:
            banco.executescript(
                """
                CREATE TABLE funcao_funcionario_externo (
                    cd_tipo_funcao_funcionario_externo INTEGER PRIMARY KEY,
                    cd_funcao_externo INTEGER,
                    cd_tipo_funcionario_externo INTEGER
                );
                CREATE TABLE funcao_externo (
                    cd_funcao_externo INTEGER PRIMARY KEY,
                    dc_funcao_externo TEXT
                );
                CREATE TABLE tipo_funcionario_externo (
                    cd_tipo_funcionario_externo INTEGER PRIMARY KEY,
                    dc_tipo_funcionario_externo TEXT
                );
                CREATE TABLE v_cadastro_unidade_educacao (
                    cd_unidade_educacao TEXT PRIMARY KEY,
                    tp_unidade_educacao INTEGER
                );
                CREATE TABLE escola (
                    cd_escola TEXT PRIMARY KEY,
                    tp_escola INTEGER
                );
                CREATE TABLE pessoa (
                    cd_pessoa INTEGER PRIMARY KEY
                );
                CREATE TABLE contrato_externo (
                    cd_contrato_externo INTEGER PRIMARY KEY,
                    cd_pessoa INTEGER,
                    cd_tipo_funcao_funcionario_externo INTEGER,
                    cd_unidade_educacao TEXT,
                    dt_cancelamento TEXT,
                    cd_motivo_desligamento_externo INTEGER
                );
                INSERT INTO funcao_funcionario_externo VALUES
                    (10, 3, 1), (200, 99, 2);
                INSERT INTO funcao_externo VALUES (3, 'PROFESSOR');
                INSERT INTO tipo_funcionario_externo VALUES (1, 'CONTRATADO');
                INSERT INTO v_cadastro_unidade_educacao VALUES
                    ('000001', 1), ('000002', 2), ('000003', 3);
                INSERT INTO escola VALUES
                    ('000001', 10), ('000002', 20), ('000003', 30);
                INSERT INTO pessoa VALUES (500), (501);
                INSERT INTO contrato_externo VALUES
                    (1, 500, 10, '000001', NULL, NULL),
                    (2, 501, 200, '000002', '2020-01-01', 5),
                    (3, 999, 10, '000003', NULL, NULL);
                """
            )
            contratos = banco.execute(SQL_CONTRATOS_EXTERNOS).fetchall()
        self.assertCountEqual(
            contratos,
            [
                (
                    1,
                    500,
                    10,
                    "000001",
                    None,
                    None,
                    3,
                    "PROFESSOR",
                    "CONTRATADO",
                    1,
                    10,
                ),
                (2, 501, 200, "000002", "2020-01-01", 5, 99, None, None, 2, 20),
            ],
        )
