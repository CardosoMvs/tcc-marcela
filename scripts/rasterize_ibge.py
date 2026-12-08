#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Rasteriza as malhas do IBGE (Intermediarias, Imediatas e Municipios do PR)
em grade de 30 m EXATAMENTE ALINHADA ao raster de referencia da pasta raster/.

Cada classe (nome no campo NM_RGINT / NM_RGI / NM_MUN) recebe um valor inteiro
sequencial (1..N) no GeoTIFF. Valor 0 = nodata (fora das poligonos).

Saidas em rasterizado/:
  - <layer>_30m.tif            GeoTIFF uint16, mesma grade do raster base
  - <layer>_legenda.csv        legenda valor -> classe (UTF-8 com BOM, abre no Excel)
  - LEGENDA.md                 legenda consolidada
  - preview/<layer>.png        visualizacao para conferencia
"""

import argparse
import colorsys
import csv
import os
import unicodedata
from pathlib import Path

# Esta maquina tem PROJ_LIB apontando para um PROJ antigo (PostgreSQL 14),
# incompativel com o PROJ do rasterio. Aponta para o proj_data que vem
# empacotado com o rasterio (layout de banco compativel) antes de importar
# qualquer biblioteca geoespacial.
import importlib.util

_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj_dir = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj_dir):
        os.environ["PROJ_LIB"] = _proj_dir
        os.environ["PROJ_DATA"] = _proj_dir

import geopandas as gpd
import numpy as np
import rasterio
from pyproj import CRS as PyprojCRS
from rasterio.features import rasterize
from rasterio.windows import Window
from rasterio.windows import transform as window_transform
from PIL import Image

# --------------------------------------------------------------------------
# Configuracao
# --------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
SHP_DIR = ROOT / "shp"
RASTER_DIR = ROOT / "raster"
OUT_DIR = ROOT / "rasterizado"
PREVIEW_DIR = OUT_DIR / "preview"

# nome base do arquivo, shapefile, coluna de classe, coluna de codigo
LAYERS = [
    {
        "key": "01_intermediarias",
        "shp": "PR_RG_Intermediarias_2025.shp",
        "col": "NM_RGINT",
        "cd": "CD_RGINT",
        "titulo": "Regiões Geográficas Intermediárias - PR (NM_RGINT)",
    },
    {
        "key": "02_imediatas",
        "shp": "PR_RG_Imediatas_2025.shp",
        "col": "NM_RGI",
        "cd": "CD_RGI",
        "titulo": "Regiões Geográficas Imediatas - PR (NM_RGI)",
    },
    {
        "key": "03_municipios",
        "shp": "PR_Municipios_2025.shp",
        "col": "NM_MUN",
        "cd": "CD_MUN",
        "titulo": "Municípios - PR (NM_MUN)",
    },
]

CHUNK_ROWS = 2048  # linhas por bloco (economia de RAM)
NODATA = 0

# Paleta qualitativa (sem matiz/valores extremos) para camadas pequenas
BASE_PALETTE = [
    (31, 119, 180), (255, 127, 14), (44, 160, 44), (214, 39, 40),
    (148, 103, 189), (140, 86, 75), (227, 119, 194), (127, 127, 127),
    (188, 189, 34), (23, 190, 207), (174, 199, 232), (255, 187, 120),
    (152, 223, 138), (255, 152, 150), (197, 176, 213), (196, 156, 148),
    (247, 182, 210), (199, 199, 199), (219, 219, 141), (158, 218, 229),
]


def sort_key(text: str) -> str:
    """Ordena ignorando acentos e caixa (ordem alfabetica natural)."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()


def class_color(index: int, total: int) -> tuple:
    """Cor RGB estavel para a classe `index` (0-based) de `total` classes."""
    if total <= len(BASE_PALETTE):
        return BASE_PALETTE[index % len(BASE_PALETTE)]
    # muitas classes: matiz pelo angulo de ouro + variacao de brilho/saturacao
    h = (index * 0.618033988749895) % 1.0
    s = 0.55 + 0.30 * ((index * 7) % 3) / 2.0
    v = 0.85 + 0.15 * ((index * 11) % 2)
    r, g, b = colorsys.hsv_to_rgb(h, s, min(v, 1.0))
    return (int(r * 255), int(g * 255), int(b * 255))


def resolve_epsg(crs) -> str | None:
    """Descobre o codigo EPSG mesmo quando o WKT nao traz AUTHORITY no no raiz.

    O raster base e WGS 84 sem ID explicito; para o upload no Google Earth
    Engine e melhor gravar o CRS como EPSG:4326 (mesma grade/coordenadas).
    """
    if crs is None:
        return None
    epsg = crs.to_epsg()
    if epsg is None:
        try:
            epsg = PyprojCRS.from_wkt(crs.to_wkt()).to_epsg(min_confidence=25)
        except Exception:
            epsg = None
    return f"EPSG:{epsg}" if epsg else None


