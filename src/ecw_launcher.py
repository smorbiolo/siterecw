"""Executor interno ECW: nao fornece autorizacao operacional.

Ainda nao integrado ao fluxo de conversao.
Uso futuro condicionado a gate verificavel e testes.
"""
import fcntl
import os
import resource
import signal
import stat
import subprocess

from ecw_cli import ComandoECW

_BINARIO = "/home/sig/siter-ecw/bin/ecw2tiff"
_MEMORIA_BYTES = 2 * 1024 ** 3
_TIMEOUT_SEGUNDOS = 7200


def _conferir_comando(comando):
    """Revalida argumentos e descritores antes da execucao."""
    if not isinstance(comando, ComandoECW):
        raise TypeError("ComandoECW obrigatorio")

    args = comando.argumentos
    herdados = comando.pass_fds

    if (
        not isinstance(args, tuple)
        or len(args) != 7
        or args[:5] != (
            _BINARIO,
            "--threads", "2",
            "--compress", "deflate:6",
        )
        or comando.timeout_segundos != _TIMEOUT_SEGUNDOS
        or not isinstance(herdados, tuple)
        or len(herdados) != 2
        or herdados != tuple(sorted(set(herdados)))
    ):
        raise ValueError("Politica de comando ECW divergente")

    fds = []

    for caminho in args[-2:]:
        prefixo = "/proc/self/fd/"

        if not isinstance(caminho, str):
            raise TypeError("Caminho FD invalido")

        if not caminho.startswith(prefixo):
            raise ValueError("Caminho fora dos descritores")

        numero = caminho[len(prefixo):]

        if not numero.isascii() or not numero.isdecimal():
            raise ValueError("Numero de descritor invalido")

        fd = int(numero)

        if fd < 3 or fd not in herdados:
            raise ValueError("Descritor nao autorizado")

        fds.append(fd)

    if len(set(fds)) != 2 or set(fds) != set(herdados):
        raise ValueError("Descritores de entrada e saida invalidos")

    entrada = os.fstat(fds[0])
    saida = os.fstat(fds[1])

    if (
        not stat.S_ISREG(entrada.st_mode)
        or not stat.S_ISREG(saida.st_mode)
        or entrada.st_uid != os.getuid()
        or saida.st_uid != os.getuid()
        or stat.S_IMODE(saida.st_mode) != 0o600
        or saida.st_nlink != 0
        or saida.st_size != 0
        or (entrada.st_dev, entrada.st_ino)
           == (saida.st_dev, saida.st_ino)
    ):
        raise ValueError("Identidade de entrada/saida invalida")

    flags_entrada = fcntl.fcntl(fds[0], fcntl.F_GETFL)
    flags_saida = fcntl.fcntl(fds[1], fcntl.F_GETFL)

    if (
        (flags_entrada & os.O_ACCMODE) != os.O_RDONLY
        or (flags_saida & os.O_ACCMODE) != os.O_WRONLY
    ):
        raise PermissionError("Modo dos descritores invalido")

    return args, herdados


def _aplicar_limites():
    """Executado no processo filho, antes do exec."""
    resource.setrlimit(
        resource.RLIMIT_AS,
        (_MEMORIA_BYTES, _MEMORIA_BYTES),
    )
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def _executar_comando_controlado(comando):
    """Nucleo privado; requer gate operacional externo.

    NAO chamar diretamente fora do fluxo autorizado.
    Ainda nao conectado a ecw_tentativa.py.
    """
    args, herdados = _conferir_comando(comando)

    processo = subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        pass_fds=herdados,
        close_fds=True,
        start_new_session=True,
        preexec_fn=_aplicar_limites,
        cwd="/",
        env={
            "PATH": "/usr/bin:/bin",
            "LANG": "C",
            "LC_ALL": "C",
        },
    )

    try:
        return processo.wait(timeout=_TIMEOUT_SEGUNDOS)
    finally:
        # Encerra descendentes mesmo quando o processo principal
        # termina normalmente com codigo zero.
        try:
            os.killpg(processo.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

        if processo.poll() is None:
            processo.wait(timeout=30)
