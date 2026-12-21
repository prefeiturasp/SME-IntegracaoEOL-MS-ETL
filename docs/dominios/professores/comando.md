# Comando `etl_professores`

Arquivo: `apps/professores/management/commands/etl_professores.py`

## Argumentos suportados

- `--continuar`
- `--anos-letivos ANO [ANO ...]` — processa apenas os anos letivos informados
  nas fases com recorte anual. Sem o argumento, faz carga completa.
- `--skip-audit-hash` (alias `--skip-salvar-dados-auditoria`) — pula a gravação dos
  hashes de auditoria por linha. Útil em recargas amplas em que a auditoria por
  linha não é necessária.

## Comportamento real

1. lê checkpoint se `--continuar`
2. decide `fase_inicial`
3. cria `id_execucao` via `RepositorioAuditoriaPostgres.iniciar_execucao`
4. executa `EtlProfessoresService.executar`
5. registra tabelas lidas e escritas
6. soma `total_alterado`
7. atualiza `token_parada`
8. atualiza checkpoint como `concluido`
9. em erro, salva checkpoint com `ultima_situacao="erro"` e repropaga exceção

## Estratégia de log

As tabelas em `_TABELAS_UPSERT` recebem `modo_escrita="upsert"`; as demais, `full_refresh`.

## Exemplo

```bash
python manage.py etl_professores
python manage.py etl_professores --continuar
python manage.py etl_professores --anos-letivos 2025 2026
```

## FuncionarioUnidadeEducacional

`funcionario_unidade_educacional` e carregada na fase final por
`popular_funcionarios`, usa
`upsert` incremental e registra leitura, escrita e checkpoint como as demais
tabelas incrementais do dominio.

## UsuarioEolServidor

`usuario_eol_servidor` é carregada na fase final por
`popular_usuarios_eol`, utilizando `full_refresh` em transação atômica.

A carga não é afetada pelo argumento `--anos-letivos`. As atribuições
de aula consideram o ano corrente da origem, definido por
`YEAR(GETDATE())`.

## Carga unificada de atribuições de aula

Aplique a migration `0036_atribuicao_aula_servidor` no `professores_db`.
Ela inicializa `cargo_professor` como verdadeiro para as atribuições já
carregadas. Coordene a implantação de `cargo_professor = TRUE` nas leituras
atuais do MS Professores antes de ativar a extração ampliada.

```bash
python manage.py migrate professores --database=professores_db
python manage.py etl_professores
```

Execute a primeira carga do histórico sem `--anos-letivos` e sem
`--continuar`. Para refazer um banco local que já recebeu a versão
anterior da `0036`, recrie o esquema antes de aplicar a versão atual e
execute a carga a partir do EOL. Nas cargas seguintes, `--anos-letivos`
limita o upsert aos anos informados. As consultas de leitura estão no
[Mapeamento ETL](mapeamento_etl.md).