def find_base_raster() -> Path:
    tifs = sorted(RASTER_DIR.glob("*.tif")) + sorted(RASTER_DIR.glob("*.tiff"))
    if not tifs:
        raise FileNotFoundError(f"Nenhum .tif encontrado em {RASTER_DIR}")
    if len(tifs) > 1:
        print(f"[aviso] mais de um raster em {RASTER_DIR}; usando o primeiro: {tifs[0].name}")
    return tifs[0]


def build_mapping(gdf: gpd.GeoDataFrame, col: str, cd: str, key: str):
    """Cria valor sequencial 1..N por classe (ordenado alfabeticamente)."""
    classes = sorted({str(v) for v in gdf[col].dropna()}, key=sort_key)
    valor = {nome: i + 1 for i, nome in enumerate(classes)}
    # codigo IBGE de referencia por classe (classes sao unicas)
    ref_cd = {}
    for nome, grupo in gdf.groupby(col, sort=False):
        ref_cd[str(nome)] = str(grupo[cd].iloc[0]) if cd in grupo.columns else ""
    return valor, ref_cd, classes


def rasterize_layer(layer: dict, base_path: Path, out_dir: Path) -> None:
    shp_path = SHP_DIR / layer["shp"]
    col = layer["col"]
    key = layer["key"]

    print(f"\n=== {layer['titulo']} ===")
    gdf = gpd.read_file(shp_path)
    print(f"  feicoes: {len(gdf)}  |  CRS origem: {gdf.crs.to_string()}")

    with rasterio.open(base_path) as ref:
        dst_crs = ref.crs
        out_crs = resolve_epsg(dst_crs) or dst_crs  # grava EPSG:4326 p/ GEE
        height, width = ref.height, ref.width
        base_transform = ref.transform
        base_profile = ref.profile.copy()
    if out_crs != dst_crs:
        print(f"  CRS de saida gravado como {out_crs} (grade/coordenadas identicas ao base)")

    gdf = gdf.to_crs(dst_crs)

    # corrige geometrias invalidas (nao deve ocorrer no IBGE, mas garante)
    invalidas = ~gdf.geometry.is_valid
    if invalidas.any():
        print(f"  [aviso] {int(invalidas.sum())} geometria(s) invalida(s) -> make_valid")
        gdf.loc[invalidas, "geometry"] = gdf.loc[invalidas, "geometry"].make_valid()
    gdf = gdf[~gdf.geometry.is_empty & gdf.geometry.notna()]

    valor, ref_cd, classes = build_mapping(gdf, col, layer["cd"], key)
    print(f"  classes: {len(classes)}  -> valores 1..{len(classes)} (0 = nodata)")

    # fora da grade? avisa (nao impede)
    minx, miny, maxx, maxy = ref_bounds = (
        base_transform.c,
        base_transform.f + base_transform.e * height,
        base_transform.c + base_transform.a * width,
        base_transform.f,
    )
    b = gdf.total_bounds
    if b[0] < minx or b[1] < miny or b[2] > maxx or b[3] > maxy:
        print("  [aviso] extensao dos shapefiles excede a grade do raster base!")
        print(f"          shp={b}  raster={ref_bounds}")

    shapes = [
        (geom, valor[str(nome)])
        for geom, nome in zip(gdf.geometry, gdf[col])
        if geom is not None and not geom.is_empty
    ]

    tif_path = out_dir / f"{key}_30m.tif"
    profile = base_profile.copy()
    profile.update(
        driver="GTiff",
        dtype="uint16",
        nodata=NODATA,
        count=1,
        width=width,
        height=height,
        crs=out_crs,
        transform=base_transform,
        compress="deflate",
        predictor=2,
        tiled=True,
        blockxsize=512,
        blockysize=512,
        BIGTIFF="IF_SAFER",
    )
    profile.pop("photometric", None)

    counts = {}
    with rasterio.open(tif_path, "w", **profile) as dst:
        dst.set_band_description(1, f"Valor da classe ({col})")
        dst.update_tags(
            1,
            LEGENDA_COLUNA=col,
            FONTE="IBGE - Malha Territorial 2025",
            GRADE="30 m alinhada ao raster de referencia",
            VALOR_0="nodata (fora dos poligonos)",
        )
        for row_off in range(0, height, CHUNK_ROWS):
            rows = min(CHUNK_ROWS, height - row_off)
            win = Window(0, row_off, width, rows)
            wt = window_transform(win, base_transform)
            arr = rasterize(
                shapes,
                out_shape=(rows, width),
                transform=wt,
                fill=NODATA,
                dtype="uint16",
                all_touched=False,
                merge_alg=rasterio.enums.MergeAlg.replace,
            )
            dst.write(arr, 1, window=win)
            vals, cnts = np.unique(arr, return_counts=True)
            for v, c in zip(vals.tolist(), cnts.tolist()):
                counts[v] = counts.get(v, 0) + c

        # tabela de cores (GTiff suporta 0..255); >=256 classes nao cabe
        if len(classes) < 256:
            cmap = {
                valor[nome]: (*class_color(i, len(classes)), 255)
                for i, nome in enumerate(classes)
            }
            dst.write_colormap(1, cmap)
            print("  tabela de cores embutida no GeoTIFF")

    # ---------------- legenda ----------------
    csv_path = out_dir / f"{key}_legenda.csv"
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["valor_pixel", "classe", layer["cd"], "n_pixels"])
        for nome in classes:
            v = valor[nome]
            w.writerow([v, nome, ref_cd.get(nome, ""), counts.get(v, 0)])
    print(f"  legenda: {csv_path.name}  | saida: {tif_path.name}")

    # ---------------- preview ----------------
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    with rasterio.open(tif_path) as src:
        pw = min(1400, width)
        ph = max(1, int(height * pw / width))
        arr = src.read(1, out_shape=(ph, pw), resampling=rasterio.enums.Resampling.nearest)
    rgb = np.full((ph, pw, 3), 255, dtype=np.uint8)
    for i, nome in enumerate(classes):
        rgb[arr == valor[nome]] = class_color(i, len(classes))
    Image.fromarray(rgb).save(PREVIEW_DIR / f"{key}.png")
    print(f"  preview: preview/{key}.png")

    # ---------------- verificacao de alinhamento ----------------
    with rasterio.open(tif_path) as out, rasterio.open(base_path) as ref:
        assert out.width == ref.width and out.height == ref.height, "dimensoes divergem!"
        assert out.transform.almost_equals(ref.transform, precision=1e-15), "transform diverge!"
        # CRS equivalente (WGS84 sem ID x EPSG:4326) - mesma grade/coordenadas
        assert PyprojCRS.from_wkt(out.crs.to_wkt()).equals(
            PyprojCRS.from_wkt(ref.crs.to_wkt())
        ), "CRS divergente!"
    print("  alinhamento OK (mesmo transform, dimensoes e CRS equivalente ao raster base)")

    return {
        "titulo": layer["titulo"],
        "tif": tif_path.name,
        "csv": csv_path.name,
        "col": col,
        "cd": layer["cd"],
        "classes": classes,
        "valor": valor,
        "ref_cd": ref_cd,
        "counts": counts,
        "n": len(gdf),
    }


