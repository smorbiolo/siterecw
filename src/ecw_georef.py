"""Georreferenciamento de ECW v2 para GeoTIFF.

Modulo isolado do projeto SITER ECW.
Nao acessa arquivos automaticamente nem altera rasters.

A referencia espacial provem do PRJ autorizado.
O EWW fornece o posicionamento dos centros dos pixels.
"""

from pathlib import Path
import math
import re
import subprocess


def geotransform_do_eww(caminho_eww):
    """Converte coeficientes world file em GDAL GeoTransform."""

    caminho = Path(caminho_eww)

    if caminho.is_symlink():
        raise ValueError("EWW simbolico nao permitido")

    linhas = caminho.read_text(
        encoding="utf-8-sig"
    ).splitlines()

    if len(linhas) != 6:
        raise ValueError("EWW deve conter seis coeficientes")

    try:
        a, d, b, e, c, f = [
            float(linha.strip()) for linha in linhas
        ]
    except ValueError as exc:
        raise ValueError("Coeficientes EWW invalidos") from exc

    if not all(math.isfinite(v) for v in (a, d, b, e, c, f)):
        raise ValueError("EWW contem valor nao finito")

    determinante = a * e - b * d

    if not math.isfinite(determinante) or determinante == 0:
        raise ValueError("Transformacao EWW degenerada")

    x0 = c - (a + b) / 2
    y0 = f - (d + e) / 2

    return (x0, a, b, y0, d, e)


def epsg_do_prj(caminho_prj):
    """Identifica CRS do PRJ sem reprojetar dados."""

    caminho = Path(caminho_prj)

    if caminho.is_symlink():
        raise ValueError("PRJ simbolico nao permitido")

    processo = subprocess.run(
        ["gdalsrsinfo", "-o", "epsg", str(caminho)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    if processo.returncode != 0:
        raise ValueError("GDAL nao reconheceu o PRJ")

    linhas = [
        linha.strip()
        for linha in processo.stdout.splitlines()
        if linha.strip()
    ]

    if len(linhas) == 1:
        candidato = linhas[0]
    elif len(linhas) == 2:
        confianca = re.fullmatch(
            r"Confidence in this match: ([0-9]{1,3}) %",
            linhas[0],
        )
        if (
            confianca is None
            or not 90 <= int(confianca.group(1)) <= 100
        ):
            raise ValueError("Confianca EPSG insuficiente ou invalida")
        candidato = linhas[1]
    else:
        raise ValueError("EPSG nao identificado univocamente")

    if not re.fullmatch(r"EPSG:[0-9]+", candidato):
        raise ValueError("EPSG nao identificado univocamente")

    epsg = int(candidato.split(":")[1])

    if epsg != 31983:
        raise ValueError(
            f"CRS inesperado: EPSG:{epsg}; esperado EPSG:31983"
        )

    return epsg


def referencia_ecw(caminho_eww, caminho_prj):
    """Retorna a referencia espacial validavel da amostra."""

    epsg = epsg_do_prj(caminho_prj)
    geotransform = geotransform_do_eww(caminho_eww)

    return {
        "epsg": epsg,
        "geotransform": geotransform,
    }
