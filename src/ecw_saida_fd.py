"""Reserva exclusiva de arquivo de saida do SITER ECW.

Nao executa conversao automaticamente.

O descritor permanece aberto durante o uso pelo subprocesso.
A integracao com ecw2tiff e o isolamento operacional
ainda dependem de validacao e autorizacao especificas.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import os
import stat
import uuid

from ecw_job import JobECW, _abrir_diretorio_privado


_NOME_SAIDA = "convertido.parcial.tif"


@dataclass(frozen=True)
class SaidaReservada:
    caminho: Path
    fd: int
    dispositivo: int
    inode: int
    anonima: bool = False

    @property
    def caminho_subprocesso(self):
        return f"/proc/self/fd/{self.fd}"

    @property
    def descritores_herdados(self):
        return (self.fd,)

    def conferir_identidade(self):
        """Confere inode, owner, modo e caminho nominal."""

        atual = os.fstat(self.fd)

        if not stat.S_ISREG(atual.st_mode):
            raise ValueError("Saida deixou de ser arquivo regular")

        if atual.st_uid != os.getuid():
            raise PermissionError("Owner inesperado")

        if stat.S_IMODE(atual.st_mode) != 0o600:
            raise PermissionError("Permissao inesperada")

        if self.anonima:
            if atual.st_nlink != 0:
                raise ValueError("Inode anonimo vinculado prematuramente")
            try:
                os.lstat(self.caminho)
            except FileNotFoundError:
                pass
            else:
                raise ValueError("Destino nominal ja ocupado")
        elif atual.st_nlink != 1:
            raise ValueError("Quantidade de links inesperada")

        if (
            atual.st_dev != self.dispositivo
            or atual.st_ino != self.inode
        ):
            raise ValueError("Identidade do descritor alterada")

        if not self.anonima:
            caminho_atual = os.lstat(self.caminho)

            if not stat.S_ISREG(caminho_atual.st_mode):
                raise ValueError("Caminho nominal nao e arquivo regular")

            if (
                caminho_atual.st_dev != self.dispositivo
                or caminho_atual.st_ino != self.inode
            ):
                raise ValueError("Caminho nominal diverge do descritor")

        return True


def _validar_job(job):
    """Confere coerencia estrutural do job informado."""

    if not isinstance(job, JobECW):
        raise TypeError("JobECW obrigatorio")

    try:
        identificador = uuid.UUID(job.identificador)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Identificador invalido") from exc

    if (
        identificador.version != 4
        or str(identificador) != job.identificador
    ):
        raise ValueError("UUIDv4 invalido")

    if job.raiz.name != job.identificador:
        raise ValueError("Raiz do job inconsistente")

    if job.raiz.parent.name != "jobs":
        raise ValueError("Job fora da estrutura jobs")

    if job.working != job.raiz / "working":
        raise ValueError("Working inconsistente")

    if job.ready != job.raiz / "ready":
        raise ValueError("Ready inconsistente")

    if job.failed != job.raiz / "failed":
        raise ValueError("Failed inconsistente")

    if job.parcial != job.working / _NOME_SAIDA:
        raise ValueError("Destino parcial inconsistente")


@contextmanager
def reservar_saida_exclusiva(job):
    """Reserva o inode de saida sem reutilizar destino existente.

    Deve ser usado com um job previamente autorizado.

    O caminho_subprocesso e descritores_herdados destinam-se
    a subprocess.run(..., pass_fds=...), apos validacao futura.

    A reserva nao elimina ataques entre processos do mesmo UID.
    """

    _validar_job(job)

    fd_diretorio = _abrir_diretorio_privado(job.working)

    try:
        fd_saida = os.open(
            _NOME_SAIDA,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | os.O_NOFOLLOW
            | os.O_CLOEXEC,
            0o600,
            dir_fd=fd_diretorio,
        )

    finally:
        os.close(fd_diretorio)

    try:
        info = os.fstat(fd_saida)

        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1
        ):
            raise ValueError("Arquivo reservado fora da politica")

        reserva = SaidaReservada(
            caminho=job.parcial,
            fd=fd_saida,
            dispositivo=info.st_dev,
            inode=info.st_ino,
        )

        reserva.conferir_identidade()

        yield reserva

    finally:
        os.close(fd_saida)


@contextmanager
def reservar_saida_anonima(job):
    """Reserva inode O_TMPFILE sem criar um arquivo nominal.

    Nao publica, nao executa decoder e nao concede aceite.
    O inode desaparece quando o ultimo descritor e fechado.
    """
    _validar_job(job)

    if not hasattr(os, "O_TMPFILE"):
        raise RuntimeError("O_TMPFILE indisponivel")

    fd_diretorio = _abrir_diretorio_privado(job.working)

    try:
        info_diretorio = os.fstat(fd_diretorio)

        try:
            os.stat(
                _NOME_SAIDA,
                dir_fd=fd_diretorio,
                follow_symlinks=False,
            )
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError("Destino nominal ocupado")

        fd_saida = os.open(
            ".",
            os.O_TMPFILE | os.O_WRONLY | os.O_CLOEXEC,
            0o600,
            dir_fd=fd_diretorio,
        )
    finally:
        os.close(fd_diretorio)

    try:
        info = os.fstat(fd_saida)

        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_dev != info_diretorio.st_dev
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 0
            or info.st_size != 0
        ):
            raise ValueError("Inode anonimo fora da politica")

        reserva = SaidaReservada(
            caminho=job.parcial,
            fd=fd_saida,
            dispositivo=info.st_dev,
            inode=info.st_ino,
            anonima=True,
        )

        reserva.conferir_identidade()
        yield reserva
    finally:
        os.close(fd_saida)
