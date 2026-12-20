#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Brasil pixel a pixel em Parquet: lulc (41 anos) + COS (41 anos), com
municipio, imediata, intermediaria, UF e bioma.

Grade comum: raster COS (167537 x 144827, EPSG:4326, 30 m).
O lulc e um recorte da mesma grade, deslocado 105 colunas e 488 linhas.

Saidas em F:/mapbiomas-analise-pixel/processado:
  pixel/uf=XX/tile_rRRRRRR_cCCCCCC.parquet
  regioes/XX_municipio.tif, XX_bioma.tif
  legendas/municipios.csv, biomas.csv, ufs.csv
  checkpoints/XX.json
  logs/brasil_pixel.log

Colunas do Parquet:
  CD_MUN (uint32), CD_RGI (uint32), CD_RGINT (uint16), CD_UF (uint8),
  cd_bm (uint8), uso_1985..uso_2025 (uint8), cos_1985..cos_2025 (int16).

Uso:
  python scripts/brasil_pixel_parquet.py --uf SE --max-tiles 2
  python scripts/brasil_pixel_parquet.py --uf SE
  python scripts/brasil_pixel_parquet.py --all
"""

import argparse
import ctypes
import csv
import importlib.util
import json
import logging
import os
import re
import time
from pathlib import Path

# PROJ correto antes das libs geo
_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj):
        os.environ["PROJ_LIB"] = _proj
        os.environ["PROJ_DATA"] = _proj

import geopandas as gpd
import numpy as np
import pandas as pd
import psutil
import pyarrow as pa
import pyarrow.parquet as pq
import rasterio
from rasterio.features import rasterize
from rasterio.windows import Window
from rasterio.windows import transform as window_transform

DATA = Path(r"F:\mapbiomas-analise-pixel")
OUT = DATA / "processado"
LULC_DIR = DATA / "lulc"
COS_DIR = DATA / "cos"
MUN_SHP = DATA / "BR_Municipios_2025" / "BR_Municipios_2025.shp"
IME_SHP = DATA / "BR_RG_Imediatas_2025" / "BR_RG_Imediatas_2025.shp"
INT_SHP = DATA / "BR_RG_Intermediarias_2025" / "BR_RG_Intermediarias_2025.shp"
UF_SHP = DATA / "BR_UF_2025 (2)" / "BR_UF_2025.shp"
BIO_SHP = DATA / "bioma" / "dmRgNtTrBmBr_v2025_dominios_vetor_e250K.shp"

YEARS = list(range(1985, 2026))
TILE = 2048
DX = 105
DY = 488

PIXEL_DIR = OUT / "pixel"


def setup_logger():
    (OUT / "logs").mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("brasil_pixel")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(OUT / "logs" / "brasil_pixel.log", encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


def keep_awake(enabled=True):
    if enabled and os.name == "nt":
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
        except Exception:
            pass


def release_awake(enabled=True):
    if enabled and os.name == "nt":
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        except Exception:
            pass


def files_by_year(folder, suffix):
    out = {}
    for p in folder.glob(f"*{suffix}*.tif"):
        m = re.match(r"(\d{4})_", p.name)
        if m:
            out[int(m.group(1))] = p
    if sorted(out) != YEARS:
        raise RuntimeError(f"anos incompletos em {folder}: {len(out)}")
    return out


def load_vectors(logger):
    logger.info("lendo vetores...")
    mun = gpd.read_file(MUN_SHP).to_crs(4326)
    uf = gpd.read_file(UF_SHP).to_crs(4326)
    bio = gpd.read_file(BIO_SHP).to_crs(4326)

    for col in ["CD_MUN", "CD_RGI", "CD_RGINT", "CD_UF"]:
        mun[col] = pd.to_numeric(mun[col], errors="coerce").fillna(0).astype("int64")
    uf["CD_UF"] = pd.to_numeric(uf["CD_UF"], errors="coerce").fillna(0).astype("int64")

    # LUTs por CD_MUN
    max_cd = int(mun["CD_MUN"].max())
    lut_rgi = np.zeros(max_cd + 1, dtype=np.uint32)
    lut_rgint = np.zeros(max_cd + 1, dtype=np.uint16)
    lut_uf = np.zeros(max_cd + 1, dtype=np.uint8)
    for row in mun[["CD_MUN", "CD_RGI", "CD_RGINT", "CD_UF"]].itertuples(index=False):
        cd = int(row.CD_MUN)
        lut_rgi[cd] = int(row.CD_RGI)
        lut_rgint[cd] = int(row.CD_RGINT)
        lut_uf[cd] = int(row.CD_UF)

    bio_d = bio.dissolve(by="cd_bm", as_index=False)
    logger.info(
        f"vetores: {len(mun)} municipios, {mun['CD_RGI'].nunique()} imediatas, "
        f"{mun['CD_RGINT'].nunique()} intermediarias, {len(uf)} UFs, {len(bio_d)} biomas"
    )
    return mun, uf, bio, bio_d, lut_rgi, lut_rgint, lut_uf


def write_legends(mun, uf, bio):
    d = OUT / "legendas"
    d.mkdir(parents=True, exist_ok=True)
    cols = ["CD_MUN", "NM_MUN", "CD_RGI", "NM_RGI", "CD_RGINT", "NM_RGINT",
            "CD_UF", "NM_UF", "SIGLA_UF", "AREA_KM2"]
    mun[cols].to_csv(d / "municipios.csv", index=False, sep=";", encoding="utf-8-sig")
    uf[["CD_UF", "NM_UF", "SIGLA_UF", "AREA_KM2"]].to_csv(
        d / "ufs.csv", index=False, sep=";", encoding="utf-8-sig")
    bio[["cd_bm", "nm_bm"]].drop_duplicates().sort_values("cd_bm").to_csv(
        d / "biomas.csv", index=False, sep=";", encoding="utf-8-sig")


def build_region(out_path, shapes, dtype, win, transform, logger, rebuild=False):
    if out_path.exists() and not rebuild:
        return
    profile = {
        "driver": "GTiff", "dtype": dtype, "count": 1, "nodata": 0,
        "width": int(win.width), "height": int(win.height),
        "crs": "EPSG:4326", "transform": transform,
        "tiled": True, "blockxsize": 512, "blockysize": 512,
        "compress": "deflate", "BIGTIFF": "IF_SAFER",
    }
    logger.info(f"rasterizando {out_path.name} ({win.width}x{win.height})...")
    with rasterio.open(out_path, "w", **profile) as dst:
        for rr in range(0, int(win.height), 2048):
            rows = min(2048, int(win.height) - rr)
            bw = Window(0, rr, int(win.width), rows)
            bt = window_transform(bw, transform)
            arr = rasterize(
                shapes, out_shape=(rows, int(win.width)), transform=bt,
                fill=0, dtype=dtype,
            )
            dst.write(arr, 1, window=bw)
            if rr % (2048 * 20) == 0:
                logger.info(f"  {out_path.name}: {rr}/{int(win.height)} linhas")
    logger.info(f"regiao pronta: {out_path.name}")


def state_window(geom):
    minx, miny, maxx, maxy = geom.bounds
    res = COS_TRANSFORM.a
    c0 = int(np.floor((minx - COS_TRANSFORM.c) / res)) - 2
    c1 = int(np.ceil((maxx - COS_TRANSFORM.c) / res)) + 2
    r0 = int(np.floor((COS_TRANSFORM.f - maxy) / res)) - 2
    r1 = int(np.ceil((COS_TRANSFORM.f - miny) / res)) + 2
    c0 = max(0, (c0 // TILE) * TILE)
    r0 = max(0, (r0 // TILE) * TILE)
    c1 = min(COS_WIDTH, c1)
    r1 = min(COS_HEIGHT, r1)
    return Window(c0, r0, c1 - c0, r1 - r0)


def process_state(sigla, uf_row, mun, bio_d, lut_rgi, lut_rgint, lut_uf, lulc_paths, cos_paths, args, logger):
    uf_code = int(getattr(uf_row, "CD_UF"))
    done_path = OUT / "checkpoints" / f"{sigla}.json"
    if done_path.exists() and not args.force:
        logger.info(f"[{sigla}] ja concluido; pulando")
        return

    win = state_window(uf_row.geometry)
    state_transform = window_transform(win, COS_TRANSFORM)
    state_mun = mun[mun["CD_UF"] == uf_code]
    if state_mun.empty:
        logger.warning(f"[{sigla}] sem municipios; pulando")
        return

    mun_shapes = [
        (g, int(c)) for g, c in zip(state_mun.geometry, state_mun["CD_MUN"])
        if g is not None and not g.is_empty
    ]
    bio_shapes = [
        (g, int(c)) for g, c in zip(bio_d.geometry, bio_d["cd_bm"])
        if g is not None and not g.is_empty
    ]

    reg_dir = OUT / "regioes"
    reg_dir.mkdir(parents=True, exist_ok=True)
    reg_mun = reg_dir / f"{sigla}_municipio.tif"
    reg_bio = reg_dir / f"{sigla}_bioma.tif"
    build_region(reg_mun, mun_shapes, "uint32", win, state_transform, logger, args.rebuild_regions)
    build_region(reg_bio, bio_shapes, "uint8", win, state_transform, logger, args.rebuild_regions)

    logger.info(f"[{sigla}] janela {win.col_off},{win.row_off} {int(win.width)}x{int(win.height)}")
    pixel_dir = PIXEL_DIR / f"uf={sigla}"
    pixel_dir.mkdir(parents=True, exist_ok=True)

    lulc_srcs = [rasterio.open(lulc_paths[y]) for y in YEARS]
    cos_srcs = [rasterio.open(cos_paths[y]) for y in YEARS]
    region_mun = rasterio.open(reg_mun)
    region_bio = rasterio.open(reg_bio)

    processed = 0
    rows_total = 0
    t0 = time.time()
    try:
        r = int(win.row_off)
        stop = False
        while r < win.row_off + win.height and not stop:
            h = min(TILE, int(win.row_off + win.height - r))
            c = int(win.col_off)
            while c < win.col_off + win.width:
                w = min(TILE, int(win.col_off + win.width - c))
                out = pixel_dir / f"tile_r{r:06d}_c{c:06d}.parquet"
                if out.exists():
                    c += TILE
                    continue

                loc = Window(c - win.col_off, r - win.row_off, w, h)
                mun_t = region_mun.read(1, window=loc)
                mask = mun_t > 0
                if not mask.any():
                    c += TILE
                    continue

                bio_t = region_bio.read(1, window=loc)
                mun_v = mun_t[mask]
                n = int(mun_v.size)

                cols = {
                    "CD_MUN": pa.array(mun_v, type=pa.uint32()),
                    "CD_RGI": pa.array(lut_rgi[mun_v], type=pa.uint32()),
                    "CD_RGINT": pa.array(lut_rgint[mun_v], type=pa.uint16()),
                    "CD_UF": pa.array(lut_uf[mun_v], type=pa.uint8()),
                    "cd_bm": pa.array(bio_t[mask], type=pa.uint8()),
                }

                lwin = Window(c + DX, r + DY, w, h)
                cwin = Window(c, r, w, h)
                for i, y in enumerate(YEARS):
                    a = lulc_srcs[i].read(1, window=lwin)
                    cols[f"uso_{y}"] = pa.array(a[mask], type=pa.uint8())
                for i, y in enumerate(YEARS):
                    a = cos_srcs[i].read(1, window=cwin)
                    cols[f"cos_{y}"] = pa.array(a[mask], type=pa.int16())

                table = pa.table(cols)
                tmp = out.with_name(out.name + ".tmp")
                pq.write_table(table, tmp, compression="zstd", use_dictionary=True)
                os.replace(tmp, out)

                processed += 1
                rows_total += n
                if processed % 5 == 0 or processed == 1:
                    el = time.time() - t0
                    logger.info(
                        f"[{sigla}] tile {r},{c} | {n:,} px | total {rows_total:,} | "
                        f"{processed} tiles | {el/60:.1f} min"
                    )
                keep_awake(not args.no_keep_awake)

                if args.max_tiles and processed >= args.max_tiles:
                    stop = True
                    break
                c += TILE
            r += TILE

        if not args.max_tiles:
            done_path.parent.mkdir(parents=True, exist_ok=True)
            elapsed = time.time() - t0
            done_path.write_text(json.dumps({
                "status": "done", "uf": sigla, "rows": rows_total,
                "tiles": processed, "elapsed_s": round(elapsed, 1),
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            logger.info(f"[{sigla}] CONCLUIDO: {rows_total:,} pixels, {processed} tiles, {elapsed/60:.1f} min")
        else:
            logger.info(f"[{sigla}] piloto: {rows_total:,} pixels, {processed} tiles")
    finally:
        for s in lulc_srcs + cos_srcs:
            s.close()
        region_mun.close()
        region_bio.close()


def main():
    global COS_TRANSFORM, COS_WIDTH, COS_HEIGHT, TILE
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--uf", help="sigla da UF (ex.: SE)")
    p.add_argument("--all", action="store_true", help="processa as 27 UFs")
    p.add_argument("--tile", type=int, default=2048)
    p.add_argument("--max-tiles", type=int, default=None, help="limite por UF (piloto)")
    p.add_argument("--rebuild-regions", action="store_true")
    p.add_argument("--force", action="store_true", help="refaz UF mesmo com checkpoint")
    p.add_argument("--no-keep-awake", action="store_true")
    args = p.parse_args()
    TILE = args.tile

    OUT.mkdir(parents=True, exist_ok=True)
    PIXEL_DIR.mkdir(parents=True, exist_ok=True)
    for d in ["regioes", "checkpoints", "logs", "legendas"]:
        (OUT / d).mkdir(parents=True, exist_ok=True)

    logger = setup_logger()
    logger.info("=" * 70)
    logger.info("inicio do processamento Brasil pixel a pixel")

    # referencia COS
    cos0 = rasterio.open(files_by_year(COS_DIR, "soil_soil_organic_carbon_stock")[1985])
    COS_TRANSFORM = cos0.transform
    COS_WIDTH, COS_HEIGHT = cos0.width, cos0.height
    cos0.close()
    lulc_paths = files_by_year(LULC_DIR, "coverage_coverage")
    cos_paths = files_by_year(COS_DIR, "soil_soil_organic_carbon_stock")
    lulc0 = rasterio.open(lulc_paths[1985])
    dx = int(round((COS_TRANSFORM.c - lulc0.transform.c) / lulc0.transform.a))
    dy = int(round((lulc0.transform.f - COS_TRANSFORM.f) / lulc0.transform.a))
    lulc0.close()
    logger.info(f"grade COS {COS_WIDTH}x{COS_HEIGHT} | lulc offset dx={dx} dy={dy}")
    if abs(dx - DX) > 0 or abs(dy - DY) > 0:
        logger.warning(f"offsets calculados {dx},{dy} diferem de {DX},{DY}; usando calculados")
        globals()["DX"], globals()["DY"] = dx, dy

    mun, uf, bio, bio_d, lut_rgi, lut_rgint, lut_uf = load_vectors(logger)
    write_legends(mun, uf, bio)

    lock = OUT / "locks" / "brasil_pixel.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists():
        try:
            pid = int(lock.read_text().strip())
            if psutil.pid_exists(pid):
                logger.info(f"ja existe processo ativo (PID {pid}); saindo")
                return
        except Exception:
            pass
        lock.unlink(missing_ok=True)
    lock.write_text(str(os.getpid()))

    try:
        if args.all:
            for row in uf.sort_values("SIGLA_UF").itertuples(index=False):
                process_state(row.SIGLA_UF, row, mun, bio_d, lut_rgi, lut_rgint, lut_uf,
                              lulc_paths, cos_paths, args, logger)
        elif args.uf:
            rows = uf[uf["SIGLA_UF"] == args.uf.upper()]
            if rows.empty:
                raise SystemExit(f"UF nao encontrada: {args.uf}")
            process_state(args.uf.upper(), rows.iloc[0], mun, bio_d,
                          lut_rgi, lut_rgint, lut_uf, lulc_paths, cos_paths, args, logger)
        else:
            raise SystemExit("use --uf SE ou --all")
    finally:
        release_awake(not args.no_keep_awake)
        lock.unlink(missing_ok=True)
        logger.info("fim")


if __name__ == "__main__":
    main()
