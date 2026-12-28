"""Testes de retomada, reserva de fila e entrega da tarefa."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import MagicMock, patch
from uuid import uuid4

from celery.exceptions import Ignore
from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from apps.controle_auditoria.libs.controle_tarefas import (
    MAX_RETRIES,
    EntregaObsoletaError,
    reservar_retomada,
)
from apps.controle_auditoria.libs.repositorio_auditoria import (
    RepositorioAuditoriaPostgres,
)
from apps.controle_auditoria.libs.tasks import executar_dominio_task
from apps.controle_auditoria.models import EtlExecucao

_PUBLICAR = (
    "apps.controle_auditoria.api.views.executar_dominio_task.apply_async"
)
_CHAVE = {"HTTP_X_API_KEY": "teste-local"}


def _falha(
    dominio: str = "professores", retries: int = MAX_RETRIES
) -> EtlExecucao:
    """Registra a última tentativa com erro.

    Args:
        dominio: Domínio testado.
        retries: Quantidade de retries realizados.

    Returns:
        Execução auditada.
    """
    falha: EtlExecucao = EtlExecucao.objects.create(
        dominio=dominio,
        id_execucao=uuid4(),
        iniciado_em=timezone.now(),
        situacao="erro",
        parametros={
            "disparo": {
                "celery_task_id": str(uuid4()),
                "celery_retries": retries,
            },
            "execucao": (
                {"anos_letivos": [2026]} if dominio == "professores" else {}
            ),
        },
    )
    return falha


@override_settings(API_KEY="teste-local")
class RetomadaManualTest(TestCase):
    """Valida a elegibilidade da retomada manual no painel e na API."""

    def setUp(self) -> None:
        """Prepara o card de uma tarefa com retries esgotados."""
        self.falha = _falha()
        self.url = f"/api/v1/execucoes/{self.falha.id_execucao}/retomar/"

    @patch(_PUBLICAR)
    def test_card_retoma_apenas_a_execucao_selecionada(
        self, publicar: MagicMock
    ) -> None:
        """Reutiliza os filtros e protege a ação contra cliques repetidos."""
        _falha("institucional")
        publicar.return_value.id = "nova-task"
        painel = self.client.get("/dashboard/")
        self.assertContains(painel, self.url)
        self.assertContains(
            painel,
            "<output>Tentativas automáticas esgotadas</output>",
            count=2,
            html=True,
        )
        self.assertNotContains(painel, "teste-local")
        self.assertEqual(self.client.post(self.url).status_code, 403)
        resposta = self.client.post(self.url, **_CHAVE)
        self.assertEqual(resposta.status_code, 202)
        self.assertEqual(resposta.json(), {"task_id": "nova-task"})
        parametros = publicar.call_args.kwargs["kwargs"]
        self.assertTrue(parametros["continuar"])
        self.assertEqual(parametros["dominio"], "professores")
        self.assertEqual(parametros["anos_letivos"], [2026])
        self.assertEqual(self.client.post(self.url, **_CHAVE).status_code, 409)
        publicar.assert_called_once()
        painel = self.client.get("/dashboard/")
        self.assertNotContains(painel, self.url)
        self.assertContains(
            painel,
            '<output class="resume-action">Retomada na fila</output>',
            html=True,
        )

    @patch(_PUBLICAR)
    def test_recusa_retry_pendente_ou_falha_anterior(
        self, publicar: MagicMock
    ) -> None:
        """Oculta a ação e recusa requisições desatualizadas."""
        anterior = _falha(retries=MAX_RETRIES - 1)
        self.assertNotContains(self.client.get("/dashboard/"), "data-resume=")
        url = f"/api/v1/execucoes/{anterior.id_execucao}/retomar/"
        for alvo in (url, self.url):
            self.assertEqual(self.client.post(alvo, **_CHAVE).status_code, 409)
        anterior.situacao = "concluido"
        anterior.save()
        self.assertEqual(self.client.post(url, **_CHAVE).status_code, 409)
        self.assertEqual(
            self.client.post(
                f"/api/v1/execucoes/{uuid4()}/retomar/", **_CHAVE
            ).status_code,
            404,
        )
        publicar.assert_not_called()

    def test_sem_contador_nao_habilita_retomada(self) -> None:
        """Não presume que falhas antigas esgotaram os retries."""
        self.falha.parametros = {}
        self.falha.save()
        self.assertNotContains(self.client.get("/dashboard/"), "data-resume=")
        self.assertEqual(self.client.post(self.url, **_CHAVE).status_code, 409)

    @patch(_PUBLICAR)
    def test_falha_publicacao_libera_reserva(
        self, publicar: MagicMock
    ) -> None:
        """Permite nova solicitação depois de uma falha no broker."""
        publicar.side_effect = ConnectionError()
        self.assertEqual(self.client.post(self.url, **_CHAVE).status_code, 503)
        publicar.side_effect = None
        publicar.return_value.id = "nova"
        self.assertEqual(self.client.post(self.url, **_CHAVE).status_code, 202)

    @patch(_PUBLICAR)
    def test_recovery_reserva_antes_do_worker_iniciar(
        self, publicar: MagicMock
    ) -> None:
        """Uma falha oferece uma única publicação por vez."""
        self.falha.situacao = "interrompido"
        self.falha.save()
        publicar.return_value.id = "task"
        for esperado in [1, 0, 0, 0]:
            resposta = self.client.post("/api/v1/execucoes/retomar/", **_CHAVE)
            self.assertEqual(resposta.json()["total_reprocessado"], esperado)
        publicar.assert_called_once()

    @override_settings(
        CELERY_VISIBILITY_TIMEOUT=60, ETL_RESERVA_RETOMADA_SEGUNDOS=180
    )
    def test_prazo_de_reserva_independe_do_broker(self) -> None:
        """Bloqueia nova reserva até o prazo próprio da retomada."""
        raiz = str(self.falha.id_execucao)
        inicio = timezone.now()
        with patch(
            "apps.controle_auditoria.libs.controle_tarefas.timezone.now"
        ) as agora:
            agora.return_value = inicio
            self.assertEqual(
                reservar_retomada(self.falha, raiz, 3, "a"), (0, None)
            )
            agora.return_value = inicio + timedelta(seconds=61)
            self.assertEqual(
                reservar_retomada(self.falha, raiz, 3, "b"),
                (0, "retomada_enfileirada"),
            )
            agora.return_value = inicio + timedelta(seconds=180)
            self.assertEqual(
                reservar_retomada(self.falha, raiz, 3, "c"), (0, None)
            )

    def test_reserva_expirada_invalida_entrega_antiga(self) -> None:
        """Apenas a última reserva pode iniciar uma retomada."""
        raiz = str(self.falha.id_execucao)
        self.falha.parametros["retomada"] = {
            "task_id": "antiga",
            "expira_em": (timezone.now() - timedelta(seconds=1)).isoformat(),
        }
        self.falha.save()
        self.assertEqual(
            reservar_retomada(self.falha, raiz, 3, "nova"), (0, None)
        )
        repo = RepositorioAuditoriaPostgres()
        disparo = {
            "origem": "retomar",
            "execucao_erro": raiz,
            "celery_task_id": "antiga",
        }
        with self.assertRaises(EntregaObsoletaError):
            repo.iniciar_execucao("professores", {"disparo": disparo})
        disparo["celery_task_id"] = "nova"
        repo.iniciar_execucao("professores", {"disparo": disparo})

    @patch("apps.controle_auditoria.api.views.aplicacao_celery")
    def test_inspecao_parcial_preserva_execucao(
        self, celery: MagicMock
    ) -> None:
        """Preserva a carga quando um worker responde a apenas uma consulta."""
        self.falha.situacao = "em_execucao"
        self.falha.save()
        inspetor = celery.control.inspect.return_value
        inspetor.active.return_value = {"a": [], "b": []}
        inspetor.reserved.return_value = {"a": []}
        inspetor.scheduled.return_value = {"a": []}
        resposta = self.client.post(
            "/api/v1/execucoes/limpar-orfas/", **_CHAVE
        )
        self.assertEqual(resposta.status_code, 503)
        self.falha.refresh_from_db()
        self.assertEqual(self.falha.situacao, "em_execucao")

    def test_retries_da_mesma_task_contam_uma_retomada(self) -> None:
        """Separa o limite de retomadas dos retries internos do worker."""
        raiz = str(uuid4())
        for falha in [self.falha, _falha()]:
            falha.parametros["disparo"].update(
                origem="retomar", execucao_origem=raiz, celery_task_id="mesma"
            )
            falha.save()
        self.assertEqual(reservar_retomada(falha, raiz, 2, "nova"), (1, None))

    def test_retry_legitimo_e_reentrega(self) -> None:
        """Aceita o próximo retry uma vez e preserva a conclusão."""
        repo = RepositorioAuditoriaPostgres()
        parametros = self.falha.parametros
        parametros["disparo"]["celery_retries"] = 0
        self.falha.save()
        with self.assertRaises(EntregaObsoletaError):
            repo.iniciar_execucao("professores", parametros)
        parametros["disparo"]["celery_retries"] = 1
        ident = repo.iniciar_execucao("professores", parametros)
        repo.finalizar_execucao(ident, "concluido")
        parametros["disparo"]["celery_retries"] = 2
        with self.assertRaises(EntregaObsoletaError):
            repo.iniciar_execucao("professores", parametros)

    @patch(
        "apps.controle_auditoria.libs.tasks.call_command",
        side_effect=EntregaObsoletaError,
    )
    def test_descarta_sem_retry(self, comando: MagicMock) -> None:
        """Uma entrega descartada não deve originar mais retries."""
        with patch.object(executar_dominio_task, "retry") as retry:
            with self.assertRaises(Ignore):
                executar_dominio_task("professores")
            retry.assert_not_called()


class ConcorrenciaTest(TransactionTestCase):
    """Valida a disputa de dois processos pela mesma carga."""

    def test_apenas_uma_reserva_concorrente(self) -> None:
        """Serializa a reserva no banco compartilhado pelos processos."""
        falha = _falha()
        barreira = Barrier(2, timeout=10)

        def reservar(task_id: str) -> str | None:
            """Simula um pedido concorrente.

            Args:
                task_id: Identificador da publicação.

            Returns:
                Motivo da recusa ou None.
            """
            try:
                barreira.wait()
                motivo: str | None = reservar_retomada(
                    falha, str(falha.id_execucao), 3, task_id
                )[1]
                return motivo
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            motivos = list(pool.map(reservar, ("a", "b")))
        self.assertCountEqual(motivos, [None, "retomada_enfileirada"])
