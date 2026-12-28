# Mapeamento ETL (Origem -> Destino)

Documenta os grupos de dados carregados para o domínio de professores e suas
dependencias conceituais.

## Fase 1 — sem dependências internas

| Grupo | Destino | Estratégia | Origem |
|---|---|---|---|
| Professores | `professor` | incremental | servidores |
| Cargos | `cargo` | completa | `cargo` |
| Cargos de concurso | `cargo_concurso` | completa | `tipo_concurso` + `cargo_concurso` |
| Pessoas | `pessoa` | incremental | `pessoa` com registro em `contrato_externo`, inclusive quando todos os contratos foram cancelados |

A consulta `SQL_CARGO_CONCURSO` une as tabelas pelo código do tipo de
concurso. Seleciona tipos com data de cancelamento e número de processo
preenchidos e vínculos com cargo sem data de fim. Persiste `codigo`,
`descricao`, `numero_processo` e `cargo` e preserva repetições da origem.

## Fase 2 — dependem da Fase 1

| Grupo | Destino | Estratégia | Origem |
|---|---|---|---|
| Cargos base | `cargo_base_servidor` | incremental | cargos dos servidores |
| Contratos externos | `contrato_externo` | incremental | `contrato_externo` + `pessoa` + `funcao_funcionario_externo` + `v_cadastro_unidade_educacao` + `escola` |

A query de contratos usa `INNER JOIN` pelo tipo de função e persiste
`cd_funcao_externo` como `codigo_funcao_externo`, além do tipo original.
Também usa `INNER JOIN` com `pessoa` por `cd_pessoa`, retornando apenas
contratos com pessoa correspondente na origem.
Também usa `INNER JOIN` com `v_cadastro_unidade_educacao` e `escola` para gravar
`codigo_tipo_ue` (`tp_unidade_educacao`) e `codigo_tipo_escola` (`tp_escola`).
Não filtra função, cancelamento ou desligamento durante a extração.
As descrições da função e do tipo de funcionário são obtidas por `LEFT JOIN`
com `funcao_externo` e `tipo_funcionario_externo`, respectivamente, e gravadas
em `dc_funcao_externo` e `dc_tipo_funcionario_externo`.

## Fase 3 — dependem da Fase 2

| Grupo | Destino | Estratégia | Origem |
|---|---|---|---|
| Lotacoes | `lotacao_servidor` | completa | lotacoes |
| Cargos sobrepostos | `cargo_sobreposto_servidor` | completa | cargos sobrepostos |
| Funcoes de atividade | `funcao_atividade_cargo_servidor` | completa | funcoes de atividade |
| Laudos | `laudo_medico` | completa | laudos |
| Atribuicoes de aula | `atribuicao_aula` | incremental | atribuicoes de aula |
| Atribuicoes externas | `atribuicao_externo` | incremental | atribuicoes externas |

## Fase 4 — consultas consolidadas

| Grupo | Destino | Estratégia | Origem |
|---|---|---|---|
| Funcionarios por unidade | `funcionario_unidade_educacional` | incremental | vinculos de servidor com unidade |
| Vinculos funcionais por funcionario | `funcionario_vinculo_funcional` | completa | vinculos funcionais ativos |
| Funcionarios para Conecta Formacao | `funcionario_conecta_formacao` | completa | vinculos funcionais e elegibilidade pedagogica |
| Perfis de sistema por funcionario | `funcionario_sistema_perfil` | incremental | perfis por login no CoreSSO |
| Turmas por abrangencia de unidade | `turma_atribuida_ue` | completa | turmas associadas ao vinculo de unidade |
| Componentes por abrangencia de unidade | `disciplina_turma_atribuida_ue` | completa | componentes disponiveis nas turmas abrangidas |
| Vínculos por nomeação | `servidor_vinculo` | completa | `v_servidor_cotic`, `v_cargo_base_cotic`, lotações, sobrepostos, funções e laudos |

## Vínculos por nomeação

`SQL_SERVIDOR_VINCULO` mantém uma linha por origem com `UNION ALL`.
A nomeação permanece disponível mesmo sem unidade ou aula. A consulta
preserva todas as lotações para distinguir um servidor sem lotação de um
servidor que tem apenas lotações encerradas. Inclui sobrepostos vigentes,
funções abertas ou encerradas desde 2014 e todos os laudos da nomeação.
Para funções, a consulta procura uma unidade de tipo 3 pelo código formado
pelos cinco primeiros caracteres da unidade de serviço seguidos de zero.
A verificação de existência preserva uma linha por função.

A consulta de aulas preserva a data original, a situação do componente e
os tipos de escola e unidade da atribuição. A escola da turma pode ser
diferente. A associação pelo identificador da nomeação ocorre na leitura
pelo MS Professores e dispensa dependências entre as duas cargas.

## Vínculos funcionais por funcionário

A tabela `funcionario_vinculo_funcional` consolida os vínculos funcionais
ativos do servidor para consultas por registro funcional. Ela reúne cargo base,
cargo sobreposto e função atividade em uma fonte única, preservando os dados de
unidade, DRE e tipo de vínculo necessários para responder contratos de cargos do
funcionário.

