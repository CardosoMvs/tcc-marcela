#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Converte os GeoTIFFs exportados pelo GEE (um por municipio) em CSV
pixel a pixel, com municipio, imediata, intermediaria e as series
de uso e carbono de 1985 a 2025 (uma coluna por ano).

Os GeoTIFFs devem ter 3 + 2*N bandas, nesta ordem:
  1 municipio, 2 imediata, 3 intermediaria,
  4..(3+N)        uso_<ano>      (valor cru da classe, MapBiomas C11)
  (4+N)..(3+2N)   carbono_<ano>  (valor cru do raster, Solo C4)

Os valores sao gravados exatamente como estao nas bandas do GeoTIFF:
sem reescala, sem reclassificacao e preservando o tipo de cada banda
(inteiro ou decimal, conforme o asset de origem).

Uso:
    python scripts/gee_tif_to_csv.py --entrada gee_export --saida csv
    python scripts/gee_tif_to_csv.py --entrada gee_export --saida csv --com-nomes
    python scripts/gee_tif_to_csv.py --entrada gee_export --saida csv --gzip
    python scripts/gee_tif_to_csv.py --entrada gee_export --saida csv --xy

Saida:
    csv/municipio_001_Abatia.csv ...
    csv/_qc.csv (conferencia: pixels exportados x pixels esperados na legenda)

Formato: uma linha por pixel. Exemplo de cabecalho:
    municipio;imediata;intermediaria;uso_1985;...;uso_2025;carbono_1985;...;carbono_2025
