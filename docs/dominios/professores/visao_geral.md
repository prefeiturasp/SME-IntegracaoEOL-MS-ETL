# Visão Geral do Domínio Professores

## Objetivo

Popular `professores_db` com dados do domínio de professores, mantendo o banco autossuficiente
e sem dependências de runtime com outros domínios.

## Princípio de separação de domínios

O domínio professores **não replica** tabelas de outros domínios (DRE, Escola, Componente, Cargo, etc.).
Referências externas são armazenadas somente como IDs (`IntegerField` / `CharField`).
Descrições e nomes são resolvidos em tempo de resposta pelo **Transition Gateway**.

> **Regra prática:** um campo `dc_` (descrição) só é persistido se aparecer em cláusula `WHERE`
> de alguma query deste domínio. Caso contrário, não é armazenado.

## Orquestração

A carga é organizada por fases para preservar a ordem natural entre servidores,
vínculos, atribuições e consultas consolidadas.

## Fases implementadas

### Fase 1 — sem dependências internas
- `Professor` — servidores com cargo de professor
- `Cargo` — catálogo de cargos do EOL
- `CargoConcurso` — vínculos entre tipos de concurso e cargos
- `Pessoa` — pessoas físicas (externos ativos)

### Fase 2 — dependem da Fase 1
- `CargoBaseServidor` — cargo base do Professor (código cargo como ID)
- `ContratoExterno` — contrato da Pessoa com `codigo_tipo_funcao` e
  `codigo_funcao_externo`, além das descrições da função e do tipo de funcionário.

### Fase 3 — dependem da Fase 2
- `LotacaoServidor` — lotação do CargoBaseServidor
- `CargoSobrepostoServidor` — cargo sobreposto do CargoBaseServidor (código cargo como ID)
- `FuncaoAtividadeCargoServidor` — função de atividade do CargoBaseServidor
- `LaudoMedico` — laudo impedindo atribuição do CargoBaseServidor
- `AtribuicaoAula` — atribuição de aulas ao CargoBaseServidor
- `AtribuicaoExterno` — atribuição de aulas ao ContratoExterno

### Fase 4 — dependem das Fases 1–3
- `FuncionarioUnidadeEducacional` — consulta consolidada por unidade educacional
- `TurmaAtribuidaUe` — turmas sob abrangência de unidade
- `DisciplinaTurmaAtribuidaUe` — componentes das turmas sob abrangência de unidade
- `UsuarioEolServidor` — dados pessoais e funcionais dos servidores, 
incluindo cargos base, cargos sobrepostos, funções de atividade e laudos.

## Fluxo

```{graphviz}
digraph G {
    rankdir=TB;
    node [shape=box, style="rounded"];

    F1 [label="Fase 1\nProfessor / Cargo / CargoConcurso / Pessoa"];
    F2 [label="Fase 2\nCargoBase / Contrato"];
    F3 [label="Fase 3\nVinculos / Atribuicoes"];
    F4 [label="Fase 4\nConsultas consolidadas"];

    F1 -> F2 -> F3 -> F4;
}
```
