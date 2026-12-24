# SME-IntegracaoEOL-MS-ETL

O ETL extrai dados do EOL, atualiza as bases dos domínios pedagógicos e
registra o progresso das cargas para auditoria e retomada.

## Arquitetura geral

```{graphviz}
digraph G {
    rankdir=LR;
    node [shape=box, style="rounded"];

    EOL [label="EOL SQL Server"];
    APIEOL [label="API EOL PostgreSQL"];
    ETL [label="SME-IntegracaoEOL-MS-ETL"];
    INST [label="institucional_db"];
    PROF [label="professores_db"];
    ALU [label="alunos_db"];
    PED [label="pedagogico_db"];
    PROG [label="programas_db"];
    AUD [label="default / auditoria_db"];
    ROUTER [label="DominioRouter"];

    EOL -> ETL -> ROUTER;
    APIEOL -> ETL;
    ROUTER -> INST;
    ROUTER -> PROF;
    ROUTER -> ALU;
    ROUTER -> PED;
    ROUTER -> PROG;
    ETL -> AUD;
}
```

---

## O que o projeto implementa hoje

- múltiplos bancos por domínio via `DominioRouter`
- domínios `institucional`, `professores`, `alunos`, `pedagogico` e `programas` em bancos dedicados
- controle de execução, auditoria e conexões auxiliares em `default`
- checkpoint por domínio
- hash por linha para incremental
- execução via comando Django
- orquestração assíncrona via Celery task e comando de agendamento

---

## Navegação

```{toctree}
:maxdepth: 2

arquitetura/visao_geral
arquitetura/der
dominios/professores/index
dominios/institucional/index
dominios/programas/index
dominios/pedagogico/index
auditoria/index
```
