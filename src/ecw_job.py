"""Preparacao segura de jobs do projeto SITER ECW.

Nao executa conversoes automaticamente.
Nao concede autorizacao de uso de staging ou dados Drone.

Segregacao operacional: processos com o mesmo UID
nao possuem isolamento forte entre si.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import fcntl
import os
import stat
import uuid


_FLAGS_DIR = (
    os.O_RDONLY
    | os.O_DIRECTORY
    | os.O_NOFOLLOW
    | os.O_CLOEXEC
)


@dataclass(frozen=True)
class JobECW:
    identificador: str
    raiz: Path
    working: Path
    ready: Path
    failed: Path
    parcial: Path


def _abrir_diretorio_privado(caminho):
    """Abre cada componente por FD, sem seguir symlinks."""

    bruto = os.fspath(caminho)

    if (
        not isinstance(bruto, str)
        or not bruto.startswith("/")
        or bruto.startswith("//")
    ):
        raise ValueError("Caminho absoluto obrigatorio")

    partes = bruto.split("/")[1:]

    if (
        not partes
        or any(
            parte in ("", ".", "..")
            for parte in partes
        )
    ):
        raise ValueError("Componente de diretorio inseguro")

    fd = os.open("/", _FLAGS_DIR)

    try:
        for parte in partes:
            proximo_fd = os.open(
                parte,
                _FLAGS_DIR,
                dir_fd=fd,
            )

            os.close(fd)
            fd = proximo_fd

        info = os.fstat(fd)

        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("Destino nao e diretorio")

        if info.st_uid != os.getuid():
            raise PermissionError(
                "Owner diferente do usuario atual"
            )

        if stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError(
                "Diretorio deve possuir modo 0700"
            )

        return fd

    except BaseException:
        os.close(fd)
        raise


def _abrir_filho_privado(pai_fd, nome):
    """Abre um subdiretorio sem seguir symlink."""

    if nome in ("", ".", "..") or "/" in nome:
        raise ValueError("Nome de diretorio invalido")

    fd = os.open(nome, _FLAGS_DIR, dir_fd=pai_fd)

    try:
        info = os.fstat(fd)

        if info.st_uid != os.getuid():
            raise PermissionError("Owner de job invalido")

        if stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError("Modo de job invalido")

        return fd

    except BaseException:
        os.close(fd)
        raise


@contextmanager
def exclusividade_conversao_ecw(staging_autorizado):
    """Lock cooperativo no staging previamente autorizado.

    Nao cria staging nem comprova autorizacao operacional.
    O chamador deve manter o contexto durante toda a execucao.
    Nao protege contra processos nao cooperativos do mesmo UID.
    """

    fd = _abrir_diretorio_privado(staging_autorizado)
    adquirido = False

    try:
        try:
            fcntl.flock(
                fd,
                fcntl.LOCK_EX | fcntl.LOCK_NB,
            )
        except BlockingIOError as exc:
            raise RuntimeError(
                "Outra conversao ECW cooperativa esta ativa"
            ) from exc

        adquirido = True

        yield fd

    finally:
        try:
            if adquirido:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

def criar_job(staging_autorizado):
    """Cria um job exclusivo em staging previamente autorizado.

    A autorizacao operacional e externa a esta funcao.
    Nao cria o diretorio raiz do staging.
    """

    base = Path(staging_autorizado)

    fd_base = _abrir_diretorio_privado(base)

    try:
        try:
            os.mkdir("jobs", mode=0o700, dir_fd=fd_base)
        except FileExistsError:
            pass

        fd_jobs = _abrir_filho_privado(fd_base, "jobs")

        try:
            identificador = str(uuid.uuid4())

            # mkdir e atomico: nao reutiliza job existente.
            os.mkdir(
                identificador,
                mode=0o700,
                dir_fd=fd_jobs,
            )

            fd_job = _abrir_filho_privado(
                fd_jobs,
                identificador,
            )

            try:
                for nome in ("working", "ready", "failed"):
                    os.mkdir(
                        nome,
                        mode=0o700,
                        dir_fd=fd_job,
                    )
            finally:
                os.close(fd_job)

        finally:
            os.close(fd_jobs)

    finally:
        os.close(fd_base)

    raiz = base / "jobs" / identificador
    working = raiz / "working"

    return JobECW(
        identificador=identificador,
        raiz=raiz,
        working=working,
        ready=raiz / "ready",
        failed=raiz / "failed",
        parcial=working / "convertido.parcial.tif",
    )


def verificar_destino_novo(job):
    """Rejeita arquivo, link ou colisao no destino parcial.

    A verificacao nao substitui isolamento contra corrida
    entre processos que compartilham o mesmo UID.
    """

    if not isinstance(job, JobECW):
        raise TypeError("JobECW obrigatorio")

    if job.parcial != job.working / "convertido.parcial.tif":
        raise ValueError("Destino parcial inesperado")

    fd = _abrir_diretorio_privado(job.working)

    try:
        try:
            os.stat(
                "convertido.parcial.tif",
                dir_fd=fd,
                follow_symlinks=False,
            )
        except FileNotFoundError:
            return job.parcial

        raise FileExistsError(
            "Destino ja existe, inclusive symlink"
        )

    finally:
        os.close(fd)
