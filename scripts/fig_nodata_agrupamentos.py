#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Gera as figuras (localizacao + uso nodata + carbono) para todos os agrupamentos."""

import json
import os
import importlib.util
import re
from pathlib import Path

_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj):
        os.environ["PROJ_LIB"] = _proj
        os.environ["PROJ_DATA"] = _proj

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
import geopandas as gpd
import rasterio
from rasterio.windows import Window
from rasterio.features import rasterize
from shapely.geometry import box

DATA = Path(r"F:\mapbiomas-analise-pixel")
OUT = DATA / "processado"
FIG = OUT / "figuras" / "agrupamentos"
PTS = OUT / "figuras" / "nodata_pontos_2025.csv"
COS_TIF = DATA / "cos" / "2025_soil_soil_organic_carbon_stock_0582a562-7ef9-419c-8d0f-02622b631f6b.tif"
LULC_TIF = DATA / "lulc" / "2025_coverage_coverage-30m-droufo_0582a562-7ef9-419c-8d0f-02622b631f6b.tif"
MUN_SHP = DATA / "BR_Municipios_2025" / "BR_Municipios_2025.shp"
UF_SHP = DATA / "BR_UF_2025 (2)" / "BR_UF_2025.shp"
DX, DY = 105, 488

COS_COLORS = ["#ffffe5", "#fff7bc", "#fee391", "#fec44f", "#fe9929",
              "#ec7014", "#cc4c02", "#993404", "#662506"]
CMAP_COS = LinearSegmentedColormap.from_list("cos", COS_COLORS, N=256)

GROUPS = ["Pantanal/SO MT", "Norte/Noroeste MT", "Centro MT", "Nordeste MT/Araguaia",
          "PA — Araguaia", "MA — Norte", "MA — Centro", "TO",
          "MG — Limeira do Oeste", "RO — Vilhena", "MS — Corumbá"]
COLORS = dict(zip(GROUPS, plt.get_cmap("tab20").colors))


def assign_group(r):
    uf, lon, lat = r.UF, r.lon, r.lat
    if uf == "MT":
        if lon < -56.5 and lat < -14.5:
            return "Pantanal/SO MT"
        if lon < -56.5:
            return "Norte/Noroeste MT"
        if lon < -54.0:
            return "Centro MT"
        return "Nordeste MT/Araguaia"
    if uf == "PA":
        return "PA — Araguaia"
    if uf == "MA":
        return "MA — Norte" if lat > -4.0 else "MA — Centro"
    if uf == "TO":
        return "TO"
    if uf == "MG":
        return "MG — Limeira do Oeste"
    if uf == "RO":
        return "RO — Vilhena"
    if uf == "MS":
        return "MS — Corumbá"
    return "Outros"


def slug(s):
    s = re.sub(r"[^a-z0-9]+", "_", s.lower())
    return s.strip("_")


def load_geo():
    g = gpd.read_file(MUN_SHP)
    g["CD_MUN"] = g["CD_MUN"].astype("int64")
    uf = gpd.read_file(UF_SHP).to_crs(5880)
    return g, uf


def read_zoom(bbox):
    left, bottom, right, top = bbox
    with rasterio.open(COS_TIF) as cs, rasterio.open(LULC_TIF) as ls:
        r0, c0 = cs.index(left, top)
        r1, c1 = cs.index(right, bottom)
        r0 = max(0, min(cs.height - 1, r0)); r1 = max(1, min(cs.height, r1))
        c0 = max(0, min(cs.width - 1, c0)); c1 = max(1, min(cs.width, c1))
        w, h = c1 - c0, r1 - r0
        cwin = Window(c0, r0, w, h)
        cos = cs.read(1, window=cwin)
        uso = ls.read(1, window=Window(c0 + DX, r0 + DY, w, h))
        tr = cs.window_transform(cwin)
        left, bottom, right, top = rasterio.transform.array_bounds(h, w, tr)
    return cos, uso, tr, (left, bottom, right, top)


