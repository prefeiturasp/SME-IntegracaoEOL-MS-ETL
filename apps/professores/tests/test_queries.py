"""Testes das consultas do EOL para o domínio de professores."""

import sqlite3
from contextlib import closing
from dataclasses import fields

from django.test import SimpleTestCase

from apps.professores.dtos.model_in import AtribuicaoAulaIn
from apps.professores.queries import (
    CARGOS_PROFESSOR,
    SQL_ATRIBUICOES_AULA,
    SQL_CONTRATOS_EXTERNOS,
)

_CADASTRO_EOL = """
    CREATE TABLE atribuicao_aula (
        cd_atribuicao_aula INTEGER PRIMARY KEY, cd_cargo_base_servidor INTEGER,
        cd_unidade_educacao TEXT, cd_grade INTEGER,
        cd_componente_curricular INTEGER, cd_serie_grade INTEGER,
        cd_turma_escola_grade_programa INTEGER, an_atribuicao INTEGER,
        dt_atribuicao_aula TEXT, dt_disponibilizacao_aulas TEXT,
        cd_motivo_disponibilizacao INTEGER, dt_cancelamento TEXT
    );
    CREATE TABLE v_cargo_base_cotic (
        cd_cargo_base_servidor INTEGER PRIMARY KEY, cd_servidor INTEGER,
        cd_cargo INTEGER
    );
    CREATE TABLE v_servidor_cotic (
        cd_servidor INTEGER PRIMARY KEY, cd_registro_funcional TEXT
    );
    CREATE TABLE serie_turma_grade (
        cd_serie_grade INTEGER PRIMARY KEY, cd_turma_escola INTEGER,
        cd_serie_ensino INTEGER, cd_escola_grade INTEGER
    );
    CREATE TABLE turma_escola_grade_programa (
        cd_turma_escola_grade_programa INTEGER PRIMARY KEY,
        cd_turma_escola INTEGER
    );
    CREATE TABLE turma_escola (
        cd_turma_escola INTEGER PRIMARY KEY, dc_turma_escola TEXT,
        cd_escola TEXT, an_letivo INTEGER, cd_tipo_turma INTEGER,
        dt_inicio_turma TEXT, dt_fim_turma TEXT, cd_tipo_turno INTEGER,
        cd_duracao INTEGER
    );
    CREATE TABLE serie_turma_escola (cd_turma_escola INTEGER);
    CREATE TABLE escola_grade (
        cd_escola_grade INTEGER PRIMARY KEY, cd_grade INTEGER
    );
    CREATE TABLE grade (cd_grade INTEGER PRIMARY KEY, cd_serie_ensino INTEGER);
    CREATE TABLE serie_ensino (
        cd_serie_ensino INTEGER PRIMARY KEY, sg_resumida_serie TEXT,
        cd_etapa_ensino INTEGER
    );
    CREATE TABLE etapa_ensino (cd_etapa_ensino INTEGER PRIMARY KEY);
    CREATE TABLE componente_curricular (
        cd_componente_curricular INTEGER PRIMARY KEY,
        dc_componente_curricular TEXT, dt_cancelamento TEXT
    );
    CREATE TABLE cargo (cd_cargo INTEGER PRIMARY KEY);
    CREATE TABLE v_cadastro_unidade_educacao (
        cd_unidade_educacao TEXT PRIMARY KEY,
        cd_unidade_administrativa_referencia TEXT,
        nm_unidade_educacao TEXT, nm_exibicao_unidade TEXT,
        tp_unidade_educacao INTEGER
    );
    CREATE TABLE unidade_administrativa (
        cd_unidade_administrativa TEXT PRIMARY KEY,
        tp_unidade_administrativa INTEGER
    );
    CREATE TABLE tipo_unidade_educacao (
        tp_unidade_educacao INTEGER PRIMARY KEY
    );
    CREATE TABLE escola (cd_escola TEXT PRIMARY KEY, tp_escola INTEGER);
    CREATE TABLE tipo_escola (tp_escola INTEGER PRIMARY KEY);
    CREATE TABLE tipo_turno (cd_tipo_turno INTEGER PRIMARY KEY);
    CREATE TABLE duracao_tipo_turno (
        cd_tipo_turno INTEGER, cd_duracao INTEGER, qt_hora_duracao INTEGER
    );

    INSERT INTO v_cargo_base_cotic VALUES (10, 1, 999), (20, 2, 3239);
    INSERT INTO v_servidor_cotic VALUES (1, '0000123'), (2, '0000456');
    INSERT INTO cargo VALUES (999), (3239);
    INSERT INTO turma_escola VALUES
        (500, '7A', 'UE', 2026, 3, '2026-07-10', '2026-12-18', 1, 1),
        (600, 'Programa', 'UE', 2026, 4, '2026-02-01', '2026-12-18', 1, 1),
        (700, '7B', 'UE', 2026, 1, '2026-07-10', '2026-12-18', 1, 1);
    INSERT INTO serie_turma_escola VALUES (500), (500);
    INSERT INTO serie_turma_grade VALUES (1, 500, 14, 101), (2, 700, 14, 101);
    INSERT INTO turma_escola_grade_programa VALUES (30, 600);
    INSERT INTO escola_grade VALUES (101, 51);
    INSERT INTO grade VALUES (51, 17);
    INSERT INTO serie_ensino VALUES (14, '6ª', 4), (17, '7ª', 7);
    INSERT INTO etapa_ensino VALUES (4), (7);
    INSERT INTO componente_curricular VALUES
        (41, '  MAT  ', NULL), (42, '  ANTIGO  ', '2026-02-01');
    INSERT INTO v_cadastro_unidade_educacao VALUES
        ('UE', 'DRE', 'Escola', 'UE', 1), ('DRE', NULL, 'Diretoria', 'DR', 2);
    INSERT INTO escola VALUES ('UE', 28);
    INSERT INTO unidade_administrativa VALUES ('DRE', 24);
    INSERT INTO tipo_unidade_educacao VALUES (2);
    INSERT INTO tipo_escola VALUES (28);

    INSERT INTO atribuicao_aula VALUES
        (1, 10, 'UE', 51, 41, 1, NULL, 2026, '2026-01-30', NULL, NULL, NULL),
        (2, 10, 'UE', 51, 41, 1, NULL, 2026, '2026-01-30', NULL, NULL, NULL),
        (3, 10, 'UE', 51, 41, 1, NULL, 2026, NULL, '2026-03-01', NULL, NULL),
        (4, 10, 'OUTRA', 51, 41, 1, NULL, 2026, NULL,
            '2026-03-01', NULL, NULL),
        (5, 20, 'UE', 51, 41, NULL, 30, 2026, NULL, '2026-03-01', NULL, NULL),
        (6, 10, 'UE', 51, 42, 1, NULL, 2026, NULL, NULL, NULL, NULL),
        (7, 10, 'UE', 51, 41, 1, NULL, 2025, NULL, '2025-03-01', NULL, NULL),
        (8, 10, 'UE', 51, 41, 1, NULL, 2026, NULL,
            '2026-02-01', NULL, '2026-03-01'),
        (9, 10, 'UE', 51, 41, 2, NULL, 2026, NULL, '2026-03-01', NULL, NULL),
        (10, 10, NULL, NULL, NULL, 1, NULL, 2026, NULL,
            '2026-03-01', NULL, NULL),
        (11, 10, 'UE', 51, 42, 1, NULL, 2026, NULL, '2026-03-01', NULL, NULL);
"""


