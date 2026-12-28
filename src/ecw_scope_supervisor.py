"""Supervisor interno do scope ECW.

NAO concede aceite operacional e NAO e ponto de entrada.
Ainda desconectado do gate em ecw_tentativa.py.
"""

import ctypes
import os
import re
import signal
import stat
import subprocess

from ecw_cli import ComandoECW
from ecw_launcher import _conferir_comando
from ecw_scope import ScopeECWPreparado


_SYSTEMCTL = "/usr/bin/systemctl"
_UNIDADE = re.compile(
    r"siter-ecw-r35-[0-9a-f]{12}\.scope\Z"
)


def _validar_preparado(preparado):
    if not isinstance(preparado, ScopeECWPreparado):
        raise TypeError("ScopeECWPreparado obrigatorio")

    argumentos = preparado.argumentos
    unidade = preparado.unidade

    if not isinstance(unidade, str) or not _UNIDADE.fullmatch(unidade):
        raise ValueError("Identificador de scope invalido")

    cabecalho = (
        "/usr/bin/systemd-run",
        "--user",
        "--scope",
        "--collect",
        "--quiet",
        "--unit=" + unidade[:-6],
        "--property=MemoryAccounting=yes",
        "--property=MemoryMax=2147483648",
        "--property=TasksAccounting=yes",
        "--property=TasksMax=16",
    )

    if (
        not isinstance(argumentos, tuple)
        or len(argumentos) != 17
        or argumentos[:10] != cabecalho
        or preparado.timeout_segundos != 7200
        or not isinstance(preparado.pass_fds, tuple)
    ):
        raise ValueError("Politica do scope divergente")

    comando = ComandoECW(
        argumentos=argumentos[10:],
        pass_fds=preparado.pass_fds,
        timeout_segundos=preparado.timeout_segundos,
    )

    argumentos_ecw, herdados = _conferir_comando(comando)

    if argumentos != cabecalho + argumentos_ecw:
        raise ValueError("Argumentos ECW divergentes")

    return argumentos, herdados, unidade


def _propriedade(unidade, propriedade):
    resultado = subprocess.run(
        [
            _SYSTEMCTL, "--user", "show", unidade,
            "--property=" + propriedade,
            "--value",
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )

    if resultado.returncode != 0:
        raise RuntimeError(
            "Nao foi possivel consultar o scope: " + unidade
        )

    return resultado.stdout.strip()


def _encerrar_scope(unidade, processo):
    """Exige scope inativo; nao presume que wait encerra descendentes."""
    erro_parada = None

    try:
        parada = subprocess.run(
            [_SYSTEMCTL, "--user", "stop", unidade],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )

        if parada.returncode != 0:
            erro_parada = "systemctl stop retornou erro"
    except (OSError, subprocess.TimeoutExpired):
        erro_parada = "systemctl stop indisponivel"

    try:
        if processo.poll() is None:
            try:
                os.killpg(processo.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

            processo.wait(timeout=5)
    finally:
        estado = _propriedade(unidade, "ActiveState")

    if estado != "inactive":
        raise RuntimeError(
            "Scope sem encerramento confirmado: "
            + unidade + " estado=" + estado
        )

    if erro_parada is not None:
        # A unidade pode ter sido recolhida antes do stop;
        # a verificacao de estado inativo continua obrigatoria.
        pass

    return True


def _ambiente_scope():
    """Valida o runtime do proprio usuario antes do systemd-run."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    esperado = "/run/user/" + str(os.getuid())

    if runtime != esperado:
        raise RuntimeError("Runtime systemd divergente")

    fd = os.open(
        runtime,
        os.O_RDONLY | os.O_DIRECTORY |
        os.O_NOFOLLOW | os.O_CLOEXEC,
    )

    try:
        info = os.fstat(fd)

        if (
            info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700
        ):
            raise RuntimeError("Runtime systemd inseguro")
    finally:
        os.close(fd)

    return {
        "PATH": "/usr/bin:/bin",
        "LANG": "C",
        "LC_ALL": "C",
        "XDG_RUNTIME_DIR": runtime,
    }



def _restringir_privilegios():
    """Aplica PR_SET_NO_NEW_PRIVS antes do exec do systemd-run."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(38, 1, 0, 0, 0) != 0:
        erro = ctypes.get_errno()
        raise OSError(erro, "PR_SET_NO_NEW_PRIVS falhou")


def _executar_scope_controlado(preparado):
    """Nucleo privado; requer autorizacao externa ainda nao integrada.

    A chamada direta nao constitui aceitacao operacional.
    """
    argumentos, herdados, unidade = _validar_preparado(preparado)

    if _propriedade(unidade, "LoadState") != "not-found":
        raise RuntimeError("Nome de scope ja ocupado")

    processo = subprocess.Popen(
        argumentos,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        pass_fds=herdados,
        close_fds=True,
        cwd="/",
        start_new_session=True,
        preexec_fn=_restringir_privilegios,
        env=_ambiente_scope(),
    )

    try:
        return processo.wait(
            timeout=preparado.timeout_segundos
        )
    finally:
        _encerrar_scope(unidade, processo)
