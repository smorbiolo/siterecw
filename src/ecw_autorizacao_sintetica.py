"""Verificador EXCLUSIVAMENTE SINTETICO do R3.5/ID166.

Nao autentica decisoes reais, nao acessa originais e nao concede
permissao operacional. O backend em memoria e manipulavel pelo teste:
NUNCA pode ser usado como fronteira de confianca em producao.

Nao conectar este modulo a ecw_tentativa.py ou ao supervisor.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import PurePosixPath
import re
import threading
import uuid


class AutorizacaoSinteticaNegada(PermissionError):
    """Falha fechada exclusivamente em simulacao."""


@dataclass(frozen=True)
class ArquivoAutorizado:
    tipo: str
    caminho: str
    tamanho: int
    sha256: str


@dataclass(frozen=True)
class LimitesAutorizados:
    cpu_cores: int
    threads: int
    memoria_bytes: int
    tarefas: int
    duracao_segundos: int
    disco_reserva_bytes: int
    execucoes: int


@dataclass(frozen=True)
class EnsaioAutorizado:
    autorizacao_id: str
    ensaio_id: str
    roadmap: str
    decisao_drone: str
    ratificacao_transversal: str
    referencia_controle: str
    arquivos: tuple
    origem: str
    staging: str
    limites: LimitesAutorizados
    interrupcao: str
    destinacao: str
    validade_utc: datetime


@dataclass(frozen=True)
class ResultadoSintetico:
    ensaio_id: str
    consumo_simulado: str = "CONSUMIDO_EM_MEMORIA"
    autoriza_execucao_real: bool = False

    def __bool__(self):
        return False


def _texto(valor):
    return (
        type(valor) is str
        and bool(valor)
        and valor == valor.strip()
        and not any(ord(c) < 32 or ord(c) == 127 for c in valor)
    )


def _caminho(valor):
    if not _texto(valor) or not valor.startswith("/"):
        return False
    if "//" in valor or valor.endswith("/"):
        return False
    if any(p in ("", ".", "..") for p in valor.split("/")[1:]):
        return False
    return str(PurePosixPath(valor)) == valor


def _arquivo(arquivo, tipo):
    return (
        type(arquivo) is ArquivoAutorizado
        and arquivo.tipo == tipo
        and _caminho(arquivo.caminho)
        and arquivo.caminho.lower().endswith("." + tipo.lower())
        and type(arquivo.tamanho) is int
        and arquivo.tamanho > 0
        and type(arquivo.sha256) is str
        and re.fullmatch(r"[0-9a-f]{64}", arquivo.sha256) is not None
    )


def _inteiro_positivo(valor):
    return type(valor) is int and valor > 0


def _validar_registro(registro):
    if type(registro) is not EnsaioAutorizado:
        raise AutorizacaoSinteticaNegada("Tipo de registro invalido")

    try:
        identificador = uuid.UUID(registro.ensaio_id)
        uuid_ok = (
            identificador.version == 4
            and str(identificador) == registro.ensaio_id
        )
    except (ValueError, AttributeError, TypeError):
        uuid_ok = False

    campos = (
        registro.autorizacao_id,
        registro.decisao_drone,
        registro.ratificacao_transversal,
        registro.referencia_controle,
        registro.interrupcao,
        registro.destinacao,
    )

    if (
        registro.roadmap != "R3.5/ID166"
        or not uuid_ok
        or not all(_texto(campo) for campo in campos)
        or registro.origem != "SOMENTE_LEITURA"
        or not _caminho(registro.staging)
        or type(registro.arquivos) is not tuple
        or len(registro.arquivos) != 3
        or not all(
            _arquivo(arq, tipo)
            for arq, tipo in zip(
                registro.arquivos, ("ECW", "EWW", "PRJ")
            )
        )
        or len({
            arquivo.caminho for arquivo in registro.arquivos
        }) != 3
    ):
        raise AutorizacaoSinteticaNegada(
            "Identidade ou arquivos invalidos"
        )

    l = registro.limites

    if type(l) is not LimitesAutorizados:
        raise AutorizacaoSinteticaNegada("Limites invalidos")

    if not all(
        _inteiro_positivo(valor)
        for valor in (
            l.cpu_cores, l.threads, l.memoria_bytes,
            l.tarefas, l.duracao_segundos,
            l.disco_reserva_bytes, l.execucoes
        )
    ):
        raise AutorizacaoSinteticaNegada("Recursos invalidos")

    if (
        l.execucoes != 1
        or l.threads > 2
        or l.memoria_bytes > 2147483648
        or l.tarefas > 16
        or l.duracao_segundos > 7200
    ):
        raise AutorizacaoSinteticaNegada(
            "Politica candidata excedida"
        )

    if (
        type(registro.validade_utc) is not datetime
        or registro.validade_utc.tzinfo is None
        or registro.validade_utc.utcoffset() is None
    ):
        raise AutorizacaoSinteticaNegada("Validade invalida")


class RegistroEmMemoriaSintetico:
    """Modelo FALSIFICAVEL de backend, apenas para testes negativos.

    Simula exclusao concorrente e consumo unico no mesmo processo.
    Nao prova autenticidade, persistencia nem isolamento de UID.
    """

    def __init__(
        self, registros, *,
        indisponivel=False,
        falha_persistencia=False
    ):
        self._trava = threading.Lock()
        self._registros = {}
        self._ensaios = set()
        self._consumidos = set()
        self.indisponivel = indisponivel
        self.falha_persistencia = falha_persistencia

        if type(registros) is not tuple:
            raise ValueError("Colecao sintetica invalida")

        for registro in registros:
            _validar_registro(registro)
            if registro.autorizacao_id in self._registros:
                raise ValueError("Identificador duplicado")
            if registro.ensaio_id in self._ensaios:
                raise ValueError("Identificador de ensaio duplicado")
            self._registros[registro.autorizacao_id] = registro
            self._ensaios.add(registro.ensaio_id)

    def verificar_e_consumir(self, pedido):
        _validar_registro(pedido)

        with self._trava:
            if self.indisponivel:
                raise AutorizacaoSinteticaNegada(
                    "Backend sintetico indisponivel"
                )

            autorizado = self._registros.get(
                pedido.autorizacao_id
            )

            if autorizado is None or autorizado != pedido:
                raise AutorizacaoSinteticaNegada(
                    "Registro ausente ou divergente"
                )

            if pedido.autorizacao_id in self._consumidos:
                raise AutorizacaoSinteticaNegada(
                    "Autorizacao ja consumida"
                )

            if datetime.now(timezone.utc) >= (
                autorizado.validade_utc.astimezone(timezone.utc)
            ):
                raise AutorizacaoSinteticaNegada(
                    "Autorizacao expirada"
                )

            if self.falha_persistencia:
                raise AutorizacaoSinteticaNegada(
                    "Consumo nao persistivel na simulacao"
                )

            self._consumidos.add(pedido.autorizacao_id)

        return ResultadoSintetico(ensaio_id=pedido.ensaio_id)
