"""Coordenação das entregas do Celery e retomadas por domínio."""

from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.controle_auditoria.models import EtlExecucao

MAX_RETRIES = 5
_ORIGENS = ("recovery", "retomar", "reprocessar-erros", "retomar-manual")
_ATIVAS = ("em_execucao", "em_andamento")


class EntregaObsoletaError(Exception):
    """A mensagem já foi processada ou perdeu a validade."""


def _bloquear_dominio(dominio: str) -> None:
    """Serializa decisões sobre o domínio até o fim da transação.

    Args:
        dominio: Domínio de processamento.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            [f"etl:dominio:{dominio}"],
        )


def _ultima(dominio: str) -> EtlExecucao | None:
    """Obtém a execução mais recente do domínio.

    Args:
        dominio: Domínio de processamento.

    Returns:
        Última execução ou None se não houver registros.
    """
    ultima: EtlExecucao | None = (
        EtlExecucao.objects.filter(dominio=dominio)
        .order_by("-iniciado_em", "-pk")
        .first()
    )
    return ultima


def _tentativas(raiz: str) -> int:
    """Conta retomadas distintas, incluindo registros antigos sem task ID.

    Args:
        raiz: Identificador da execução de origem.

    Returns:
        Quantidade de tarefas de recuperação iniciadas.
    """
    registros = EtlExecucao.objects.filter(
        parametros__disparo__origem__in=_ORIGENS,
        parametros__disparo__execucao_origem=raiz,
    ).values_list("id_execucao", "parametros__disparo__celery_task_id")
    return len({tarefa or str(ident) for ident, tarefa in registros})


def _reserva_vigente(reserva: dict[str, str]) -> bool:
    """Verifica o prazo de uma publicação pendente.

    Args:
        reserva: Identificação e validade da tarefa.

    Returns:
        True enquanto a publicação estiver reservada.
    """
    limite = parse_datetime(reserva.get("expira_em", ""))
    return limite is not None and limite > timezone.now()


def retomada_pendente(execucao: EtlExecucao) -> bool:
    """Verifica se uma nova entrega já foi solicitada.

    Args:
        execucao: Execução de origem.

    Returns:
        True enquanto a reserva estiver válida.
    """
    if not isinstance(execucao.parametros, dict):
        return False
    reserva = execucao.parametros.get("retomada")
    return isinstance(reserva, dict) and _reserva_vigente(reserva)


def retries_esgotados(execucao: EtlExecucao) -> bool:
    """Identifica falhas que atingiram o limite de retries do worker.

    Args:
        execucao: Execução auditada.

    Returns:
        True para falha na última tentativa do Celery.
    """
    if not isinstance(execucao.parametros, dict):
        return False
    disparo = execucao.parametros.get("disparo")
    if not isinstance(disparo, dict):
        return False
    retries = disparo.get("celery_retries")
    return (
        execucao.situacao == "erro"
        and isinstance(retries, int)
        and retries >= MAX_RETRIES
    )


@transaction.atomic
def reservar_retomada(
    execucao: EtlExecucao, raiz: str, limite: int | None, task_id: str
) -> tuple[int, str | None]:
    """Reserva a publicação para a última falha do domínio.

    Args:
        execucao: Falha selecionada pelo recovery.
        raiz: Identificador da execução original.
        limite: Número máximo de retomadas.
        task_id: Identificador proposto para a nova mensagem.

    Returns:
        Total de tentativas anteriores e eventual motivo da recusa.
    """
    _bloquear_dominio(execucao.dominio)
    atual = EtlExecucao.objects.select_for_update().get(pk=execucao.pk)
    if atual.situacao != execucao.situacao or _ultima(atual.dominio) != atual:
        return 0, "execucao_desatualizada"
    if EtlExecucao.objects.filter(
        dominio=atual.dominio, situacao__in=_ATIVAS
    ).exists():
        return 0, "dominio_em_execucao"
    if limite is None and not retries_esgotados(atual):
        return 0, "retries_pendentes"
    if retomada_pendente(atual):
        return 0, "retomada_enfileirada"
    total = _tentativas(raiz)
    if limite is not None and total >= limite:
        return total, "limite_tentativas"
    prazo = timedelta(seconds=settings.ETL_RESERVA_RETOMADA_SEGUNDOS)
    atual.parametros["retomada"] = {
        "task_id": task_id,
        "expira_em": (timezone.now() + prazo).isoformat(),
    }
    atual.save(update_fields=["parametros"])
    return total, None


@transaction.atomic
def liberar_reserva(execucao: EtlExecucao, task_id: str) -> None:
    """Libera a reserva da publicação que falhou.

    Args:
        execucao: Execução que originou a retomada.
        task_id: Identificador da mensagem cuja publicação falhou.
    """
    atual = EtlExecucao.objects.select_for_update().get(pk=execucao.pk)
    if atual.parametros.get("retomada", {}).get("task_id") == task_id:
        del atual.parametros["retomada"]
        atual.save(update_fields=["parametros"])


def _validar_retomada(
    ultima: EtlExecucao | None, disparo: dict[str, Any]
) -> None:
    """Confere se a falha ainda admite a retomada recebida.

    Args:
        ultima: Execução mais recente do domínio.
        disparo: Metadados do disparo.

    Raises:
        EntregaObsoletaError: Se outra execução substituiu a falha.
    """
    if not ultima or ultima.situacao not in ("erro", "interrompido"):
        raise EntregaObsoletaError("Falha já resolvida.")
    if str(ultima.id_execucao) != disparo.get("execucao_erro"):
        raise EntregaObsoletaError("Retomada de uma falha anterior.")
    reserva = ultima.parametros.get("retomada", {})
    if reserva and reserva.get("task_id") != disparo["celery_task_id"]:
        raise EntregaObsoletaError("Reserva substituída.")


def validar_entrega(dominio: str, disparo: dict[str, Any]) -> None:
    """Valida a mensagem na transação que cria a execução.

    Args:
        dominio: Domínio de processamento.
        disparo: Identificação da tarefa e da tentativa.

    Raises:
        EntregaObsoletaError: Para reentregas e retomadas ultrapassadas.
    """
    task_id = disparo.get("celery_task_id")
    if not task_id:
        return
    _bloquear_dominio(dominio)
    historico = EtlExecucao.objects.filter(
        dominio=dominio, parametros__disparo__celery_task_id=task_id
    )
    if historico.exclude(situacao="erro").exists():
        raise EntregaObsoletaError("Tarefa já processada.")
    anterior = historico.order_by("-iniciado_em", "-pk").first()
    if anterior:
        retry = anterior.parametros["disparo"].get("celery_retries", 0)
        if (
            disparo.get("celery_retries", 0) <= retry
            or _ultima(dominio) != anterior
        ):
            raise EntregaObsoletaError("Tentativa já processada ou superada.")
    elif disparo.get("origem") in _ORIGENS:
        _validar_retomada(_ultima(dominio), disparo)