## Funcionários para Conecta Formação

A tabela `funcionario_conecta_formacao` consolida dados de vínculo funcional e
dados de elegibilidade pedagógica usados nas consultas do Conecta Formação.
Ela existe para permitir filtros por cargo, função, DRE, modalidade, ano,
componente e jornada sem recompor as relações funcionais e pedagógicas no
serviço de consumo.

## Dados desnormalizados na atribuição de aula

Cada atribuição carrega, junto de si, os dados de DRE, UE, tipo de turma,
modalidade, semestre e turno. Isso evita recompor a hierarquia DRE → UE → turma
ao responder a abrangência de turmas do funcionário. DRE e UE vêm do cadastro de
unidades do EOL — a DRE é a unidade administrativa de referência da UE.

Modalidade, código de modalidade e semestre são **derivados** da etapa de ensino
e do tipo de turma da turma atribuída:

| Campo | Regra de domínio |
| :--- | :--- |
| `modalidade` / `codigo_modalidade` | classifica a turma em Fundamental, Médio ou EJA a partir da etapa de ensino e do tipo de turma |
| `semestre` | turmas de EJA recebem 1º ou 2º semestre conforme o mês de início; as demais não têm semestre |

## Professores por escola e ano

A visão de professores por escola e ano materializa as atribuições associadas
às turmas da unidade educacional. Ela existe para responder consultas de
professores da escola sem recompor, em tempo de resposta, as relações entre
turma, grade, componente, cargo e servidor.

Quando há mais de uma atribuição ativa para a mesma turma e componente, a
origem legada não define um desempate completo entre os servidores
concorrentes. Nesses casos, o resultado pode depender do plano de execução ou
de valores previamente armazenados em cache. A carga deve manter uma escolha
estável para que o microsserviço entregue respostas previsíveis, ainda que
casos de empate possam divergir da escolha observada em uma execução específica
do legado.

## Etapas e turmas por servidor

`SQL_ATRIBUICOES_AULA` carrega os vínculos por ID de atribuição. Os três
indicadores podem ser combinados e usam o RF da origem, inclusive para
cargos ausentes em `cargo_base_servidor`. Para reproduzir o recorte das
leituras atuais de professores, use `cargo_professor = TRUE`.

### Etapas atribuídas

A série da atribuição define a etapa. O indicador exige RF, ano e etapa
existente e pode ser verdadeiro mesmo sem turma elegível.

```sql
SELECT DISTINCT codigo_rf, ano_atribuicao, codigo_etapa_ensino
FROM atribuicao_aula
WHERE tem_etapa_atribuida;
```

### Turmas atribuídas

O indicador exige vínculo pela grade, série da grade, escola e ano letivo,
componente existente, turma de tipo `1` ou `3` e datas originais de
cancelamento e disponibilização nulas. Nesse recorte, o fim da atribuição
recebe o fim da turma. As duas colunas de data e hora preservam os horários
da origem.

```sql
SELECT codigo_turma_escola AS codigo_turma,
       descricao_turma_escola AS nome_turma,
       ano_atribuicao AS ano_letivo,
       data_inicio_atribuicao,
       data_fim_turma AS data_fim_atribuicao,
       data_fim_turma,
       ano_atribuicao,
       btrim(codigo_rf) AS codigo_rf,
       codigo_componente_curricular AS codigo_disciplina
FROM atribuicao_aula
WHERE tem_turma_atribuida;
```

### Turmas disponibilizadas

O indicador exige atribuição e componente ativos, cargo cadastrado, escola
e DRE elegíveis, etapa permitida e o mesmo vínculo pela grade. A carga grava
`ano_serie_disponibilizada` e `codigo_etapa_ensino_grade` a partir da série
da grade. O MS Professores filtra pelo indicador. O ORM calcula modalidade,
código de modalidade e semestre no PostgreSQL a partir da etapa, dos tipos
de escola e turma e do início da turma, com `DISTINCT` sobre os campos de
saída.

## Filtro incremental por ano letivo

A carga das atribuições (SME e externas) pode ser restrita aos anos letivos
informados. A extração sem filtro percorre todo o histórico da origem.
O upsert registra alterações das linhas lidas e conserva as demais linhas
do destino, inclusive em caso de exclusão física na origem.
Ver [Comando](comando.md).

## Observações

- Domínios externos (DRE, TipoEscola, ComponenteCurricular, Cargo, etc.) **não são carregados**
  como tabelas próprias; apenas seus IDs são armazenados nos campos `codigo_*` dos modelos acima.
  **Exceção:** a atribuição de aula desnormaliza nome/abreviação de DRE e nome da UE
  (ver seção acima), para servir a abrangência de turmas sem recompor a hierarquia.
- Cargas incrementais atualizam registros identificaveis sem recompor todo o
  historico.
- Cargas completas recriam conjuntos consolidados quando o dado de origem nao
  oferece uma chave natural estavel para controle linha a linha.
