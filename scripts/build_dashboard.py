#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Agrega os CSVs pixel a pixel por município e gera dashboard/data.js.

Para cada município e cada ano (1985..2025), calcula:
  - area[y][u]   : numero de pixels da classe u no ano y
  - csum[y][u]   : soma dos valores de carbono (t/ha) da classe u no ano y
  - cn[y][u]     : numero de pixels com carbono valido
  - trans[intervalo][from][to] : pixels que mudaram de classe

Os dados brutos nao sao classificados nem filtrados: usam-se os codigos
originais do MapBiomas e os valores originais de carbono. Classe 0 = "Sem dado".

Cache por município em dashboard/cache/. Reexecutar so processa CSVs novos
ou mais recentes que o cache.

Uso:
    python scripts/build_dashboard.py
    python scripts/build_dashboard.py --limite 5
    python scripts/build_dashboard.py --parcial-cada 25
    python scripts/build_dashboard.py --forcar
"""

import argparse
import csv
import importlib.util
import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path

_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj):
        os.environ["PROJ_LIB"] = _proj
        os.environ["PROJ_DATA"] = _proj

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CSV_DIR = ROOT / "csv"
LEG_USO = ROOT / "gee" / "legendas" / "legenda_uso_mapbiomas_col11.csv"
LEG_INT = ROOT / "rasterizado" / "01_intermediarias_legenda.csv"
LEG_IME = ROOT / "rasterizado" / "02_imediatas_legenda.csv"
LEG_MUN = ROOT / "rasterizado" / "03_municipios_legenda.csv"
SHP = ROOT / "shp" / "PR_Municipios_2025.shp"
DASH_DIR = ROOT / "dashboard"
CACHE_DIR = DASH_DIR / "cache"
DATA_JS = DASH_DIR / "data.js"
GEO_JS = DASH_DIR / "geo.js"
LOG_DIR = ROOT / "logs"

ANO_INICIO = 1985
ANO_FIM = 2025
ANOS = list(range(ANO_INICIO, ANO_FIM + 1))
NY = len(ANOS)
INTERVALOS = [(1985, 1995), (1995, 2005), (2005, 2015), (2015, 2025),
              (1985, 2025), (2005, 2025)]
PIXEL_AREA_M2 = 30.0 * 27.3  # grade EPSG:4326 na latitude do PR (~819 m2)


def setup_logger():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("dashboard")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(LOG_DIR / "dashboard_build.log", encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


def load_regional(path):
    nomes, valores = {}, {}
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            v = int(r["valor_pixel"])
            nomes[v] = r["classe"]
            valores[r["classe"].strip()] = v
    return nomes, valores


def load_counts(path):
    counts = {}
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter=";"):
            counts[int(r["valor_pixel"])] = int(r.get("n_pixels", 0) or 0)
    return counts


def build_meta():
    # uso (33 classes) + "Sem dado"
    usos = [{"cod": 0, "nome": "Sem dado", "nome_en": "No data", "cor": "#b3b9bf"}]
    with open(LEG_USO, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            usos.append({
                "cod": int(r["class_id"]),
                "nome": r["class_name_pt_br"].strip(),
                "nome_en": r["class_name_en"].strip(),
                "cor": r["hex_code"].strip(),
            })

    int_nomes, int_val = load_regional(LEG_INT)
    ime_nomes, ime_val = load_regional(LEG_IME)
    mun_nomes, mun_val = load_regional(LEG_MUN)
    mun_counts = load_counts(LEG_MUN)

    import geopandas as gpd
    gdf = gpd.read_file(SHP)
    area_ha_nome = {
        str(nome).strip(): float(area) * 100.0
        for nome, area in zip(gdf["NM_MUN"], gdf["AREA_KM2"])
    }
    municipios = []
    for _, row in gdf.iterrows():
        nome = str(row["NM_MUN"]).strip()
        if nome not in mun_val:
            raise RuntimeError(f"municipio sem valor no raster: {nome}")
        v = mun_val[nome]
        px = mun_counts.get(v, 0)
        area_ha = area_ha_nome.get(nome, 0.0)
        # area oficial do municipio (shapefile) por pixel do raster
        f = (area_ha / px) if px else PIXEL_AREA_M2 / 10000.0
        municipios.append({
            "v": v,
            "nome": nome,
            "ime": ime_val[str(row["NM_RGI"]).strip()],
            "int": int_val[str(row["NM_RGINT"]).strip()],
            "f": round(f, 10),
        })
    municipios.sort(key=lambda m: m["v"])

    total_px = sum(mun_counts.values())
    total_area_ha = sum(area_ha_nome.values())
    pixel_area_m2 = (total_area_ha * 10000.0 / total_px) if total_px else PIXEL_AREA_M2

    meta = {
        "anos": ANOS,
        "intervalos": [list(iv) for iv in INTERVALOS],
        "usos": usos,
        "municipios": municipios,
        "imediatas": [{"v": v, "nome": ime_nomes[v]} for v in sorted(ime_nomes)],
        "intermediarias": [{"v": v, "nome": int_nomes[v]} for v in sorted(int_nomes)],
        "pixel_area_m2": round(pixel_area_m2, 4),
        "area_oficial_ha": round(total_area_ha, 2),
        "fonte": "CSVs brutos (IBGE 2025 + MapBiomas C11 + Solo C4)",
    }

    code_to_idx = np.zeros(256, dtype=np.int16)
    for i, u in enumerate(usos):
        c = u["cod"]
        if 0 <= c < 256:
            code_to_idx[c] = i
    return meta, code_to_idx


def cache_path(v):
    return CACHE_DIR / f"municipio_{v:03d}.json"


def processar_csv(path, v, meta, code_to_idx, logger, mun_por_v):
    n_uso = len(meta["usos"])
    uso_cols = [f"uso_{a}" for a in ANOS]
    carb_cols = [f"carbono_{a}" for a in ANOS]
    cols = uso_cols + carb_cols

    area = np.zeros((NY, n_uso), dtype=np.int64)
    csum = np.zeros((NY, n_uso), dtype=np.float64)
    cn = np.zeros((NY, n_uso), dtype=np.int64)
    trans = {f"{a}-{b}": np.zeros((n_uso, n_uso), dtype=np.int64) for a, b in INTERVALOS}
    trans_idx = {}
    for a, b in INTERVALOS:
        if a in ANOS and b in ANOS:
            trans_idx[f"{a}-{b}"] = (ANOS.index(a), ANOS.index(b))

    n_linhas = 0
    leitor = pd.read_csv(
        path, sep=";", usecols=cols, dtype=np.float32,
        chunksize=200_000, engine="c",
    )
    for chunk in leitor:
        U = chunk[uso_cols].to_numpy(dtype=np.float32)
        C = chunk[carb_cols].to_numpy(dtype=np.float32)
        U = np.nan_to_num(U, nan=0.0)
        np.clip(U, 0, 255, out=U)
        U = U.astype(np.int16)
        UI = code_to_idx[U]

        n = U.shape[0]
        n_linhas += n
        for j in range(NY):
            idx = UI[:, j]
            area[j] += np.bincount(idx, minlength=n_uso)
            c = C[:, j]
            valid = np.isfinite(c)
            if valid.any():
                iv = idx[valid]
                cv = c[valid]
                csum[j] += np.bincount(iv, weights=cv, minlength=n_uso)
                cn[j] += np.bincount(iv, minlength=n_uso)

        for ik, (ia, ib) in trans_idx.items():
            chave = UI[:, ia].astype(np.int32) * n_uso + UI[:, ib]
            trans[ik] += np.bincount(chave, minlength=n_uso * n_uso).reshape(n_uso, n_uso)

    t_sparse = {}
    for ik, arr in trans.items():
        fi, ti = np.nonzero(arr)
        t_sparse[ik] = [[int(f), int(t), int(arr[f, t])] for f, t in zip(fi, ti) if f != t]

    info = mun_por_v.get(v, {"nome": str(v), "ime": None, "int": None})
    return {
        "v": v,
        "nome": info["nome"],
        "ime": info["ime"],
        "int": info["int"],
        "a": area.tolist(),
        "s": [[round(float(x), 1) for x in row] for row in csum.tolist()],
        "n": cn.tolist(),
        "t": t_sparse,
        "n_linhas": n_linhas,
        "csv_mtime": path.stat().st_mtime,
    }


def escrever_dados(meta, caches, logger):
    DASH_DIR.mkdir(parents=True, exist_ok=True)
    presentes = sorted(caches)
    meta_out = dict(meta)
    meta_out["cobertura"] = {
        "presentes": presentes,
        "total": len(meta["municipios"]),
        "n": len(presentes),
        "atualizado": datetime.now().isoformat(timespec="seconds"),
    }
    municipios = {}
    for v in presentes:
        c = caches[v]
        municipios[str(v)] = {
            "a": c["a"], "s": c["s"], "n": c["n"], "t": c["t"],
        }
    payload = {"meta": meta_out, "municipios": municipios}
    texto = "window.DASH_DATA = " + json.dumps(
        payload, ensure_ascii=False, separators=(",", ":")
    ) + ";"
    tmp = DATA_JS.with_name(DATA_JS.name + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, DATA_JS)
    logger.info(f"data.js atualizado: {len(presentes)} municipios | {DATA_JS.stat().st_size/1e6:.1f} MB")


def escrever_geo(logger):
    import geopandas as gpd
    if GEO_JS.exists():
        logger.info(f"geo.js ja existe ({GEO_JS.stat().st_size/1e6:.1f} MB)")
        return
    DASH_DIR.mkdir(parents=True, exist_ok=True)
    # valores por nome para propriedades
    _, int_val = load_regional(LEG_INT)
    _, ime_val = load_regional(LEG_IME)
    _, mun_val = load_regional(LEG_MUN)
    gdf = gpd.read_file(SHP).to_crs(4326)
    gdf["v"] = gdf["NM_MUN"].str.strip().map(mun_val)
    gdf["nome"] = gdf["NM_MUN"].str.strip()
    gdf["ime"] = gdf["NM_RGI"].str.strip().map(ime_val)
    gdf["int"] = gdf["NM_RGINT"].str.strip().map(int_val)
    gdf = gdf[gdf["v"].notna()].copy()
    gdf["v"] = gdf["v"].astype(int)
    gdf["ime"] = gdf["ime"].astype(int)
    gdf["int"] = gdf["int"].astype(int)
    gdf.geometry = gdf.geometry.simplify(0.002, preserve_topology=True)
    geo = gdf[["v", "nome", "ime", "int", "geometry"]].__geo_interface__
    tmp = GEO_JS.with_name(GEO_JS.name + ".tmp")
    tmp.write_text(
        "window.DASH_GEO = " + json.dumps(geo, ensure_ascii=False, separators=(",", ":")) + ";",
        encoding="utf-8",
    )
    os.replace(tmp, GEO_JS)
    logger.info(f"geo.js gerado: {GEO_JS.stat().st_size/1e6:.1f} MB")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--parcial-cada", type=int, default=25)
    p.add_argument("--forcar", action="store_true")
    p.add_argument("--idade-min", type=int, default=120,
                   help="ignora CSVs modificados nos ultimos N segundos")
    p.add_argument("--sem-geo", action="store_true")
    args = p.parse_args()

    logger = setup_logger()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    meta, code_to_idx = build_meta()
    mun_por_v = {m["v"]: m for m in meta["municipios"]}
    logger.info(f"meta: {len(meta['municipios'])} municipios, {len(meta['usos'])} usos, {NY} anos")

    if not args.sem_geo:
        try:
            escrever_geo(logger)
        except Exception as e:
            logger.error(f"falha ao gerar geo.js: {e}")

    # carrega caches existentes
    caches = {}
    for f in sorted(CACHE_DIR.glob("municipio_*.json")):
        try:
            c = json.loads(f.read_text(encoding="utf-8"))
            caches[int(c["v"])] = c
        except Exception as e:
            logger.warning(f"cache invalido {f.name}: {e}")

    csvs = sorted(CSV_DIR.glob("municipio_*.csv*"))
    # deduplica por valor de municipio (csv e csv.gz do mesmo nao devem coexistir)
    por_v = {}
    for f in csvs:
        m = re.search(r"municipio_(\d{3})_", f.name)
        if m:
            por_v.setdefault(int(m.group(1)), f)
    csvs = [por_v[v] for v in sorted(por_v)]
    if args.limite:
        csvs = csvs[: args.limite]

    agora = time.time()
    processados = 0
    ignorados_frescos = 0
    erros = 0
    for i, f in enumerate(csvs, 1):
        m = re.search(r"municipio_(\d{3})_", f.name)
        if not m:
            continue
        v = int(m.group(1))
        if not args.forcar and agora - f.stat().st_mtime < args.idade_min:
            ignorados_frescos += 1
            continue
        c = caches.get(v)
        if c and not args.forcar and c.get("csv_mtime", 0) >= f.stat().st_mtime:
            logger.info(f"[{i}/{len(csvs)}] cache ok: {f.name}")
            continue

        try:
            logger.info(f"[{i}/{len(csvs)}] processando {f.name} ...")
            c = processar_csv(f, v, meta, code_to_idx, logger, mun_por_v)
            cp = cache_path(v)
            tmp = cp.with_name(cp.name + ".tmp")
            tmp.write_text(json.dumps(c, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(tmp, cp)
            caches[v] = c
            processados += 1
            logger.info(f"  ok: {c['n_linhas']:,} linhas | cache {cache_path(v).stat().st_size/1024:.0f} KB")
        except Exception as e:
            erros += 1
            logger.error(f"  erro em {f.name}: {e}")

        if args.parcial_cada and processados and processados % args.parcial_cada == 0:
            escrever_dados(meta, caches, logger)

    escrever_dados(meta, caches, logger)
    logger.info(f"fim: processados={processados} caches={len(caches)} "
                f"frescos_ignorados={ignorados_frescos} erros={erros}")


if __name__ == "__main__":
    main()
