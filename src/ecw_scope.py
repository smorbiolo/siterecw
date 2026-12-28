"""Preparacao inerte de um scope cgroup para ECW.

Nao executa processos nem concede autorizacao operacional.
A parada da unidade, timeout efetivo e aceite do resultado
dependem de um orquestrador ainda nao implementado.
"""

from dataclasses import dataclass
import os
import secrets

from ecw_cli import ComandoECW
from ecw_launcher import _conferir_comando


_SYSTEMD_RUN = "/usr/bin/systemd-run"
_MEMORIA_BYTES = 2147483648
_TAREFAS_MAXIMAS = 16


@dataclass(frozen=True)
class ScopeECWPreparado:
    argumentos: tuple
    pass_fds: tuple
    unidade: str
    timeout_segundos: int


def preparar_scope_ecw(comando):
    """Valida FDs e monta argumentos; nao inicia o decoder."""
    if not isinstance(comando, ComandoECW):
        raise TypeError("ComandoECW obrigatorio")

    argumentos_ecw, herdados = _conferir_comando(comando)

    if (
        not os.path.isfile(_SYSTEMD_RUN)
        or not os.access(_SYSTEMD_RUN, os.X_OK)
    ):
        raise RuntimeError("systemd-run indisponivel")

    if not isinstance(argumentos_ecw, tuple):
        raise TypeError("Argumentos ECW invalidos")

    if not isinstance(herdados, tuple) or len(herdados) != 2:
        raise ValueError("Dois descritores obrigatorios")

    nome = "siter-ecw-r35-" + secrets.token_hex(6)
    unidade = nome + ".scope"

    argumentos = (
        _SYSTEMD_RUN,
        "--user",
        "--scope",
        "--collect",
        "--quiet",
        "--unit=" + nome,
        "--property=MemoryAccounting=yes",
        "--property=MemoryMax=" + str(_MEMORIA_BYTES),
        "--property=TasksAccounting=yes",
        "--property=TasksMax=" + str(_TAREFAS_MAXIMAS),
    ) + argumentos_ecw

    if "--pipe" in argumentos or "--pty" in argumentos:
        raise ValueError("Opcao incompativel com scope")

    return ScopeECWPreparado(
        argumentos=argumentos,
        pass_fds=herdados,
        unidade=unidade,
        timeout_segundos=comando.timeout_segundos,
    )