def write_legend_md(results, base_path: Path) -> None:
    md = OUT_DIR / "LEGENDA.md"
    with rasterio.open(base_path) as ref:
        res_deg = ref.res
        epsg = ref.crs.to_epsg() if ref.crs else None
        if epsg is None and ref.crs is not None:
            try:
                epsg = ref.crs.to_authority(min_confidence=25)[1]
            except Exception:
                epsg = "4326"
        lat_media = (ref.bounds.bottom + ref.bounds.top) / 2.0
        m_ns = res_deg[1] * 111320.0
        m_eo = res_deg[0] * 111320.0 * np.cos(np.deg2rad(lat_media))
        meta_lines = [
            f"- Raster de referencia: `{base_path.name}`",
            f"- CRS: WGS 84 (EPSG:{epsg})",
            f"- Grade: {ref.width} x {ref.height} pixels, resolucao {res_deg[0]:.10f} x {res_deg[1]:.10f} graus",
            f"- Resolucao no terreno: ~{m_ns:.1f} m (N-S) x ~{m_eo:.1f} m (E-O) na latitude media ({lat_media:.2f}°)",
            f"- Transform: `{tuple(ref.transform)[:6]}`",
            "- Valor **0 = nodata** (fora dos poligonos / sem dado)",
        ]
    with open(md, "w", encoding="utf-8") as f:
        f.write("# Legenda dos rasters - Malha IBGE 2025 (PR)\n\n")
        f.write("Rasters de classes (uint16) em grade de 30 m alinhada ao raster base.\n\n")
        f.write("\n".join(meta_lines) + "\n\n")
        for r in results:
            f.write(f"## {r['titulo']}\n\n")
            f.write(f"- Arquivo: `{r['tif']}`\n")
            f.write(f"- Legenda: `{r['csv']}`\n")
            f.write(f"- Feicoes: {r['n']} | Classes: {len(r['classes'])}\n\n")
            f.write(f"| valor | {r['col']} | {r['cd']} | pixels |\n|---:|---|---:|---:|\n")
            for nome in r["classes"]:
                v = r["valor"][nome]
                f.write(f"| {v} | {nome} | {r['ref_cd'].get(nome, '')} | {r['counts'].get(v, 0)} |\n")
            f.write("\n")
    print(f"\nLegenda consolidada: {md}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raster", help="raster de referencia (padrao: 1o .tif em raster/)")
    parser.add_argument("--out", default=str(OUT_DIR), help="pasta de saida")
    args = parser.parse_args()

    base_path = Path(args.raster) if args.raster else find_base_raster()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Raster de referencia: {base_path}")
    results = [rasterize_layer(layer, base_path, out_dir) for layer in LAYERS]
    write_legend_md(results, base_path)
    print("\nConcluido.")


if __name__ == "__main__":
    main()
