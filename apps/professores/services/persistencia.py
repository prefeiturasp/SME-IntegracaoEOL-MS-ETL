"""Recarga de tabelas e gravação incremental por lote."""

import hashlib
import json
import os
from collections.abc import Iterator
from datetime import datetime
from tempfile import TemporaryFile
from typing import Any

from django.db import transaction
from django.db.models import Q

from apps.controle_auditoria.models import EtlAuditoriaLinha


def _substituir_vinculos(
    model_class: Any,
    lotes: Iterator[list[Any]],
) -> int:
    """Prepara os lotes antes de substituir os vínculos em uma transação.

    Args:
        model_class: Modelo dos vínculos de servidor.
        lotes: Lotes convertidos da origem.

    Returns:
        Quantidade de vínculos gravados.
    """
    campos = [
        f.attname
        for f in model_class._meta.concrete_fields
        if not f.primary_key
    ]
    with TemporaryFile(mode="w+t", encoding="utf-8") as arquivo:
        for lote in lotes:
            linhas = [
                [getattr(obj, campo) for campo in campos] for obj in lote
            ]
            arquivo.write(
                json.dumps(
                    linhas,
                    default=datetime.isoformat,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            )
            arquivo.write("\n")

        arquivo.seek(0)
        preparados = (
            [
                model_class(**dict(zip(campos, linha, strict=True)))
                for linha in json.loads(bloco)
            ]
            for bloco in arquivo
        )
        with transaction.atomic(using="professores_db"):
            return _full_refresh_por_lote(model_class, preparados)


def _full_refresh_por_lote(
    model_class: Any,
    lotes: Iterator[list[Any]],
) -> int:
    """Recarrega a tabela destino removendo tudo e inserindo por lote.

    Args:
        model_class: Modelo da tabela de destino.
        lotes: Lotes de objetos para inserção.

    Returns:
        Quantidade de registros gravados.
    """
    model_class.objects.using("professores_db").all().delete()
    total = 0
    for objs in lotes:
        if objs:
            criados = model_class.objects.using("professores_db").bulk_create(
                objs, batch_size=500
            )
            total += len(criados)
    return total


def _full_refresh(model_class: Any, objs: list[Any]) -> int:
    """Recarrega a tabela destino a partir de uma lista de objetos.

    Args:
        model_class: Modelo da tabela de destino.
        objs: Objetos a gravar no destino.

    Returns:
        Quantidade de registros gravados.
    """
    return _full_refresh_por_lote(model_class, iter([objs]))


_HASH_LOOKUP_BATCH = 1000


def _calcular_hash(campos: dict[str, Any]) -> str:
    """Calcula o SHA-256 dos campos para controle incremental de mudança.

    Args:
        campos: Valores usados no cálculo do hash.

    Returns:
        Resumo hexadecimal dos campos ordenados.
    """
    conteudo = "|".join(f"{k}={v!r}" for k, v in sorted(campos.items()))
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()


def _reinsere_se_ausente(
    model_class: Any,
    unique_fields: list[str],
    chaves: list[tuple[Any, ...]],
    map_linha: dict[tuple[Any, ...], tuple[str, str, dict[str, Any]]],
    objs: list[Any],
    hashes: dict[str, str],
) -> None:
    """Recupera registros ausentes com hash já conhecido.

    Args:
        model_class: Modelo da tabela de destino.
        unique_fields: Campos que identificam um registro.
        chaves: Chaves a conferir no destino.
        map_linha: Dados de origem indexados pela chave do registro.
        objs: Objetos a gravar no destino.
        hashes: Hashes a atualizar por identificador.
    """
    if not chaves:
        return
    existentes: set[tuple[Any, ...]] = set()
    for i in range(0, len(chaves), _HASH_LOOKUP_BATCH):
        lote = chaves[i : i + _HASH_LOOKUP_BATCH]
        if len(unique_fields) == 1:
            campo = unique_fields[0]
            existentes.update(
                (valor,)
                for valor in model_class.objects.using("professores_db")
                .filter(**{f"{campo}__in": [chave[0] for chave in lote]})
                .values_list(campo, flat=True)
            )
            continue

        filtro = Q()
        for chave in lote:
            filtro |= Q(**dict(zip(unique_fields, chave, strict=True)))
        existentes.update(
            tuple(valores)
            for valores in model_class.objects.using("professores_db")
            .filter(filtro)
            .values_list(*unique_fields)
        )
    for chave, (id_dest, novo_h, row_dict) in map_linha.items():
        if chave not in existentes:
            objs.append(model_class(**row_dict))
            hashes[id_dest] = novo_h


def _linhas_com_hash(
    tabela: str,
    rows: list[dict[str, Any]],
    campos_unique: list[str],
    campos_hash: list[str],
) -> list[tuple[str, str, dict[str, Any]]]:
    """Monta linhas com identificador e hash de controle.

    Args:
        tabela: Nome da tabela processada.
        rows: Registros recebidos para carga.
        campos_unique: Campos usados para identificar o registro.
        campos_hash: Campos usados no controle de mudança.

    Returns:
        Linhas com identificador, hash e dados originais.
    """
    linhas: list[tuple[str, str, dict[str, Any]]] = []
    for row_dict in rows:
        chave = tuple(row_dict[campo] for campo in campos_unique)
        chave_serializada = tuple(str(valor) for valor in chave)
        id_destino = f"{tabela}:{'|'.join(chave_serializada)}"
        valores_hash = {k: row_dict.get(k) for k in campos_hash}
        linhas.append((id_destino, _calcular_hash(valores_hash), row_dict))
    return linhas


def _buscar_hashes_existentes(ids_destino: list[str]) -> dict[str, str]:
    """Retorna hashes existentes para os registros informados.

    Args:
        ids_destino: Identificadores dos registros.

    Returns:
        Hashes encontrados por identificador.
    """
    if os.getenv("ETL_SKIP_AUDIT_HASH") == "1":
        return {}

    hashes_existentes: dict[str, str] = {}
    for i in range(0, len(ids_destino), _HASH_LOOKUP_BATCH):
        lote = ids_destino[i : i + _HASH_LOOKUP_BATCH]
        hashes_existentes.update(
            EtlAuditoriaLinha.objects.filter(id_destino__in=lote).values_list(
                "id_destino", "hash_controle"
            )
        )
    return hashes_existentes


def _deduplicar_objetos(
    objs: list[Any],
    campos_unique: list[str],
) -> list[Any]:
    """Remove objetos repetidos pela chave da carga.

    Args:
        objs: Objetos preparados para gravação.
        campos_unique: Campos usados para identificar o objeto.

    Returns:
        Objetos sem repetição pela chave informada.
    """
    vistos: set[tuple[Any, ...]] = set()
    deduplicados: list[Any] = []
    for obj in objs:
        chave = tuple(getattr(obj, campo) for campo in campos_unique)
        if chave in vistos:
            continue
        vistos.add(chave)
        deduplicados.append(obj)
    return deduplicados


def _upsert_incremental(
    model_class: Any,
    tabela: str,
    rows: list[dict[str, Any]],
    update_fields: list[str],
    unique_fields: list[str] | None = None,
) -> int:
    """Grava os registros novos, ausentes ou alterados.

    Args:
        model_class: Modelo da tabela de destino.
        tabela: Nome da tabela de destino.
        rows: Registros recebidos da origem.
        update_fields: Campos atualizados em caso de conflito.
        unique_fields: Campos que identificam um registro.

    Returns:
        Quantidade de registros gravados.
    """
    if not rows:
        return 0

    pk_name: str = model_class._meta.pk.name
    campos_unique = unique_fields or [pk_name]
    campos_update = [
        campo
        for campo in update_fields
        if campo not in campos_unique and campo != pk_name
    ]
    campos_hash = list(dict.fromkeys([*campos_unique, *update_fields]))

    linhas = _linhas_com_hash(tabela, rows, campos_unique, campos_hash)
    ids_destino = [item[0] for item in linhas]
    hashes_existentes = _buscar_hashes_existentes(ids_destino)

    objs_para_salvar: list[Any] = []
    novos_hashes: dict[str, str] = {}
    chaves_hash_inalterado: list[tuple[Any, ...]] = []
    map_chave_para_linha: dict[
        tuple[Any, ...], tuple[str, str, dict[str, Any]]
    ] = {}
    for id_destino, novo_hash, row_dict in linhas:
        chave = tuple(row_dict[campo] for campo in campos_unique)
        if hashes_existentes.get(id_destino) != novo_hash:
            objs_para_salvar.append(model_class(**row_dict))
            novos_hashes[id_destino] = novo_hash
        else:
            chaves_hash_inalterado.append(chave)
            map_chave_para_linha[chave] = (id_destino, novo_hash, row_dict)

    _reinsere_se_ausente(
        model_class,
        campos_unique,
        chaves_hash_inalterado,
        map_chave_para_linha,
        objs_para_salvar,
        novos_hashes,
    )

    if not objs_para_salvar:
        return 0

    objs_para_salvar = _deduplicar_objetos(objs_para_salvar, campos_unique)

    model_class.objects.using("professores_db").bulk_create(
        objs_para_salvar,
        update_conflicts=True,
        unique_fields=campos_unique,
        update_fields=campos_update,
        batch_size=500,
    )

    hash_objs = [
        EtlAuditoriaLinha(id_destino=id_d, hash_controle=h)
        for id_d, h in novos_hashes.items()
    ]
    if os.getenv("ETL_SKIP_AUDIT_HASH") == "1":
        return len(objs_para_salvar)

    EtlAuditoriaLinha.objects.bulk_create(
        hash_objs,
        update_conflicts=True,
        unique_fields=["id_destino"],
        update_fields=["hash_controle"],
        batch_size=500,
    )

    return len(objs_para_salvar)
