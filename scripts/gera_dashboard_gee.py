#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Gera gee/dashboard_nodata_uso_carbono.js a partir do template + analise local."""

import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(r"D:\Marcos\Github\tcc-marcela")
OUT = Path(r"F:\mapbiomas-analise-pixel\processado")
AGG = OUT / "agregados"
TEMPLATE = ROOT / "gee" / "_dashboard_template.js"
DEST = ROOT / "gee" / "dashboard_nodata_uso_carbono.js"
LEGEND = ROOT / "gee" / "legendas" / "legenda_uso_mapbiomas_col11.csv"
CLUSTERS_CSV = OUT / "figuras" / "agrupamentos" / "resumo_agrupamentos.csv"


def stats_por_ano():
    nY = np.zeros(41)
    sY = np.zeros(41)
    aY = np.zeros(41)
    for p in sorted(AGG.glob("uf=*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for m in d["municipios"].values():
            f = float(m["f"])
            n = m["n"]
            s = m["s"]
            for i in range(41):
                nn = float(n[i][0])
                nY[i] += nn
                sY[i] += float(s[i][0])
                aY[i] += nn * f
    return {
        str(1985 + i): {
            "n": int(nY[i]),
            "area": int(round(aY[i])),
            "cos": round(float(sY[i] / nY[i]), 2) if nY[i] else 0,
        }
        for i in range(41)
    }


def clusters_js():
    df = pd.read_csv(CLUSTERS_CSV)
    out = []
    for _, r in df.iterrows():
        out.append({
            "nome": r["grupo"],
            "n": int(r["n"]),
            "cos": float(r["cos_medio"]),
            "bbox": [float(r["lon_min"]), float(r["lat_min"]),
                     float(r["lon_max"]), float(r["lat_max"])],
            "top": r["top_municipios"],
        })
    return out


def main():
    rows = list(csv.DictReader(open(LEGEND, encoding="utf-8-sig")))
    classes = [int(r["class_id"]) for r in rows]
    paleta = [r["hex_code"].strip() for r in rows]
    stats = stats_por_ano()
    clusters = clusters_js()

    text = TEMPLATE.read_text(encoding="utf-8")
    text = text.replace("__CLASSES_C11__", json.dumps(classes, ensure_ascii=False))
    text = text.replace("__PALETA_C11__", json.dumps(paleta, ensure_ascii=False))
    text = text.replace("__STATS__", json.dumps(stats, ensure_ascii=False, separators=(",", ":")))
    text = text.replace("__CLUSTERS__", json.dumps(clusters, ensure_ascii=False, separators=(",", ":")))
    DEST.write_text(text, encoding="utf-8")
    print(f"gerado: {DEST}")
    print(f"classes C11: {len(classes)} | stats: {len(stats)} anos | clusters: {len(clusters)}")
    print(f"2025: {stats['2025']}")


if __name__ == "__main__":
    main()
