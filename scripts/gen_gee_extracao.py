#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Gera gee/extracao.js (Code Editor) com a lista de municipios + bboxes,
usando exatamente os mesmos valores de classe dos rasters ja gerados.

Uso:
    python scripts/gen_gee_extracao.py
"""

import csv
import unicodedata
from pathlib import Path

import geopandas as gpd
import rasterio

ROOT = Path(__file__).resolve().parent.parent
SHP = ROOT / "shp" / "PR_Municipios_2025.shp"
LEGENDA_MUN = ROOT / "rasterizado" / "03_municipios_legenda.csv"
BASE_RASTER = next((ROOT / "raster").glob("*.tif"))
OUT_JS = ROOT / "gee" / "extracao.js"
OUT_CSV = ROOT / "gee" / "municipios_bbox.csv"

PAD = 0.002  # ~220 m de folga em graus


def ascii_slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    t = "".join(ch if ch.isalnum() else "_" for ch in t)
    return "_".join(part for part in t.split("_") if part)


def load_valores() -> dict:
    """valor_pixel -> nome da classe, a partir da legenda gerada."""
    out = {}
    with open(LEGENDA_MUN, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f, delimiter=";"):
            out[str(row["classe"])] = int(row["valor_pixel"])
    return out


def main() -> None:
    valor_por_nome = load_valores()
    gdf = gpd.read_file(SHP).to_crs(4326)

    with rasterio.open(BASE_RASTER) as ref:
        rb = ref.bounds

    # bbox por nome (alguns nomes podem ter geometria multiparte; total_bounds cobre)
    bbox_por_nome = {}
    for nome, grupo in gdf.groupby("NM_MUN", sort=False):
        minx, miny, maxx, maxy = grupo.total_bounds
        # folga + clamp na extensao do raster base
        bbox = [
            max(rb.left, minx - PAD),
            max(rb.bottom, miny - PAD),
            min(rb.right, maxx + PAD),
            min(rb.top, maxy + PAD),
        ]
        bbox_por_nome[str(nome)] = [round(v, 7) for v in bbox]

    faltando = sorted(set(valor_por_nome) - set(bbox_por_nome))
    if faltando:
        raise RuntimeError(f"Classes da legenda sem geometria no shapefile: {faltando[:10]}")

    itens = []
    for nome, valor in sorted(valor_por_nome.items(), key=lambda kv: kv[1]):
        b = bbox_por_nome[nome]
        itens.append(
            {
                "v": valor,
                "n": nome,
                "s": ascii_slug(nome),
                "b": b,
            }
        )

    # CSV de manifesto (para o usuario conferir os recortes)
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["valor", "nome", "slug", "xmin", "ymin", "xmax", "ymax"])
        for it in itens:
            w.writerow([it["v"], it["n"], it["s"], *it["b"]])

    # array JS
    linhas = []
    for it in itens:
        b = ", ".join(f"{x:.7f}" for x in it["b"])
        nome = it["n"].replace("\\", "\\\\").replace('"', '\\"')
        linhas.append(
            f'  {{v: {it["v"]:3d}, n: "{nome}", s: "{it["s"]}", b: [{b}]}}'
        )
    array_js = "var MUNICIPIOS = [\n" + ",\n".join(linhas) + "\n];"

    template = TEMPLATE.replace("__MUNICIPIOS__", array_js).replace(
        "__N_MUNICIPIOS__", str(len(itens))
    )
    OUT_JS.write_text(template, encoding="utf-8")

    print(f"Gerado {OUT_JS} com {len(itens)} municipios")
    print(f"Manifesto de bboxes: {OUT_CSV}")
    print(f"Extensao total dos bboxes: {min(i['b'][0] for i in itens):.6f}, "
          f"{min(i['b'][1] for i in itens):.6f}, "
          f"{max(i['b'][2] for i in itens):.6f}, "
          f"{max(i['b'][3] for i in itens):.6f}")


TEMPLATE = r"""// ============================================================
// TCC-Marcela - extracao pixel a pixel (uso + carbono)
// Google Earth Engine - Code Editor
//
// Saida: um GeoTIFF por municipio, na grade EXATA dos rasters de
// classe (EPSG:4326, 30 m), com 3 + 2*N bandas:
//   1 municipio    (valor 1..399; 0 = fora do municipio)
//   2 imediata     (valor 1..29)
//   3 intermediaria(valor 1..6)
//   4 .. (3+N)         uso_<ano>      (valor cru da classe, MapBiomas C11)
//   (4+N) .. (3+2N)    carbono_<ano>  (valor cru do raster, Solo C4)
//
// Depois baixe a pasta do Drive e rode:
//   python scripts/gee_tif_to_csv.py --entrada <pasta> --saida csv
//   (passe os mesmos --ano-inicio/--ano-fim usados aqui)
// ============================================================

// ---------------- CONFIGURACAO ----------------
var ANO_INICIO = 1985;
var ANO_FIM = 2025;        // inclusive (C11: 1985..2025; Solo C4: 1985..2025)
var PASTA_DRIVE = 'TCC-marcela_stack30m';

// Rode em lotes: LOTE_FIM e exclusivo. Ex.: 0-50, 50-100, ...
var LOTE_INICIO = 0;
var LOTE_FIM = 50;
var INICIAR_TAREFAS = true; // false = apenas cria as tarefas na aba Tasks

var ASSET_BASE = 'projects/laboratorio-de-pedometria/assets/TCC-marcela/';
var ASSET_LULC = 'projects/mapbiomas-public/assets/brazil/lulc/collection11/mapbiomas_brazil_collection11_coverage_v3';
var ASSET_CARB = 'projects/mapbiomas-public/assets/brazil/soil/collection4/mapbiomas_brazil_collection4_soil_carbon_v1';

