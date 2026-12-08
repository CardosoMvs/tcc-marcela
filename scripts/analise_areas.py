#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Compara as areas do Parana:
  - soma de AREA_KM2 dos municipios (IBGE, shapefile)
  - pixels do raster de municipios x 819 m2 (constante usada no dashboard)
  - area exata dos pixels da grade EPSG:4326 (geodesica, por latitude)
  - area da mascara valida do raster de cobertura (MapBiomas)
  - area informada pela plataforma MapBiomas (19.929.426 ha)

Gera analise_areas.csv com a comparacao por municipio.
"""

import csv
import importlib.util
import os
from pathlib import Path

_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj):
        os.environ["PROJ_LIB"] = _proj
        os.environ["PROJ_DATA"] = _proj

import geopandas as gpd
import numpy as np
import rasterio
from pyproj import Geod
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parent.parent
MUN_RASTER = ROOT / "rasterizado" / "03_municipios_30m.tif"
BASE_RASTER = next((ROOT / "raster").glob("*.tif"))
SHP = ROOT / "shp" / "PR_Municipios_2025.shp"
LEG_MUN = ROOT / "rasterizado" / "03_municipios_legenda.csv"
OUT = ROOT / "analise_areas.csv"
PLATAFORMA_HA = 19_929_426.0
CONSTANTE_M2 = 819.0  # usada hoje no dashboard


def areas_por_linha(transform, height, geod):
    """Area geodesica (m2) de uma celula em cada linha da grade."""
    res = transform.a
    lat_topo = transform.f
    e = transform.e  # negativo
    lon0, lon1 = 0.0, res
    out = np.empty(height, dtype=np.float64)
    for r in range(height):
        lat0 = lat_topo + r * e
        lat1 = lat_topo + (r + 1) * e
        lons = [lon0, lon1, lon1, lon0]
        lats = [lat0, lat0, lat1, lat1]
        out[r] = abs(geod.polygon_area_perimeter(lons, lats)[0])
    return out


def main():
    # areas oficiais por municipio (shapefile) e nomes/valores do raster
    gdf = gpd.read_file(SHP)
    area_km2_por_nome = dict(zip(gdf["NM_MUN"].str.strip(), gdf["AREA_KM2"]))
    nomes, valores = {}, {}
    with open(LEG_MUN, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f, delimiter=";"):
            v = int(row["valor_pixel"])
            nomes[v] = row["classe"]
            valores[row["classe"].strip()] = v

    with rasterio.open(MUN_RASTER) as mun_src, rasterio.open(BASE_RASTER) as base_src:
        assert mun_src.transform.almost_equals(base_src.transform)
        assert mun_src.crs == base_src.crs
        height, width = mun_src.height, mun_src.width
        geod = Geod(ellps="WGS84")
        row_area = areas_por_linha(mun_src.transform, height, geod)

        counts = np.zeros(400, dtype=np.int64)
        area_exata_m2 = np.zeros(400, dtype=np.float64)
        base_count = 0
        base_area_m2 = 0.0
        bloco = 1024

        for r0 in range(0, height, bloco):
            rows = min(bloco, height - r0)
            win = Window(0, r0, width, rows)
            mun = mun_src.read(1, window=win)
            base = base_src.read(1, window=win)
            peso = row_area[r0:r0 + rows][:, None]

            valid = mun > 0
            counts += np.bincount(mun[valid], minlength=400)
            area_exata_m2 += np.bincount(
                mun[valid].astype(np.int64),
                weights=(peso * valid)[valid],
                minlength=400,
            )

            bvalid = base > 0
            base_count += int(bvalid.sum())
            base_area_m2 += float((peso * bvalid).sum())

    total_px = int(counts[1:].sum())
    total_const_ha = total_px * CONSTANTE_M2 / 10000.0
    total_exato_ha = float(area_exata_m2[1:].sum()) / 10000.0
    base_area_ha = base_area_m2 / 10000.0
    area_shape_ha = sum(float(a) for a in area_km2_por_nome.values()) * 100.0

    print("=== TOTAIS (ha) ===")
    print(f"Plataforma MapBiomas : {PLATAFORMA_HA:>14,.0f}")
    print(f"Shapefile (AREA_KM2) : {area_shape_ha:>14,.0f}")
    print(f"Raster x 819 m2      : {total_const_ha:>14,.0f}")
    print(f"Raster area exata    : {total_exato_ha:>14,.0f}")
    print(f"Mascara cobertura    : {base_area_ha:>14,.0f}")
    print()
    print(f"Pixels municipios    : {total_px:>14,}")
    print(f"Pixels cobertura     : {base_count:>14,}")
    print(f"Area media/pixel mun : {area_exata_m2[1:].sum()/total_px:>14.2f} m2")
    print(f"Area media/pixel cob : {base_area_m2/base_count:>14.2f} m2")
    print()
    print("=== DIFERENCAS RELATIVAS AO SHAPEFILE ===")
    for nome, val in [
        ("Plataforma", PLATAFORMA_HA),
        ("Constante 819", total_const_ha),
        ("Area exata", total_exato_ha),
        ("Cobertura", base_area_ha),
    ]:
        print(f"{nome:<14}: {val - area_shape_ha:>+12,.0f} ha  ({100*(val/area_shape_ha-1):+.3f}%)")

    # por municipio
    linhas = []
    for v in sorted(valores.values()):
        nome = nomes[v]
        shape_ha = float(area_km2_por_nome.get(nome, 0)) * 100.0
        n = int(counts[v])
        const_ha = n * CONSTANTE_M2 / 10000.0
        exato_ha = float(area_exata_m2[v]) / 10000.0
        dif = exato_ha - shape_ha
        rel = 100.0 * (exato_ha / shape_ha - 1.0) if shape_ha else np.nan
        linhas.append([v, nome, shape_ha, n, const_ha, exato_ha, dif, rel])

    linhas.sort(key=lambda x: abs(x[6]), reverse=True)
    with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["valor", "municipio", "shapefile_ha", "pixels",
                    "constante_819_ha", "area_exata_ha",
                    "dif_exata_menos_shapefile_ha", "dif_rel_pct"])
        w.writerows(linhas)

    print(f"\nMaiores diferencas absolutas (exata - shapefile):")
    for l in linhas[:8]:
        print(f"  {l[1]:<32} {l[6]:+12,.0f} ha  ({l[7]:+.2f}%)")
    print(f"\nCSV: {OUT}")


if __name__ == "__main__":
    main()