def cluster_figure(gname, sub, allpts, g, uf, out, force=False):
    if out.exists() and not force:
        print(f"  existe: {out.name}")
        return
    n = len(sub)
    cosmean = sub.cos.mean()
    pct = 100 * n / len(allpts)
    # bbox com margem e tamanho minimo
    dx = max(sub.lon.max() - sub.lon.min(), 0.005)
    dy = max(sub.lat.max() - sub.lat.min(), 0.005)
    mx, my = max(0.01, 0.08 * dx), max(0.01, 0.08 * dy)
    left, right = sub.lon.min() - mx, sub.lon.max() + mx
    bottom, top = sub.lat.min() - my, sub.lat.max() + my
    if right - left < 0.03:
        c = (left + right) / 2; left, right = c - 0.015, c + 0.015
    if top - bottom < 0.03:
        c = (bottom + top) / 2; bottom, top = c - 0.015, c + 0.015
    bbox = (left, bottom, right, top)

    cos, uso, tr, extent = read_zoom(bbox)
    bb = box(left, bottom, right, top)
    zmun = g[g.intersects(bb)]
    shapes = [(geom, 1) for geom in zmun.geometry if geom is not None and not geom.is_empty]
    mun_mask = rasterize(shapes, out_shape=uso.shape, transform=tr,
                         fill=0, dtype="uint8").astype(bool)
    m0 = (uso == 0) & mun_mask
    rr0, cc0 = np.nonzero(m0)
    xs0, ys0 = rasterio.transform.xy(tr, rr0, cc0)

    # ---------------- figura
    fig = plt.figure(figsize=(16.5, 13.5), facecolor="white")
    gs = fig.add_gridspec(2, 2, width_ratios=[1.0, 1.05], height_ratios=[1, 1],
                          left=0.035, right=0.975, top=0.88, bottom=0.075,
                          wspace=0.06, hspace=0.14)
    axA = fig.add_subplot(gs[:, 0])
    axB = fig.add_subplot(gs[0, 1])
    axC = fig.add_subplot(gs[1, 1])

    # A: nacional
    uf.plot(ax=axA, facecolor="#f6f4ee", edgecolor="#bdb8ad", linewidth=0.4, zorder=1)
    ap = gpd.GeoDataFrame(allpts, geometry=gpd.points_from_xy(allpts.lon, allpts.lat),
                          crs=4326).to_crs(5880)
    sp = gpd.GeoDataFrame(sub, geometry=gpd.points_from_xy(sub.lon, sub.lat),
                          crs=4326).to_crs(5880)
    axA.scatter(ap.geometry.x, ap.geometry.y, s=0.7, c="#bdbdbd", linewidths=0, alpha=0.55, zorder=2)
    axA.scatter(sp.geometry.x, sp.geometry.y, s=3.2, c="#a50f15", linewidths=0, alpha=0.9, zorder=3)
    zb = gpd.GeoSeries([box(left, bottom, right, top)], crs=4326).to_crs(5880).iloc[0]
    axA.add_patch(Rectangle((zb.bounds[0], zb.bounds[1]), zb.bounds[2] - zb.bounds[0],
                            zb.bounds[3] - zb.bounds[1], fill=False, edgecolor="#252525",
                            linewidth=1.5, linestyle=(0, (4, 2)), zorder=5))
    axA.set_aspect("equal"); axA.set_axis_off()
    axA.set_title("A · Localização", loc="left", fontsize=14, fontweight="bold", pad=8)
    axA.text(0.005, 1.005, "vermelho: pixels deste agrupamento · cinza: demais pontos",
             transform=axA.transAxes, fontsize=8.8, color="#555", va="bottom")

    # B/C: recorte
    for ax in (axB, axC):
        zmun.boundary.plot(ax=ax, color="#7f7f7f", linewidth=0.5, zorder=4)
        ax.set_xlim(left, right); ax.set_ylim(bottom, top)
        ax.set_aspect(1 / np.cos(np.deg2rad((bottom + top) / 2)))
        ax.set_axis_off(); ax.set_facecolor("#fbfaf7")

    axB.scatter(xs0, ys0, s=1.2, c="#9e9e9e", linewidths=0, zorder=2, label="uso 0")
    axB.scatter(sub.lon, sub.lat, s=3.0, c="#cc4c02", linewidths=0, zorder=3,
                label="uso 0 com COS > 0 (grupo)")
    axB.set_title("B · Uso nodata", loc="left", fontsize=14, fontweight="bold", pad=6)
    axB.legend(loc="lower right", fontsize=8, frameon=True, framealpha=0.92,
               borderpad=0.5, labelspacing=0.4, handletextpad=0.5)
    axB.text(0.005, 0.02, f"{int(m0.sum()):,} px de uso 0\n{n:,} px do grupo com COS > 0".replace(",", "."),
             transform=axB.transAxes, fontsize=8.5, color="#333",
             bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="#ddd", alpha=0.9))

    axC.scatter(xs0, ys0, s=0.6, c="#bdbdbd", linewidths=0, alpha=0.45, zorder=2)
    sc = axC.scatter(sub.lon, sub.lat, c=sub.cos, s=2.4, cmap=CMAP_COS, vmin=0, vmax=80,
                     linewidths=0, alpha=0.95, zorder=3)
    axC.set_title("C · Carbono", loc="left", fontsize=14, fontweight="bold", pad=6)
    cb = fig.colorbar(sc, ax=axC, orientation="horizontal", fraction=0.045, pad=0.02,
                      aspect=35, ticks=[0, 20, 40, 60, 80])
    cb.set_label("COS (t/ha)", fontsize=8.5); cb.ax.tick_params(labelsize=7.5)

    # rotulos dos municipios com mais pontos do grupo
    topm = sub.groupby(["NM_MUN"]).size().sort_values(ascending=False).head(3)
    for nm, _ in topm.items():
        row = zmun[zmun["NM_MUN"] == nm]
        if row.empty:
            continue
        p = row.geometry.representative_point().iloc[0]
        for ax in (axB, axC):
            ax.annotate(nm, xy=(p.x, p.y), xytext=(4, 4), textcoords="offset points",
                        fontsize=7.5, color="#333", zorder=6,
                        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.7))

    fig.suptitle(f"Carbono no solo onde o uso é nodata — {gname}, 2025",
                 x=0.035, y=0.965, ha="left", fontsize=18, fontweight="bold")
    fig.text(0.035, 0.932,
             f"{n:,} pixels · COS médio {cosmean:.1f} t/ha · {pct:.1f}% do total nacional "
             f"({len(allpts):,} px)".replace(",", "."),
             ha="left", fontsize=10.5, color="#444")
    fig.text(0.035, 0.018,
             "Classe 0 = pixel sem classificação de uso (nodata) na Coleção 11; não é uma classe do MapBiomas. "
             "COS = 0 significa ausência de carbono, não nodata de uso.  "
             "Fontes: MapBiomas Coleção 11; MapBiomas Solo Coleção 4 (0–30 cm); malhas IBGE 2025.",
             ha="left", fontsize=7.8, color="#666")
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  gerado: {out.name} | n={n:,} | cos={cosmean:.1f}")