// Grade exata dos rasters de classe (mesmo transform do raster base)
var CRS = 'EPSG:4326';
var CRS_TRANSFORM = [
  0.00026949458523585647, 0, -54.70335838410033,
  0, -0.00026949458523585647, -22.466416098187175
];

// ---------------- ASSETS ----------------
var mun  = ee.Image(ASSET_BASE + '03_municipios_30m').select([0]).toUint16().rename('municipio');
var ime  = ee.Image(ASSET_BASE + '02_imediatas_30m').select([0]).toUint16().rename('imediata');
var intm = ee.Image(ASSET_BASE + '01_intermediarias_30m').select([0]).toUint16().rename('intermediaria');

var lulcAll = ee.Image(ASSET_LULC);
var carbAll = ee.Image(ASSET_CARB);

// Confira os nomes das bandas no Console antes de rodar os exports.
print('Bandas LULC (C11):', lulcAll.bandNames());
print('Bandas carbono (Solo C4):', carbAll.bandNames());

// Conferencia de alinhamento: a projecao do municipio deve bater com a grade.
print('Projecao do asset municipio:', mun.projection());
print('crsTransform solicitado:', CRS_TRANSFORM);

// ---------------- ANOS 1985..2025 ----------------
var ANOS = [];
for (var a = ANO_INICIO; a <= ANO_FIM; a++) { ANOS.push(a); }
var N_ANOS = ANOS.length;

var bandasUso  = ANOS.map(function (a) { return 'classification_' + a; });
var bandasCarb = ANOS.map(function (a) { return 'carbon_' + a; });
var nomesUso   = ANOS.map(function (a) { return 'uso_' + a; });
var nomesCarb  = ANOS.map(function (a) { return 'carbono_' + a; });

print('Anos:', ANO_INICIO, 'a', ANO_FIM, '| n =', N_ANOS);
print('Tipos LULC:', lulcAll.select(bandasUso).bandTypes());
print('Tipos carbono:', carbAll.select(bandasCarb).bandTypes());

// Valores CRUS: sem escala, sem reclassificacao e sem troca de nodata.
// O GEE ja usa nearest por padrao ao reamostrar para a grade do export
// (a API resample() so aceita 'bilinear' e 'bicubic').
var uso     = lulcAll.select(bandasUso).rename(nomesUso);
var carbono = carbAll.select(bandasCarb).rename(nomesCarb);

// O GEE exige bandas com tipos compativeis no export (UInt16 x Byte falha).
// Float32 uniformiza tudo e preserva os valores inteiros e decimais.
var stack = ee.Image.cat([mun, ime, intm, uso, carbono]).toFloat();
print('Tipos da pilha:', stack.bandTypes());
print('Bandas da pilha (3 regioes + ' + N_ANOS + ' uso + ' + N_ANOS + ' carbono):',
      stack.bandNames());

// As legendas (featureCollections) ja estao nos assets; amostra do esquema:
print('Legenda municipios (amostra):', ee.FeatureCollection(ASSET_BASE + '03_municipios_legenda').limit(3));
print('Legenda imediatas (amostra):', ee.FeatureCollection(ASSET_BASE + '02_imediatas_legenda').limit(3));
print('Legenda intermediarias (amostra):', ee.FeatureCollection(ASSET_BASE + '01_intermediarias_legenda').limit(3));

// ---------------- LISTA DOS MUNICIPIOS ----------------
// v = valor no raster; n = nome; s = slug; b = [xmin, ymin, xmax, ymax] em EPSG:4326
__MUNICIPIOS__

print('Total de municipios:', MUNICIPIOS.length,
      '| lote:', LOTE_INICIO, 'a', Math.min(LOTE_FIM, MUNICIPIOS.length));

// ---------------- EXPORTS ----------------
function pad3(v) {
  return ('000' + v).slice(-3);
}

var iniciadas = 0;
MUNICIPIOS.forEach(function (m, i) {
  if (i < LOTE_INICIO || i >= LOTE_FIM) return;

  // mascara: apenas os pixels deste municipio (demais ficam 0/nodata)
  var img = stack.updateMask(mun.eq(m.v));

  var tarefa = Export.image.toDrive({
    image: img,
    description: 'mun_' + pad3(m.v) + '_' + m.s,
    folder: PASTA_DRIVE,
    region: ee.Geometry.Rectangle(m.b, CRS, false),
    crs: CRS,
    crsTransform: CRS_TRANSFORM,
    maxPixels: 1e10,
    fileFormat: 'GeoTIFF'
  });

  if (!tarefa) {
    print('[ERRO] tarefa nao criada para ' + m.n + ' (valor ' + m.v + ')');
    return;
  }
  if (INICIAR_TAREFAS) {
    tarefa.start();
    iniciadas += 1;
  }
  print('[' + (i + 1) + '/' + MUNICIPIOS.length + '] ' + m.n +
        ' (valor ' + m.v + ') -> ' + 'mun_' + pad3(m.v) + '_' + m.s);
});

print('Tarefas disparadas neste lote:', iniciadas,
      '| Para o proximo lote, altere LOTE_INICIO/LOTE_FIM e rode de novo.');
print('Cada GeoTIFF tera', 3 + 2 * N_ANOS, 'bandas (3 regioes +',
      N_ANOS, 'uso +', N_ANOS, 'carbono).');

// Sugestao de lotes (50 por execucao):
//   0-50, 50-100, 100-150, 150-200, 200-250, 250-300, 300-350, 350-399
"""


if __name__ == "__main__":
    main()
