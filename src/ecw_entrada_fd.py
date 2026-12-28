"""Abertura controlada de entrada ECW por descritor.

Nao executa decoder, nao concede acesso ao dataset Drone
e nao escreve arquivos de dados.

A autorizacao da fonte e responsabilidade externa da Drone.
Abertura por FD reduz troca de pathname, mas nao impede
alteracao do conteudo por outro processo com mesmo UID.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import os
import stat


_FLAGS_DIR = (
    os.O_RDONLY
    | os.O_DIRECTORY
    | os.O_NOFOLLOW
    | os.O_CLOEXEC
)

_FLAGS_ENTRADA = (
    os.O_RDONLY
    | os.O_NOFOLLOW
    | os.O_CLOEXEC
    | os.O_NONBLOCK
)


@dataclass(frozen=True)
class EntradaAberta:
    caminho: Path
    fd: int
    dispositivo: int
    inode: int
    tamanho: int

    @property
    def caminho_subprocesso(self):
        return f"/proc/self/fd/{self.fd}"

    @property
    def descritores_herdados(self):
        return (self.fd,)

    def conferir_identidade(self):
        info = os.fstat(self.fd)

        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Entrada nao e arquivo regular")

        if (
            info.st_dev != self.dispositivo
            or info.st_ino != self.inode
        ):
            raise ValueError("Inode da entrada divergente")

        if info.st_size <= 0:
            raise ValueError("Entrada vazia")

        if info.st_size != self.tamanho:
            raise ValueError("Tamanho da entrada alterado")

        return True


def _validar_nome(caminho):
    bruto = os.fspath(caminho)

    if not isinstance(bruto, str):
        raise TypeError("Caminho deve ser texto")

    if not bruto.startswith("/") or bruto.startswith("//"):
        raise ValueError("Caminho absoluto obrigatorio")

    if "\x00" in bruto:
        raise ValueError("Caminho contem NUL")

    partes = bruto.split("/")[1:]

    if any(p in ("", ".", "..") for p in partes):
        raise ValueError("Componente inseguro na origem")

    if Path(bruto).suffix.lower() != ".ecw":
        raise ValueError("Entrada deve ser .ecw")

    return Path(bruto), partes


@contextmanager
def abrir_entrada_ecw(caminho):
    """Abre fonte somente leitura por diretorios encadeados.

    O FD permanece aberto ate o encerramento do contexto.
    Nao executa processos nem valida autorizacao operacional.
    """
    fonte, partes = _validar_nome(caminho)

    diretorio_fd = os.open("/", _FLAGS_DIR)

    try:
        for parte in partes[:-1]:
            proximo_fd = os.open(
                parte,
                _FLAGS_DIR,
                dir_fd=diretorio_fd,
            )

            os.close(diretorio_fd)
            diretorio_fd = proximo_fd

        entrada_fd = os.open(
            partes[-1],
            _FLAGS_ENTRADA,
            dir_fd=diretorio_fd,
        )

    finally:
        os.close(diretorio_fd)

    try:
        info = os.fstat(entrada_fd)

        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Fonte nao e arquivo regular")

        if info.st_size <= 0:
            raise ValueError("Fonte vazia")

        entrada = EntradaAberta(
            caminho=fonte,
            fd=entrada_fd,
            dispositivo=info.st_dev,
            inode=info.st_ino,
            tamanho=info.st_size,
        )

        entrada.conferir_identidade()
        yield entrada

    finally:
        os.close(entrada_fd)
