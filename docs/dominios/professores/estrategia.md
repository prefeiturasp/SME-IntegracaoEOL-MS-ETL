# Estratégia por Tabela

## Carga incremental

O ETL calcula o hash dos campos atualizáveis e confere a chave de destino.
Grava registros novos, alterados ou ausentes na tabela de destino.
A auditoria por linha usa `EtlAuditoriaLinha`.

A estratégia se aplica a `professor`, `pessoa`, `cargo_base_servidor`,
`contrato_externo`, `atribuicao_aula`, `atribuicao_externo`,
`funcionario_unidade_educacional` e `funcionario_sistema_perfil`.

## Recarga completa

A recarga completa remove os registros de destino e insere os lotes lidos
na origem. A [ordem de carga](ordem_carga.md) agrupa as tabelas por fase.

Para `servidor_vinculo`, o worker prepara os lotes em arquivo temporário
antes de abrir a transação de substituição no PostgreSQL. O volume temporário
do worker deve comportar a extração completa em JSON. O arquivo é descartado
ao fim da operação. Uma falha de leitura ou de gravação
preserva o conteúdo da última carga concluída. A retomada começa no
primeiro lote dessa tabela. A gravação de `atribuicao_aula` é independente.

## Professores por escola e ano

Sem filtro anual, a carga substitui o conteúdo de `professor_escola_ano`.
Com filtro, substitui apenas os anos solicitados e processa as escolas
separadamente.

## Organização dos serviços

Os módulos ficam em `apps/professores/services/`.

| Módulo | Responsabilidade |
|---|---|
| `etl_professores_service.py` | Coordena as fases e executa as cargas de cada tabela. |
| `fases.py` | Define as consultas, os modelos, a ordem e a estratégia de escrita. |
| `conversores.py` | Converte as linhas da origem para o formato de destino. |
| `persistencia.py` | Grava lotes e mantém os hashes de controle. |
| `execucao.py` | Acompanha as tabelas e os lotes durante a execução e a retomada. |
