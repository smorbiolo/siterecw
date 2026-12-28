"""Preparacao de uma tentativa ECW; nunca executa decoder.

A autorizacao e responsabilidade externa dos titulares.
Uma flag de chamada nao constitui evidencia de aceite.
Nenhuma area operacional e criada no import.
"""

from contextlib import contextmanager
from dataclasses import dataclass

from ecw_job import JobECW, criar_job, exclusividade_conversao_ecw
from ecw_entrada_fd import abrir_entrada_ecw
from ecw_saida_fd import reservar_saida_exclusiva
from ecw_cli import ComandoECW, preparar_comando_ecw


@dataclass(frozen=True)
class TentativaPreparadaECW:
    job: JobECW
    comando: ComandoECW


@contextmanager
def preparar_tentativa_ecw(
    caminho_entrada,
    staging_autorizado,
    *,
    aceite_operacional=False,
):
    """Prepara um job unico dentro da exclusividade cooperativa.

    O chamador deve verificar previamente:
    - aceite formal da Drone e governanca;
    - fonte concedida em somente leitura;
    - staging em volume adicional, autorizacao e capacidade;
    - ausencia de conflito, recursos e janela aprovada.

    aceite_operacional=True NAO comprova aceite formal e NAO
    habilita a preparacao enquanto nao existir gate verificavel.

    Este contexto NAO inicia subprocessos, nao produz READY,
    nao valida GeoTIFF e nao autoriza publicacao.
    """

    if aceite_operacional is not True:
        raise PermissionError(
            "Aceite operacional externo obrigatorio"
        )

    raise PermissionError(
        "Autorizacao formal nao verificavel: preparacao bloqueada"
    )

    with exclusividade_conversao_ecw(
        staging_autorizado
    ):
        with abrir_entrada_ecw(caminho_entrada) as entrada:
            job = criar_job(staging_autorizado)

            with reservar_saida_exclusiva(job) as reserva:
                comando = preparar_comando_ecw(
                    entrada,
                    reserva,
                )

                yield TentativaPreparadaECW(
                    job=job,
                    comando=comando,
                )