def overview(df, g, uf, out):
    fig = plt.figure(figsize=(16, 12), facecolor="white")
    ax = fig.add_axes([0.03, 0.07, 0.68, 0.82])
    uf.plot(ax=ax, facecolor="#f6f4ee", edgecolor="#bdb8ad", linewidth=0.4, zorder=1)
    pts = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lon, df.lat), crs=4326).to_crs(5880)
    for gname in GROUPS:
        sub = pts[pts["grupo"] == gname]
        if sub.empty:
            continue
        ax.scatter(sub.geometry.x, sub.geometry.y, s=1.8, c=[COLORS[gname]],
                   linewidths=0, alpha=0.9, zorder=3)
    ax.set_aspect("equal"); ax.set_axis_off()
    ax.set_title("Agrupamentos de pixels com uso 0 e COS > 0 — Brasil, 2025",
                 loc="left", fontsize=18, fontweight="bold", pad=14)
    ax.text(0, 1.005, f"{len(df):,} pixels · COS médio {df.cos.mean():.1f} t/ha".replace(",", "."),
            transform=ax.transAxes, fontsize=10, color="#444", va="bottom")
    handles = []
    for gname in GROUPS:
        sub = df[df.grupo == gname]
        if sub.empty:
            continue
        handles.append(Line2D([0], [0], marker="o", color="none", markerfacecolor=COLORS[gname],
                              markeredgecolor="none", markersize=7,
                              label=f"{gname} — {len(sub):,} px".replace(",", ".")))
    ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.01, 0.5),
              frameon=False, fontsize=9.5, title="Agrupamento", title_fontsize=10)
    fig.text(0.03, 0.018,
             "Classe 0 = pixel sem classificação de uso (nodata) na Coleção 11; não é uma classe do MapBiomas. "
             "COS = 0 significa ausência de carbono, não nodata de uso.  "
             "Fontes: MapBiomas Coleção 11; MapBiomas Solo Coleção 4 (0–30 cm); malhas IBGE 2025.",
             ha="left", fontsize=8, color="#666")
    fig.savefig(out, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("overview:", out)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(PTS)
    df["grupo"] = df.apply(assign_group, axis=1)
    g, uf = load_geo()
    # resumo
    rows = []
    for gname in GROUPS:
        sub = df[df.grupo == gname]
        if sub.empty:
            continue
        top = sub.groupby(["UF", "NM_MUN"]).size().sort_values(ascending=False).head(3)
        rows.append({
            "grupo": gname, "n": len(sub), "cos_medio": round(sub.cos.mean(), 2),
            "lon_min": round(sub.lon.min(), 3), "lon_max": round(sub.lon.max(), 3),
            "lat_min": round(sub.lat.min(), 3), "lat_max": round(sub.lat.max(), 3),
            "top_municipios": "; ".join(f"{u}/{m} ({q})" for (u, m), q in top.items()),
        })
    res = pd.DataFrame(rows)
    res.to_csv(FIG / "resumo_agrupamentos.csv", index=False, encoding="utf-8")
    print(res[["grupo", "n", "cos_medio"]].to_string(index=False))

    overview(df, g, uf, FIG / "00_nacional_agrupamentos.png")
    for i, gname in enumerate(GROUPS, 1):
        sub = df[df.grupo == gname]
        if sub.empty:
            continue
        out = FIG / f"{i:02d}_{slug(gname)}.png"
        cluster_figure(gname, sub, df, g, uf, out)


if __name__ == "__main__":
    main()
