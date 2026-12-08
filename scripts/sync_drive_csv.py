#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sincroniza a pasta publica do Google Drive com o disco local e converte
os GeoTIFFs novos em CSV.

Fluxo de cada ciclo:
  1. lista a pasta do Drive (sem baixar);
  2. baixa apenas os .tif que ainda nao existem em drive_download/;
  3. converte para CSV (.csv.gz) em csv/ apenas o que ainda nao tem CSV
     ou cujo TIF e mais novo;
  4. registra tudo em logs/sync_drive.log e sync_status.csv.

Uso:
    python scripts/sync_drive_csv.py
    python scripts/sync_drive_csv.py --somente-listar
    python scripts/sync_drive_csv.py --limite 2
    python scripts/sync_drive_csv.py --sem-gzip
    python scripts/sync_drive_csv.py --watch --intervalo 1800
"""

import argparse
import csv
import importlib.util
import logging
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# Contorna o PROJ_LIB antigo do PostgreSQL desta maquina.
_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj):
        os.environ["PROJ_LIB"] = _proj
        os.environ["PROJ_DATA"] = _proj

import gdown
import rasterio
import requests

ROOT = Path(__file__).resolve().parent.parent
PASTA_URLS = [
    # pasta original (municipios 1..301)
    "https://drive.google.com/drive/folders/1K1jIim1VBAs0qqdq5BRmeZnxukgEh4dO?usp=sharing",
    # pasta complementar (126, 136 e 301..399)
    "https://drive.google.com/drive/folders/1uYh3VgHD2X5vF3A-diB4GjJAEqg9SXmt?usp=sharing",
]
DOWNLOAD_DIR = ROOT / "drive_download"
CSV_DIR = ROOT / "csv"
LOG_DIR = ROOT / "logs"
STATUS_CSV = ROOT / "sync_status.csv"
LEG_MUN = ROOT / "rasterizado" / "03_municipios_legenda.csv"
CONVERTER = ROOT / "scripts" / "gee_tif_to_csv.py"


def setup_logger() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("sync_drive")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(LOG_DIR / "sync_drive.log", encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


def carregar_esperados() -> dict:
    esperados = {}
    if LEG_MUN.exists():
        with open(LEG_MUN, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f, delimiter=";"):
                esperados[int(row["valor_pixel"])] = int(row.get("n_pixels", 0))
    return esperados


def listar_drive(logger: logging.Logger):
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    por_nome = {}
    for url in PASTA_URLS:
        arquivos = gdown.download_folder(
            url=url, output=str(DOWNLOAD_DIR),
            quiet=True, use_cookies=False, skip_download=True,
        ) or []
        n_url = 0
        for f in arquivos:
            nome = Path(getattr(f, "path", str(f))).name
            if not nome.lower().endswith((".tif", ".tiff")):
                continue
            if nome.lower().startswith(("cópia de ", "copia de ", "copy of ")):
                logger.info(f"ignorando duplicata: {nome}")
                continue
            n_url += 1
            por_nome.setdefault(nome, f)
        logger.info(f"Drive: {n_url} TIF(s) na pasta ...{url.split('/')[-1][:10]}")
    tifs = sorted(por_nome.values(), key=lambda f: Path(getattr(f, "path", str(f))).name)
    logger.info(f"Drive: {len(tifs)} TIF(s) unicos nas {len(PASTA_URLS)} pastas")
    return tifs


def tif_valido(caminho: Path) -> bool:
    try:
        with rasterio.open(caminho) as src:
            return src.count >= 3 and src.width > 0 and src.height > 0
    except Exception:
        return False


def baixar_direto(fid: str, destino: Path, logger: logging.Logger):
    """Fallback quando o gdown nao consegue montar o link publico."""
    sess = requests.Session()
    r = sess.get(
        "https://drive.google.com/uc",
        params={"export": "download", "id": fid},
        stream=True, timeout=120,
    )
    r.raise_for_status()
    ctype = r.headers.get("Content-Type", "").lower()
    if "text/html" in ctype:
        html = r.text
        r.close()
        m_action = re.search(r'action="([^"]+)"', html)
        inputs = {}
        for tag in re.findall(r"<input[^>]*>", html):
            mn = re.search(r'name="([^"]+)"', tag)
            mv = re.search(r'value="([^"]*)"', tag)
            if mn:
                inputs[mn.group(1)] = mv.group(1) if mv else ""
        if not m_action or "id" not in inputs:
            raise RuntimeError("Google nao forneceu link direto (permissao?)")
        r = sess.get(m_action.group(1), params=inputs, stream=True, timeout=120)
        r.raise_for_status()
        if "text/html" in r.headers.get("Content-Type", "").lower():
            raise RuntimeError("resposta HTML inesperada (permissao/quota)")

    tmp = destino.with_name(destino.name + ".part")
    total = 0
    with open(tmp, "wb") as fh:
        for chunk in r.iter_content(chunk_size=1024 * 1024):
            if chunk:
                fh.write(chunk)
                total += len(chunk)
    r.close()
    if total == 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("download vazio")
    os.replace(tmp, destino)
    logger.info(f"download direto ok: {destino.name} ({total / 1e6:.1f} MB)")


def baixar(f, logger: logging.Logger):
    destino = DOWNLOAD_DIR / Path(getattr(f, "path", str(f))).name
    if destino.exists() and destino.stat().st_size > 0 and tif_valido(destino):
        return destino, False
    if destino.exists():
        logger.warning(f"TIF invalido/incompleto, baixando de novo: {destino.name}")
        destino.unlink(missing_ok=True)
    destino.parent.mkdir(parents=True, exist_ok=True)
    logger.info(f"baixando {destino.name} ...")
    saida = None
    try:
        saida = gdown.download(
            id=getattr(f, "id", None), output=str(destino),
            quiet=True, use_cookies=False, resume=True,
        )
    except Exception as e:
        logger.warning(f"gdown falhou em {destino.name}: {e}")
        destino.unlink(missing_ok=True)
        destino.with_name(destino.name + ".part").unlink(missing_ok=True)

    if not saida or not destino.exists() or destino.stat().st_size == 0 or not tif_valido(destino):
        logger.info(f"tentando download direto: {destino.name}")
        destino.unlink(missing_ok=True)
        baixar_direto(getattr(f, "id", None), destino, logger)

    if not destino.exists() or destino.stat().st_size == 0:
        raise RuntimeError("download falhou")
    logger.info(f"baixado {destino.name} ({destino.stat().st_size / 1e6:.1f} MB)")
    return destino, True


def registrar_status(linha):
    novo = not STATUS_CSV.exists()
    with open(STATUS_CSV, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        if novo:
            w.writerow(["data_hora", "arquivo", "municipio", "acao",
                        "linhas", "esperado", "diferenca", "status"])
        w.writerow(linha)


def converter(tif: Path, logger: logging.Logger, esperados: dict, gzip: bool):
    m = re.search(r"mun_(\d{1,3})_", tif.name)
    v = int(m.group(1)) if m else None
    if v is None:
        logger.warning(f"nome sem municipio reconhecivel: {tif.name}")
        registrar_status([datetime.now().isoformat(timespec="seconds"), tif.name, "",
                          "converter", "", "", "", "NOME_INVALIDO"])
        return False

    existentes = list(CSV_DIR.glob(f"municipio_{v:03d}_*.csv*"))
    if existentes:
        mais_novo = max(p.stat().st_mtime for p in existentes)
        if mais_novo >= tif.stat().st_mtime:
            logger.info(f"CSV ja existe: {existentes[0].name}")
            registrar_status([datetime.now().isoformat(timespec="seconds"), tif.name, v,
                              "pular", "", esperados.get(v, ""), "", "JA_CONVERTIDO"])
            return False

    CSV_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(CONVERTER), "--entrada", str(tif),
           "--saida", str(CSV_DIR), "--sem-qc"]
    if gzip:
        cmd.append("--gzip")
    logger.info(f"convertendo {tif.name} ...")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        logger.error(f"erro ao converter {tif.name}: {r.stderr.strip()[-800:]}")
        registrar_status([datetime.now().isoformat(timespec="seconds"), tif.name, v,
                          "converter", "", esperados.get(v, ""), "", "ERRO"])
        return False

    mlin = re.search(r":\s*([\d.,]+)\s+linhas", r.stdout)
    linhas = int(mlin.group(1).replace(".", "").replace(",", "")) if mlin else None
    exp = esperados.get(v, 0)
    if linhas is None:
        status = "CONVERTIDO"
    elif exp and linhas == exp:
        status = "OK"
    elif exp:
        status = "DIVERGENTE"
    else:
        status = "CONVERTIDO"
    logger.info(f"CSV pronto: {tif.stem} | {linhas:,} linhas | {status}")
    registrar_status([datetime.now().isoformat(timespec="seconds"), tif.name, v,
                      "converter", linhas if linhas is not None else "",
                      exp, (linhas - exp) if (linhas is not None and exp) else "", status])
    return True


def ciclo(logger: logging.Logger, limite=None, somente_listar=False, gzip=True):
    arquivos = listar_drive(logger)
    if somente_listar:
        for f in arquivos:
            logger.info("  " + Path(getattr(f, "path", str(f))).name)
        return

    esperados = carregar_esperados()
    novos = convertidos = erros = 0
    for i, f in enumerate(arquivos, 1):
        if limite and i > limite:
            break
        nome = Path(getattr(f, "path", str(f))).name
        try:
            tif, novo = baixar(f, logger)
            novos += int(novo)
            if converter(tif, logger, esperados, gzip):
                convertidos += 1
        except Exception as e:
            erros += 1
            logger.error(f"{nome}: {e}")
            registrar_status([datetime.now().isoformat(timespec="seconds"), nome, "",
                              "download", "", "", "", "ERRO"])
    logger.info(f"ciclo concluido: novos={novos} convertidos={convertidos} erros={erros}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--limite", type=int, default=None, help="processa no maximo N arquivos")
    p.add_argument("--somente-listar", action="store_true")
    p.add_argument("--sem-gzip", action="store_true", help="gera .csv em vez de .csv.gz")
    p.add_argument("--watch", action="store_true", help="roda em loop")
    p.add_argument("--intervalo", type=int, default=1800, help="segundos entre ciclos (1800 = 30 min)")
    args = p.parse_args()

    logger = setup_logger()
    gzip = not args.sem_gzip
    logger.info("=" * 60)
    logger.info("inicio do sincronizador Drive -> CSV")

    if not args.watch:
        ciclo(logger, args.limite, args.somente_listar, gzip)
        return

    while True:
        try:
            ciclo(logger, args.limite, args.somente_listar, gzip)
        except Exception as e:
            logger.error(f"falha no ciclo: {e}")
        logger.info(f"aguardando {args.intervalo}s para o proximo ciclo")
        time.sleep(args.intervalo)


if __name__ == "__main__":
    main()
