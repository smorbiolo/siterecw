"""Preparacao de comando para o decoder SITER ECW.

Nao executa processos e nao autoriza acesso a datasets.
A execucao efetiva depende de autorizacao operacional
e de um launcher validado em etapa posterior.
"""

from dataclasses import dataclass
from pathlib import Path
import fcntl
import hashlib
import os
import stat

from ecw_saida_fd import SaidaReservada
from ecw_entrada_fd import EntradaAberta


_BINARIO = Path("/home/sig/siter-ecw/bin/ecw2tiff")

_SHA256 = (
    "0a359ed8ec621e325c65fc84f0950ee1"
    "a9adf885cc26da4eea5271a024fdb429"
)


@dataclass(frozen=True)
class ComandoECW:
    argumentos: tuple[str, ...]
    pass_fds: tuple[int, ...]
    timeout_segundos: int


def _validar_binario():
    """Confere o binario ECW esperado sem executa-lo."""

    if str(_BINARIO.resolve(strict=True)) != str(_BINARIO):
        raise ValueError("Caminho do binario nao e canonico")

    info = os.lstat(_BINARIO)

    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Binario nao e arquivo regular")

    if info.st_uid != os.getuid():
        raise PermissionError("Owner do binario inesperado")

    if not (info.st_mode & stat.S_IXUSR):
        raise PermissionError("Binario sem permissao de execucao")

    digest = hashlib.sha256()

    with _BINARIO.open("rb") as arquivo:
        for bloco in iter(
            lambda: arquivo.read(1024 * 1024),
            b"",
        ):
            digest.update(bloco)

    if digest.hexdigest() != _SHA256:
        raise ValueError("Integridade do binario divergente")

    return _BINARIO


def preparar_comando_ecw(entrada, reserva):
    """Prepara os argumentos de um unico decode ECW v2.

    Exige EntradaAberta em contexto ativo e SaidaReservada.
    Nao executa o processo.

    Os limites de threads/tempo sao parametros preparados:
    a aplicacao efetiva do timeout e do orcamento de memoria
    depende do futuro launcher e de controle operacional.
    """

    if not isinstance(reserva, SaidaReservada):
        raise TypeError("SaidaReservada obrigatoria")

    if not isinstance(entrada, EntradaAberta):
        raise TypeError("EntradaAberta obrigatoria")

    entrada.conferir_identidade()
    reserva.conferir_identidade()

    flags_entrada = fcntl.fcntl(
        entrada.fd, fcntl.F_GETFL
    )
    flags_saida = fcntl.fcntl(
        reserva.fd, fcntl.F_GETFL
    )

    if flags_entrada & getattr(os, "O_PATH", 0):
        raise PermissionError("Entrada aberta com O_PATH")

    if (flags_entrada & os.O_ACCMODE) != os.O_RDONLY:
        raise PermissionError("Entrada deve ser somente leitura")

    if (flags_saida & os.O_ACCMODE) != os.O_WRONLY:
        raise PermissionError("Saida deve ser somente escrita")

    if flags_saida & os.O_APPEND:
        raise PermissionError("Saida nao pode usar O_APPEND")

    info = os.fstat(entrada.fd)
    info_saida = os.fstat(reserva.fd)

    if info_saida.st_size != 0:
        raise ValueError("Saida reservada nao esta vazia")

    binario = _validar_binario()

    if (
        info.st_dev == reserva.dispositivo
        and info.st_ino == reserva.inode
    ):
        raise ValueError("Entrada e saida apontam ao mesmo inode")

    argumentos = (
        str(binario),
        "--threads",
        "2",
        "--compress",
        "deflate:6",
        entrada.caminho_subprocesso,
        reserva.caminho_subprocesso,
    )

    return ComandoECW(
        argumentos=argumentos,
        pass_fds=tuple(sorted(set(
            entrada.descritores_herdados
            + reserva.descritores_herdados
        ))),
        timeout_segundos=7200,
    )