class QueryAtribuicoesAulaTest(SimpleTestCase):
    """Valida a projeção unificada com um cadastro EOL em memória."""

    def test_unifica_sem_multiplicar_atribuicoes(self) -> None:
        """Exercita o SQL com vínculos, séries e critérios independentes."""
        sql = SQL_ATRIBUICOES_AULA.replace("%s", "?").replace(
            "DATEPART(MONTH,", "DATEPART('MONTH',"
        )
        with closing(sqlite3.connect(":memory:")) as banco:
            banco.row_factory = sqlite3.Row
            banco.create_function(
                "DATEPART", 2, lambda _, data: int(data[5:7]) if data else None
            )
            banco.executescript(_CADASTRO_EOL)
            resultado = banco.execute(sql, CARGOS_PROFESSOR).fetchall()
            self.assertEqual(
                resultado[0].keys(),
                [campo.name for campo in fields(AtribuicaoAulaIn)],
            )
            self.assertCountEqual(
                [linha["cd_atribuicao_aula"] for linha in resultado],
                range(1, 12),
            )
            por_id = {
                linha["cd_atribuicao_aula"]: linha for linha in resultado
            }

            for campo, ids in (
                ("cargo_professor", [5]),
                ("tem_etapa_atribuida", [1, 2, 3, 4, 6, 7, 8, 9, 10, 11]),
                ("tem_turma_atribuida", [1, 2, 6]),
                ("tem_turma_disponibilizada", [3]),
            ):
                self.assertCountEqual(
                    [
                        id_atribuicao
                        for id_atribuicao, linha in por_id.items()
                        if linha[campo]
                    ],
                    ids,
                    campo,
                )

            atribuicao = por_id[1]
            self.assertEqual(atribuicao["codigo_rf"], "0000123")
            self.assertEqual(
                atribuicao["dt_disponibilizacao_aulas"], "2026-12-18"
            )
            self.assertIsNone(atribuicao["dt_disponibilizacao_aulas_origem"])
            self.assertEqual(atribuicao["cd_etapa_ensino"], 4)
            self.assertEqual(atribuicao["ano_escolar"], "6ª")
            self.assertEqual(atribuicao["ano_serie_disponibilizada"], "7ª")
            self.assertEqual(atribuicao["codigo_etapa_ensino_grade"], 7)
            self.assertEqual(por_id[5]["cd_turma_escola"], 600)

            banco.execute("DELETE FROM unidade_administrativa")
            resultado = banco.execute(sql, CARGOS_PROFESSOR).fetchall()
            self.assertFalse(
                any(linha["tem_turma_disponibilizada"] for linha in resultado)
            )
            self.assertEqual(
                sum(linha["tem_turma_atribuida"] for linha in resultado), 3
            )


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
                (
                    2,
                    501,
                    200,
                    "000002",
                    "2020-01-01",
                    5,
                    99,
                    None,
                    None,
                    2,
                    20,
                ),
            ],
        )
