# Mapeamento ETL (Origem -> Destino)

Documenta os grupos de dados carregados para o domínio de professores e suas
dependencias conceituais.

## Fase 1 — sem dependências internas

| Grupo | Destino | Estratégia | Origem |
|---|---|---|---|
| Professores | `professor` | incremental | servidores |
| Cargos | `cargo` | completa | `cargo` |
| Cargos de concurso | `cargo_concurso` | completa | `tipo_concurso` + `cargo_concurso` |
| Pessoas | `pessoa` | incremental | pessoas |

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
`codigo_tipo_ue` (`tp_unidade_educacao`) e `codigo_tipo_escola` (`tp_escola`);
Não filtra função, cancelamento ou desligamento durante a extração.
As descrições da função e do tipo de funcionário são obtidas por `LEFT JOIN`
com `funcao_externo` e `tipo_funcionario_externo`, respectivamente, e gravadas
em `dc_funcao_externo` e `dc_tipo_funcionario_externo`. Requer também a migration
`0032_contrato_externo_descricoes` antes da recarga.
Antes da recarga, aplicar a migration `0031_contrato_externo_codigo_funcao_externo`
no banco `professores_db`. Registros anteriores ficam com a função nula até
serem atualizados pela carga.

## Fase 3 — dependem da Fase 2

| Grupo | Destino | Estratégia | Origem |
|---|---|---|---|
| Lotacoes | `lotacao_servidor` | completa | lotacoes |
| Cargos sobrepostos | `cargo_sobreposto_servidor` | completa | cargos sobrepostos |
| Funcoes de atividade | `funcao_atividade_cargo_servidor` | completa | funcoes de atividade |
| Laudos | `laudo_medico` | completa | laudos |
| Atribuicoes de aula | `atribuicao_aula` | incremental | atribuicoes de aula |
| Atribuicoes externas | `atribuicao_externo` | incremental | atribuicoes externas |

## Fase 4 — dependem das Fases 1–3

| Grupo | Destino | Estratégia | Origem |
|---|---|---|---|
| Funcionarios por unidade | `funcionario_unidade_educacional` | incremental | vinculos de servidor com unidade |
| Vinculos funcionais por funcionario | `funcionario_vinculo_funcional` | completa | vinculos funcionais ativos |
| Funcionarios para Conecta Formacao | `funcionario_conecta_formacao` | completa | vinculos funcionais e elegibilidade pedagogica |
| Perfis de sistema por funcionario | `funcionario_sistema_perfil` | incremental | perfis por login no CoreSSO |
| Turmas por abrangencia de unidade | `turma_atribuida_ue` | completa | turmas associadas ao vinculo de unidade |
| Componentes por abrangencia de unidade | `disciplina_turma_atribuida_ue` | completa | componentes disponiveis nas turmas abrangidas |
| Usuários EOL por servidor | `usuario_eol_servidor` | completa | `v_servidor_cotic` + vínculos funcionais, atribuições e laudos |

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

## Usuários EOL por servidor

A tabela `usuario_eol_servidor` consolida os dados pessoais e funcionais
dos servidores para consultas por código do servidor.

A consulta `SQL_USUARIOS_EOL` reúne informações das seguintes fontes:

- `v_servidor_cotic`
- `v_cargo_base_cotic`
- `lotacao_servidor`
- `cargo_sobreposto_servidor`
- `funcao_atividade_cargo_servidor`
- `v_cadastro_unidade_educacao`
- `escola`
- `atribuicao_aula`
- `laudo_medico`

A extração preserva os critérios de vigência dos vínculos funcionais,
os cargos base sem término de nomeação e sem cancelamento, as
atribuições não canceladas do ano corrente e o último laudo por cargo
sem publicação de cessação.

A data de atribuição considera a atribuição de aula e, na sua ausência,
a data de início da lotação ou de designação da função de atividade.

Os dados são disponibilizados no `professores_db` para consumo pelo
MS Professores.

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