"""

import argparse
import csv
import gzip
import importlib.util
import os
import re
import unicodedata
from pathlib import Path

# Contorna o PROJ_LIB antigo do PostgreSQL instalado nesta maquina.
_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj):
        os.environ["PROJ_LIB"] = _proj
        os.environ["PROJ_DATA"] = _proj

import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parent.parent
LEGEND_DIR = ROOT / "rasterizado"
LEG_MUN = LEGEND_DIR / "03_municipios_legenda.csv"
LEG_IME = LEGEND_DIR / "02_imediatas_legenda.csv"
LEG_INT = LEGEND_DIR / "01_intermediarias_legenda.csv"


def slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    t = "".join(ch if ch.isalnum() else "_" for ch in t)
    return "_".join(p for p in t.split("_") if p)


def load_regional(path: Path):
    """Retorna (dict valor->nome, dict valor->n_pixels)."""
    nomes, counts = {}, {}
    with open(path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f, delimiter=";"):
            v = int(row["valor_pixel"])
            nomes[v] = row["classe"]
            counts[v] = int(row.get("n_pixels", 0))
    return nomes, counts


def lookup_array(nomes: dict, tamanho: int) -> np.ndarray:
    arr = np.empty(tamanho, dtype=object)
    arr[:] = ""
    for k, v in nomes.items():
        if 0 <= k < tamanho:
            arr[k] = v
    return arr


def detectar_municipio(src, nome_arquivo: str):
    """Valor do municipio a partir do nome do arquivo e/ou dos dados."""
    v_arquivo = None
    m = re.search(r"mun_(\d{1,3})_", nome_arquivo)
    if m:
        v_arquivo = int(m.group(1))

    amostra = src.read(
        1,
        out_shape=(min(1024, src.height), min(1024, src.width)),
        resampling=rasterio.enums.Resampling.nearest,
    )
    vals, cnts = np.unique(amostra[amostra > 0], return_counts=True)
    v_dados = int(vals[np.argmax(cnts)]) if len(vals) else None

    if v_dados is not None and v_arquivo is not None and v_arquivo != v_dados:
        print(f"  [aviso] nome diz {v_arquivo}, amostra diz {v_dados}; usando o nome")
    return v_arquivo if v_arquivo is not None else v_dados


def montar_cabecalho(com_nomes: bool, xy: bool, anos):
    cols = ["municipio"]
    if com_nomes:
        cols.append("municipio_nome")
    cols.append("imediata")
    if com_nomes:
        cols.append("imediata_nome")
    cols.append("intermediaria")
    if com_nomes:
        cols.append("intermediaria_nome")
    cols += [f"uso_{a}" for a in anos]
    cols += [f"carbono_{a}" for a in anos]
    if xy:
        cols += ["x", "y"]
    return cols


def converter_arquivo(tif: Path, out_dir: Path, args, nomes_mun, nomes_ime, nomes_int,
                      cabecalho_escrito, anos):
    n_anos = len(anos)
    n_min = 3 + 2 * n_anos

    with rasterio.open(tif) as src:
        if src.count < n_min:
            raise RuntimeError(
                f"{tif.name}: esperado {n_min} bandas ({anos[0]}..{anos[-1]}), "
                f"encontrado {src.count}. Confira --ano-inicio/--ano-fim."
            )

        v = detectar_municipio(src, tif.name)
        if v is None:
            print(f"  [ignorado] {tif.name}: nenhum pixel de municipio")
            return None
        nome_mun = nomes_mun.get(v, str(v))
        ext = ".csv.gz" if args.gzip else ".csv"
        destino = out_dir / f"municipio_{v:03d}_{slug(nome_mun)}{ext}"

        n_cols = len(montar_cabecalho(args.com_nomes, args.xy, anos))
        # limita o bloco para o DataFrame ficar em ~120 MB (8 bytes/valor)
        max_px = max(1, int(120_000_000 / (n_cols * 8)))
        bloco = max(16, min(args.bloco, max_px // max(src.width, 1)))

        tem_nomes = args.com_nomes
        arr_mun = lookup_array(nomes_mun, 401)
        arr_ime = lookup_array(nomes_ime, 31)
        arr_int = lookup_array(nomes_int, 10)

        primeira_parte = v not in cabecalho_escrito
        modo = "wt" if primeira_parte else "at"
        n_total = 0
        t = src.transform

        abrir = gzip.open if args.gzip else open
        kw = {"encoding": "utf-8", "newline": ""}
        with abrir(destino, modo, **kw) as f:
            for row_off in range(0, src.height, bloco):
                rows = min(bloco, src.height - row_off)
                win = Window(0, row_off, src.width, rows)

                # le banda a banda para preservar o dtype de cada uma
                mun = src.read(1, window=win)
                mask = mun == v
                if not mask.any():
                    continue

                rr, cc = np.nonzero(mask)
                mun_v = mun[mask].astype(np.int32)
                ime_v = src.read(2, window=win)[mask].astype(np.int32)
                int_v = src.read(3, window=win)[mask].astype(np.int32)

                dados = {}
                dados["municipio"] = mun_v
                if tem_nomes:
                    dados["municipio_nome"] = arr_mun[mun_v]
                dados["imediata"] = ime_v
                if tem_nomes:
                    dados["imediata_nome"] = arr_ime[np.clip(ime_v, 0, 30)]
                dados["intermediaria"] = int_v
                if tem_nomes:
                    dados["intermediaria_nome"] = arr_int[np.clip(int_v, 0, 9)]

                for j, ano in enumerate(anos):
                    # uso e sempre codigo inteiro -> grava como inteiro
                    dados[f"uso_{ano}"] = src.read(4 + j, window=win)[mask].astype(np.int32)
                for j, ano in enumerate(anos):
                    # carbono: valor cru, dtype nativo (int ou float, conforme o asset)
                    dados[f"carbono_{ano}"] = src.read(4 + n_anos + j, window=win)[mask]

                if args.xy:
                    linhas_glob = rr + row_off
                    dados["x"] = np.round(
                        t.c + (cc + 0.5) * t.a + (linhas_glob + 0.5) * t.b, 7
                    )
                    dados["y"] = np.round(
                        t.f + (cc + 0.5) * t.d + (linhas_glob + 0.5) * t.e, 7
                    )

                df = pd.DataFrame(dados)
                df.to_csv(
                    f,
                    sep=args.sep,
                    index=False,
                    header=primeira_parte and n_total == 0,
                    lineterminator="\n",
                    # Float32 -> "75" em vez de "75.0"; decimais reais ficam
                    float_format="%.10g",
                )
                n_total += len(df)

        if n_total == 0:
            if primeira_parte:
                destino.unlink(missing_ok=True)
            print(f"  [vazio] {tif.name}: nenhum pixel do municipio {v}")
            return None

        cabecalho_escrito.add(v)
        print(f"  {tif.name} -> {destino.name}: {n_total:,} linhas")
        return {"v": v, "nome": nome_mun, "linhas": n_total, "arquivo": tif.name}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--entrada", default="gee_export", help="pasta com os .tif exportados")
    p.add_argument("--saida", default="csv", help="pasta de saida dos CSV")
    p.add_argument("--ano-inicio", type=int, default=1985)
    p.add_argument("--ano-fim", type=int, default=2025)
    p.add_argument("--sep", default=";", help="separador (padrao ';')")
    p.add_argument("--com-nomes", action="store_true",
                   help="inclui nomes de municipio/imediata/intermediaria")
    p.add_argument("--xy", action="store_true", help="inclui coordenada do centro do pixel")
    p.add_argument("--gzip", action="store_true", help="grava .csv.gz")
    p.add_argument("--bloco", type=int, default=1024, help="linhas por bloco de leitura")
    p.add_argument("--limite", type=int, default=None, help="processa no maximo N arquivos")
    p.add_argument("--sem-qc", action="store_true", help="nao grava o _qc.csv")
    args = p.parse_args()

    anos = list(range(args.ano_inicio, args.ano_fim + 1))
    if not anos:
        raise SystemExit("Intervalo de anos invalido")

    entrada = Path(args.entrada)
    if not entrada.is_absolute():
        entrada = ROOT / entrada
    saida = Path(args.saida)
    if not saida.is_absolute():
        saida = ROOT / saida
    saida.mkdir(parents=True, exist_ok=True)

    if entrada.is_file():
        tifs = [entrada]
    else:
        tifs = sorted(set(entrada.rglob("*.tif")) | set(entrada.rglob("*.tiff")))
    if not tifs:
        raise SystemExit(f"Nenhum .tif encontrado em {entrada}")
    if args.limite:
        tifs = tifs[: args.limite]

    nomes_mun, counts_mun = load_regional(LEG_MUN)
    nomes_ime, _ = load_regional(LEG_IME)
    nomes_int, _ = load_regional(LEG_INT)

    n_cols = len(montar_cabecalho(args.com_nomes, args.xy, anos))
    print(f"Anos: {anos[0]}..{anos[-1]} ({len(anos)} anos)")
    print(f"Arquivos: {len(tifs)} | saida: {saida}")
    print(f"Colunas por linha: {n_cols}"
          f"{' | com nomes' if args.com_nomes else ''}"
          f"{' | gzip' if args.gzip else ''}")

    cabecalho_escrito = set()
    resultados = []
    for i, tif in enumerate(tifs, 1):
        print(f"[{i}/{len(tifs)}] {tif.name}")
        try:
            r = converter_arquivo(
                tif, saida, args, nomes_mun, nomes_ime, nomes_int,
                cabecalho_escrito, anos,
            )
            if r:
                resultados.append(r)
        except Exception as e:  # segue nos demais arquivos
            print(f"  [erro] {tif.name}: {e}")

    # ---------------- QC ----------------
    if not args.sem_qc:
        qc_path = saida / "_qc.csv"
        linhas = []
        total_exp = total_obt = 0
        for v in sorted(counts_mun):
            nome = nomes_mun[v]
            exp = counts_mun[v]
            obt = sum(r["linhas"] for r in resultados if r["v"] == v)
            total_exp += exp
            total_obt += obt
            dif = obt - exp
            if obt == 0:
                status = "AUSENTE"
            elif dif == 0:
                status = "OK"
            else:
                status = "DIVERGENTE"
            linhas.append([v, nome, exp, obt, dif, status])

        with open(qc_path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["municipio", "nome", "pixels_esperados", "pixels_exportados",
                        "diferenca", "status"])
            w.writerows(linhas)

        print("\n--- QC ---")
        print(f"Pixels esperados (legenda): {total_exp:,}")
        print(f"Pixels exportados:          {total_obt:,}")
        print(f"Diferenca:                  {total_obt - total_exp:,}")
        print(f"Municipios OK: {sum(1 for l in linhas if l[-1] == 'OK')}/{len(linhas)}")
        print(f"Relatorio: {qc_path}")


if __name__ == "__main__":
    main()
