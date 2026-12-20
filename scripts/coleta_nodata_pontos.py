#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Coleta os pixels de uso=0 e COS>0 (2025) por municipio, a partir dos TIFs brutos."""

import json
import os
import importlib.util
from pathlib import Path

_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj):
        os.environ["PROJ_LIB"] = _proj
        os.environ["PROJ_DATA"] = _proj

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.windows import Window
from rasterio.features import rasterize

DATA = Path(r"F:\mapbiomas-analise-pixel")
OUT = DATA / "processado"
AGG = OUT / "agregados"
COS_TIF = DATA / "cos" / "2025_soil_soil_organic_carbon_stock_0582a562-7ef9-419c-8d0f-02622b631f6b.tif"
LULC_TIF = DATA / "lulc" / "2025_coverage_coverage-30m-droufo_0582a562-7ef9-419c-8d0f-02622b631f6b.tif"
MUN_SHP = DATA / "BR_Municipios_2025" / "BR_Municipios_2025.shp"
DX, DY = 105, 488
ANO_IDX = 40


def load_targets():
    rows = {}
    for p in sorted(AGG.glob("uf=*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for cd, m in d["municipios"].items():
            n = int(m["n"][ANO_IDX][0])
            if n > 0:
                rows[int(cd)] = {"uf": d["uf"], "n": n}
    return rows


def main():
    targets = load_targets()
    g = gpd.read_file(MUN_SHP)
    g["CD_MUN"] = g["CD_MUN"].astype("int64")
    g = g[g["CD_MUN"].isin(targets.keys())].copy()
    print(f"municipios alvo: {len(g)}; pixels esperados: {sum(v['n'] for v in targets.values()):,}")

    out_rows = []
    with rasterio.open(COS_TIF) as cs, rasterio.open(LULC_TIF) as ls:
        for k, (_, mrow) in enumerate(g.iterrows(), 1):
            cd = int(mrow["CD_MUN"])
            geom = mrow.geometry
            if geom is None or geom.is_empty:
                continue
            minx, miny, maxx, maxy = geom.bounds
            r0, c0 = cs.index(minx, maxy)
            r1, c1 = cs.index(maxx, miny)
            r0 = max(0, min(cs.height - 1, r0)); r1 = max(1, min(cs.height, r1))
            c0 = max(0, min(cs.width - 1, c0)); c1 = max(1, min(cs.width, c1))
            if r1 <= r0 or c1 <= c0:
                continue
            w, h = c1 - c0, r1 - r0
            cwin = Window(c0, r0, w, h)
            cos = cs.read(1, window=cwin)
            uso = ls.read(1, window=Window(c0 + DX, r0 + DY, w, h))
            tr = cs.window_transform(cwin)
            mk = rasterize([(geom, 1)], out_shape=(h, w), transform=tr,
                           fill=0, dtype="uint8").astype(bool)
            inter = mk & (uso == 0) & (cos > 0)
            rr, cc = np.nonzero(inter)
            if rr.size:
                xs, ys = rasterio.transform.xy(tr, rr, cc)
                for x, y, v in zip(xs, ys, cos[inter]):
                    out_rows.append((cd, mrow["NM_MUN"], mrow["SIGLA_UF"], float(x), float(y), int(v)))
            print(f"[{k}/{len(g)}] {mrow['SIGLA_UF']} {mrow['NM_MUN']}: {int(inter.sum())} (esperado {targets[cd]['n']})")

    df = pd.DataFrame(out_rows, columns=["CD_MUN", "NM_MUN", "UF", "lon", "lat", "cos"])
    out = OUT / "figuras" / "nodata_pontos_2025.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, encoding="utf-8")
    print(f"total pontos: {len(df):,} | arquivo: {out}")
    print(df.groupby("UF")["cos"].agg(["count", "mean"]).round(2))


if __name__ == "__main__":
    main()
