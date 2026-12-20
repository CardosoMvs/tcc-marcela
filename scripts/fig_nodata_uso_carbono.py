#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Figura: onde ha COS > 0 em pixels com uso = 0 (nodata da Colecao 11).

Tres mapas:
  A) localizacao nacional dos municipios com a interseção;
  B) uso nodata no recorte do maior agrupamento (Pantanal/MT);
  C) COS nos pixels de uso 0 com COS > 0 no mesmo recorte.

Saida: F:/mapbiomas-analise-pixel/processado/figuras/nodata_uso_carbono_2025.png
"""

import json
import os
import importlib.util
from pathlib import Path
from collections import defaultdict

_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj):
        os.environ["PROJ_LIB"] = _proj
        os.environ["PROJ_DATA"] = _proj

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, BoundaryNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
import geopandas as gpd
import rasterio
from rasterio.windows import Window
from rasterio.features import rasterize
from rasterio.transform import array_bounds
from shapely.geometry import box

DATA = Path(r"F:\mapbiomas-analise-pixel")
OUT = DATA / "processado"
AGG = OUT / "agregados"
FIG = OUT / "figuras"
COS_TIF = DATA / "cos" / "2025_soil_soil_organic_carbon_stock_0582a562-7ef9-419c-8d0f-02622b631f6b.tif"
LULC_TIF = DATA / "lulc" / "2025_coverage_coverage-30m-droufo_0582a562-7ef9-419c-8d0f-02622b631f6b.tif"
MUN_SHP = DATA / "BR_Municipios_2025" / "BR_Municipios_2025.shp"
UF_SHP = DATA / "BR_UF_2025 (2)" / "BR_UF_2025.shp"
DX, DY = 105, 488
ANO_IDX = 40  # 2025

COS_COLORS = ["#ffffe5", "#fff7bc", "#fee391", "#fec44f", "#fe9929",
              "#ec7014", "#cc4c02", "#993404", "#662506"]
CMAP_COS = LinearSegmentedColormap.from_list("cos", COS_COLORS, N=256)

# recorte do maior agrupamento (Pantanal / MT)
LEFT, RIGHT, BOTTOM, TOP = -59.0, -57.4, -16.8, -15.5


def load_municipios():
    """Municipios com n[2025][0] > 0 nos agregados."""
    rows = {}
    for p in sorted(AGG.glob("uf=*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for cd, m in d["municipios"].items():
            n = int(m["n"][ANO_IDX][0])
            s = float(m["s"][ANO_IDX][0])
            a = float(m["a"][ANO_IDX][0])
            f = float(m["f"])
            if n > 0:
                rows[int(cd)] = {
                    "uf": d["uf"],
                    "n": n,
                    "cos": s / n,
                    "area_uso0": a * f,
                    "area_valid": n * f,
                }
    return rows


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    muns = load_municipios()
    n_total = sum(r["n"] for r in muns.values())
    s_total = sum(r["n"] * r["cos"] for r in muns.values())
    area_valid = sum(r["area_valid"] for r in muns.values())
    cos_total = s_total / n_total
    print(f"municipios: {len(muns)} | pixels: {n_total:,} | area valida: {area_valid:,.0f} ha | COS: {cos_total:.2f}")

    # ------------------------------------------------------------------ recorte
    with rasterio.open(COS_TIF) as cs, rasterio.open(LULC_TIF) as ls:
        r0, c0 = cs.index(LEFT, TOP)
        r1, c1 = cs.index(RIGHT, BOTTOM)
        cwin = Window(c0, r0, c1 - c0, r1 - r0)
        cos = cs.read(1, window=cwin)
        left, bottom, right, top = array_bounds(cwin.height, cwin.width, cs.window_transform(cwin))
        uso = ls.read(1, window=Window(c0 + DX, r0 + DY, cwin.width, cwin.height))

    g = gpd.read_file(MUN_SHP)
    bb = box(LEFT, BOTTOM, RIGHT, TOP)
    zoom_g = g[g.intersects(bb)].copy()
    shapes = [(geom, 1) for geom in zoom_g.geometry if geom is not None and not geom.is_empty]
    tr = rasterio.transform.from_bounds(left, bottom, right, top, cwin.width, cwin.height)
    mun_mask = rasterize(shapes, out_shape=uso.shape, transform=tr,
                         fill=0, dtype="uint8").astype(bool)

    m0 = (uso == 0) & mun_mask
    inter = m0 & (cos > 0)
    rr, cc = np.nonzero(inter)
    xs, ys = rasterio.transform.xy(tr, rr, cc)
    xs = np.asarray(xs)
    ys = np.asarray(ys)
    cosv = cos[inter].astype(float)
    print(f"recorte: uso0={int(m0.sum()):,} | inter={int(inter.sum()):,} | COS medio={cosv.mean():.2f}")

    # ------------------------------------------------------------- painel A
    gpts = g[g["CD_MUN"].astype("int64").isin(muns.keys())].copy()
    gpts["n"] = gpts["CD_MUN"].astype("int64").map(lambda c: muns[int(c)]["n"])
    gpts["cos"] = gpts["CD_MUN"].astype("int64").map(lambda c: muns[int(c)]["cos"])
    gpts["rep"] = gpts.geometry.representative_point()
    gpts = gpd.GeoDataFrame(gpts.drop(columns="geometry"), geometry="rep", crs=g.crs).to_crs(5880)
    uf = gpd.read_file(UF_SHP).to_crs(5880)

    fig = plt.figure(figsize=(18.5, 15.5), facecolor="white")
    gs = fig.add_gridspec(2, 2, width_ratios=[1.02, 1], height_ratios=[1, 1],
                          left=0.035, right=0.975, top=0.88, bottom=0.075,
                          wspace=0.06, hspace=0.14)

    axA = fig.add_subplot(gs[:, 0])
    uf.plot(ax=axA, facecolor="#f6f4ee", edgecolor="#bdb8ad", linewidth=0.45, zorder=1)
    n_max = max(m["n"] for m in muns.values())
    sizes = 18 + 260 * np.sqrt(gpts["n"] / n_max)
    axA.scatter(gpts.geometry.x, gpts.geometry.y, s=sizes, c="#a50f15",
                edgecolors="white", linewidths=0.5, alpha=0.85, zorder=3)
    # recorte B/C
    zb = gpd.GeoSeries([box(LEFT, BOTTOM, RIGHT, TOP)], crs=4326).to_crs(5880).iloc[0]
    axA.add_patch(Rectangle((zb.bounds[0], zb.bounds[1]), zb.bounds[2] - zb.bounds[0],
                            zb.bounds[3] - zb.bounds[1], fill=False, edgecolor="#252525",
                            linewidth=1.6, linestyle=(0, (4, 2)), zorder=5))
    axA.annotate("recorte B/C", xy=(zb.bounds[2], zb.bounds[3]),
                 xytext=(6, 6), textcoords="offset points", fontsize=9, color="#252525")
    # rotulos
    for cd, dx, dy in [(5102504, 8, -12), (5106828, 8, 8), (3138625, 8, -12), (1506708, -10, 10)]:
        row = gpts[gpts["CD_MUN"].astype("int64") == cd]
        if row.empty:
            continue
        pt = row.geometry.iloc[0]
        axA.annotate(row["NM_MUN"].iloc[0], xy=(pt.x, pt.y), xytext=(dx, dy),
                     textcoords="offset points", fontsize=9, color="#252525",
                     bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.75),
                     zorder=6)
    axA.set_aspect("equal")
    axA.set_axis_off()
    axA.set_title("A · Localização", loc="left", fontsize=15, fontweight="bold", pad=10)
    axA.text(0, 1.005, "Um círculo por município com pixels de uso 0 e COS > 0; tamanho = nº de pixels",
             transform=axA.transAxes, fontsize=9, color="#555", va="bottom")
    # legenda de tamanho
    handles = []
    for nlab in [10, 100, 1000, 6000]:
        s = 18 + 260 * np.sqrt(nlab / n_max)
        handles.append(Line2D([0], [0], marker="o", color="none", markerfacecolor="#a50f15",
                              markeredgecolor="white", markersize=np.sqrt(s), label=f"{nlab:,} px"))
    axA.legend(handles=handles, loc="lower right", frameon=False, fontsize=8.5,
               title="nº de pixels", title_fontsize=8.5, labelspacing=0.9, handletextpad=0.6)
    name_by_cd = dict(zip(g["CD_MUN"].astype("int64"), g["NM_MUN"]))
    top = sorted(muns.items(), key=lambda kv: -kv[1]["n"])[:6]
    lines = ["Municípios com mais pixels (uso 0 + COS > 0):"]
    for cd, r in top:
        lines.append(f"• {name_by_cd.get(cd, cd)} — {r['n']:,} px ({r['cos']:.1f} t/ha)"
                     .replace(",", "."))
    axA.text(0.01, 0.01, "\n".join(lines), transform=axA.transAxes, fontsize=8.4,
             va="bottom", color="#333",
             bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#e2e0d9", alpha=0.93))

    # ------------------------------------------------------------- painel B/C
    axB = fig.add_subplot(gs[0, 1])
    axC = fig.add_subplot(gs[1, 1])
    for ax in (axB, axC):
        zoom_g.boundary.plot(ax=ax, color="#7f7f7f", linewidth=0.55, zorder=4)
        ax.set_xlim(LEFT, RIGHT)
        ax.set_ylim(BOTTOM, TOP)
        ax.set_aspect(1 / np.cos(np.deg2rad((BOTTOM + TOP) / 2)))
        ax.set_axis_off()

    # B: mascara de uso 0
    rr0, cc0 = np.nonzero(m0 & ~inter)
    xs0, ys0 = rasterio.transform.xy(tr, rr0, cc0)
    axB.set_facecolor("#fbfaf7")
    axB.scatter(xs0, ys0, s=1.6, c="#9e9e9e", linewidths=0, zorder=2,
                label="uso 0, sem COS")
    axB.scatter(xs, ys, s=1.7, c="#cc4c02", linewidths=0, zorder=3,
                label="uso 0, com COS > 0")
    axB.set_title("B · Uso nodata — Pantanal/MT", loc="left", fontsize=15, fontweight="bold", pad=8)
    axB.legend(loc="lower right", fontsize=8, frameon=True, framealpha=0.92,
               borderpad=0.5, labelspacing=0.4, handletextpad=0.5)
    axB.text(0.005, 0.02, f"{int(m0.sum()):,} px de uso 0\n{int(inter.sum()):,} px com COS > 0".replace(",", "."),
             transform=axB.transAxes, fontsize=9, color="#333",
             bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="#ddd", alpha=0.9))

    # C: COS na interseção
    axC.set_facecolor("#fbfaf7")
    axC.scatter(xs0, ys0, s=0.7, c="#bdbdbd", linewidths=0, alpha=0.5, zorder=2)
    sc = axC.scatter(xs, ys, c=cosv, s=1.6, cmap=CMAP_COS, vmin=0, vmax=80,
                     linewidths=0, alpha=0.95, zorder=3)
    axC.set_title("C · Carbono — uso 0 com COS > 0", loc="left",
                  fontsize=15, fontweight="bold", pad=8)
    cb = fig.colorbar(sc, ax=axC, orientation="horizontal", fraction=0.045, pad=0.02,
                      aspect=35, ticks=[0, 20, 40, 60, 80])
    cb.set_label("COS (t/ha)", fontsize=9)
    cb.ax.tick_params(labelsize=8)
    cb.outline.set_linewidth(0.5)

    # rotulos dos municipios no recorte
    for nm, ddx, ddy in [("Cáceres", 5, 5), ("Porto Esperidião", -10, -12),
                         ("Glória D'Oeste", 5, -11), ("Curvelândia", 5, 5),
                         ("Barra do Bugres", 5, 5), ("Porto Estrela", 5, -11)]:
        row = zoom_g[zoom_g["NM_MUN"] == nm]
        if row.empty:
            continue
        p = row.geometry.representative_point().iloc[0]
        for ax in (axB, axC):
            ax.annotate(nm, xy=(p.x, p.y), xytext=(ddx, ddy), textcoords="offset points",
                        fontsize=7.6, color="#333", zorder=6,
                        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.7))

    # ------------------------------------------------------------- textos
    fig.suptitle("Carbono no solo onde o uso é nodata — Brasil, 2025",
                 x=0.035, y=0.965, ha="left", fontsize=21, fontweight="bold")
    fig.text(0.035, 0.932,
             f"Pixels com uso = 0 (Coleção 11) e COS > 0 (0–30 cm): "
             f"{n_total:,} pixels · {area_valid:,.0f} ha · COS médio {cos_total:.1f} t/ha"
             .replace(",", "."),
             ha="left", fontsize=11, color="#444")
    fig.text(0.035, 0.022,
             "Classe 0 = pixel sem classificação de uso (nodata) na Coleção 11; não é uma classe do MapBiomas. "
             "COS = 0 significa ausência de carbono, não nodata de uso.  "
             f"Recorte B/C: maior agrupamento (Pantanal/MT), {int(inter.sum()):,} px "
             f"({100*int(inter.sum())/n_total:.0f}% do total nacional).  "
             "Fontes: MapBiomas Coleção 11; MapBiomas Solo Coleção 4 (0–30 cm); malhas IBGE 2025."
             .replace(",", "."),
             ha="left", fontsize=8.8, color="#666", wrap=True)

    out = FIG / "nodata_uso_carbono_2025.png"
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("figura:", out)


if __name__ == "__main__":
    main()
