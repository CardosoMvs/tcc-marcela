#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Monta o dashboard Brasil a partir dos agregados (municipio/bioma/UF).

Saidas em F:/mapbiomas-analise-pixel/processado/dashboard:
  data.js, geo.js, index.html, app.js, style.css, extra.css, icones/
"""

import argparse
import csv
import gzip
import importlib.util
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj):
        os.environ["PROJ_LIB"] = _proj
        os.environ["PROJ_DATA"] = _proj

import geopandas as gpd
import numpy as np

DATA = Path(r"F:\mapbiomas-analise-pixel")
OUT = DATA / "processado"
AGG = OUT / "agregados"
LEG = OUT / "legendas"
DASH = OUT / "dashboard"
ROOT = Path(r"D:\Marcos\Github\tcc-marcela")
USO_LEG = ROOT / "gee" / "legendas" / "legenda_uso_mapbiomas_col11.csv"
MUN_SHP = DATA / "BR_Municipios_2025" / "BR_Municipios_2025.shp"
TREIN_CSV = DATA / "processado" / "matriz_uso_c11_por_ano.csv"
YEARS = list(range(1985, 2026))
INTERVALOS = [(1985, 1995), (1995, 2005), (2005, 2015), (2015, 2025),
              (1985, 2025), (2005, 2025)]
INT_KEYS = [f"{a}-{b}" for a, b in INTERVALOS]


def read_csv(path, sep=";"):
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=sep))


def load_usos():
    usos = [{"cod": 0, "nome": "Sem dado", "cor": "#b3b9bf"}]
    for r in read_csv(USO_LEG, ","):
        usos.append({"cod": int(r["class_id"]), "nome": r["class_name_pt_br"].strip(),
                     "cor": r["hex_code"].strip()})
    return usos


def load_treinamento(path):
    """Media de carbono_gm2 por classe de uso, juntando todos os anos.

    carbono_gm2 (g C/m2) -> t/ha: multiplica por 0,01.
    Valores 0 sao tratados como COS ausente e ignorados na media.
    """
    p = Path(path) if path else None
    if not p or not p.exists():
        return {}
    acc = {}
    with open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                cod = int(r["uso_c11"])
                v = float(r["carbono_gm2"])
            except (TypeError, ValueError, KeyError):
                continue
            a = acc.setdefault(cod, [0, 0.0, 0])
            if v > 0:
                a[0] += 1
                a[1] += v
            else:
                a[2] += 1
    out = {}
    for cod, (n, s, z) in acc.items():
        if n:
            out[str(cod)] = {
                "media_t_ha": round(s / n * 0.01, 2),
                "n": n,
                "zeros": z,
            }
    return out


def load_aggregates():
    mun_data, present = {}, set()
    bio_acc = {}
    for p in sorted(AGG.glob("uf=*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for cd, m in d.get("municipios", {}).items():
            # somas de COS sao inteiras (valores brutos em t/ha somados)
            m["s"] = [[int(round(x)) for x in row] for row in m["s"]]
            mun_data[cd] = m
            present.add(int(cd))
        for bk, b in d.get("biomas", {}).items():
            if bk not in bio_acc:
                bio_acc[bk] = {
                    "a": np.zeros((41, 34), dtype=np.int64),
                    "s": np.zeros((41, 34), dtype=np.int64),
                    "n": np.zeros((41, 34), dtype=np.int64),
                    "area": np.zeros((41, 34), dtype=np.float64),
                    "sh": np.zeros((41, 34), dtype=np.float64),
                    "t": {k: {} for k in INT_KEYS},
                }
            acc = bio_acc[bk]
            acc["a"] += np.array(b["a"], dtype=np.int64)
            acc["s"] += np.array(b["s"], dtype=np.int64)
            acc["n"] += np.array(b["n"], dtype=np.int64)
            acc["area"] += np.array(b["area"], dtype=np.float64)
            acc["sh"] += np.array(b["sh"], dtype=np.float64)
            for k in INT_KEYS:
                for tr in b.get("t", {}).get(k, []):
                    key = (int(tr[0]), int(tr[1]))
                    acc["t"][k][key] = acc["t"][k].get(key, 0.0) + float(tr[2])
    biomas = {}
    for bk, acc in bio_acc.items():
        t = {}
        for k in INT_KEYS:
            t[k] = [[a, b, round(v, 2)] for (a, b), v in sorted(acc["t"][k].items())]
        biomas[bk] = {
            "a": acc["a"].tolist(),
            "s": [[int(x) for x in row] for row in acc["s"].tolist()],
            "n": acc["n"].tolist(),
            "area": [[round(float(x), 2) for x in row] for row in acc["area"].tolist()],
            "sh": [[round(float(x), 2) for x in row] for row in acc["sh"].tolist()],
            "t": t,
        }
    return mun_data, present, biomas


def nome_regiao(v, nome):
    if not v or not (nome or "").strip():
        return "Sem região informada"
    return nome


def build_meta(mun_data, present):
    muns = read_csv(LEG / "municipios.csv")
    ufs_rows = read_csv(LEG / "ufs.csv")
    bio_rows = read_csv(LEG / "biomas.csv")
    usos = load_usos()

    muns.sort(key=lambda r: int(r["CD_MUN"]))
    meta_muns = []
    ime_map = {}
    int_map = {}
    for r in muns:
        cd = int(r["CD_MUN"])
        cd_uf = int(float(r["CD_UF"]))
        cd_rgi = int(float(r["CD_RGI"]))
        cd_rgint = int(float(r["CD_RGINT"]))
        ime_map.setdefault(cd_rgi, nome_regiao(cd_rgi, r["NM_RGI"]))
        int_map.setdefault(cd_rgint, nome_regiao(cd_rgint, r["NM_RGINT"]))
        m = mun_data.get(str(cd), {})
        meta_muns.append({
            "v": cd,
            "nome": r["NM_MUN"],
            "uf": cd_uf,
            "ime": cd_rgi,
            "int": cd_rgint,
            "f": m.get("f", 0.0),
        })
    ufs = [{"v": int(float(r["CD_UF"])), "sigla": r["SIGLA_UF"], "nome": r["NM_UF"]}
           for r in ufs_rows]
    ufs.sort(key=lambda x: x["sigla"])
    biomas = [{"v": int(r["cd_bm"]), "nome": r["nm_bm"]} for r in bio_rows]
    biomas.append({"v": 0, "nome": "Sem bioma"})
    biomas.sort(key=lambda x: x["v"])

    meta = {
        "anos": YEARS,
        "intervalos": [list(iv) for iv in INTERVALOS],
        "usos": usos,
        "municipios": meta_muns,
        "ufs": ufs,
        "biomas": biomas,
        "imediatas": [{"v": v, "nome": ime_map[v]} for v in sorted(ime_map)],
        "intermediarias": [{"v": v, "nome": int_map[v]} for v in sorted(int_map)],
        "pixel_area_m2": 814.4,
        "fonte": "CSVs/Parquet brutos (IBGE 2025 + MapBiomas C11 + Solo C4)",
        "cobertura": {
            "n": len(present),
            "total": len(meta_muns),
            "atualizado": datetime.now().isoformat(timespec="seconds"),
        },
    }
    return meta


def build_geo():
    gdf = gpd.read_file(MUN_SHP).to_crs(4326)
    gdf["v"] = gdf["CD_MUN"].astype("int64")
    gdf["nome"] = gdf["NM_MUN"]
    gdf["uf"] = gdf["SIGLA_UF"]
    gdf.geometry = gdf.geometry.simplify(0.002, preserve_topology=True)
    geo = gdf[["v", "nome", "uf", "geometry"]].__geo_interface__
    text = "window.DASH_GEO = " + json.dumps(geo, ensure_ascii=False, separators=(",", ":")) + ";"
    tmp = DASH / "geo.js.tmp"
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, DASH / "geo.js")


def patch_file(path, replacements):
    text = path.read_text(encoding="utf-8")
    for old, new in replacements:
        if old not in text:
            raise RuntimeError(f"trecho nao encontrado em {path.name}: {old[:80]!r}")
        text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")


def copy_and_patch_dashboard():
    src = ROOT / "dashboard"
    DASH.mkdir(parents=True, exist_ok=True)
    for f in ["style.css", "extra.css", "app.js"]:
        shutil.copy2(src / f, DASH / f)
    shutil.copy2(ROOT / "index.html", DASH / "index.html")
    if (DASH / "icones").exists():
        shutil.rmtree(DASH / "icones")
    shutil.copytree(ROOT / "icones", DASH / "icones")

    patch_file(DASH / "index.html", [
        ("Estoque de COS × Uso e Cobertura — PR (pixels brutos)",
         "Estoque de COS × Uso e Cobertura — Brasil (pixels brutos)"),
        ("estoque de carbono orgânico do solo (MapBiomas Solo C4) no Paraná",
         "estoque de carbono orgânico do solo (MapBiomas Solo C4) no Brasil"),
        ("e o Uso e Cobertura da Terra no Paraná",
         "e o Uso e Cobertura da Terra no Brasil"),
        ("Cada linha dos CSVs é um pixel de ~30 m.",
         "Cada pixel de ~30 m dos rasters brutos."),
        ("por estado, região intermediária, região imediata",
         "por UF, bioma, região intermediária, região imediata"),
        ('<div class="s">do total do PR</div>', '<div class="s">do total do Brasil</div>'),
        ('<span class="badge" id="covBadge2">—</span>',
         '<span class="badge">5.573 municípios · 27 UFs</span>\n          <span class="badge" id="covBadge2">—</span>'),
        ('href="dashboard/style.css"', 'href="style.css"'),
        ('href="dashboard/extra.css"', 'href="extra.css"'),
        ('src="dashboard/data.js"', 'src="data.js"'),
        ('src="dashboard/geo.js"', 'src="geo.js"'),
        ('src="dashboard/app.js"', 'src="app.js"'),
    ])

    patch_file(DASH / "extra.css", [
        (".chart.map{height:470px}", ".chart.map{height:580px}"),
    ])

    patch_file(DASH / "app.js", [
        ('Os downloads continuam; rode build_dashboard.py novamente e recarregue para atualizar.',
         'Rode build_brasil_dashboard.py novamente após concluir a agregação e recarregue para atualizar.'),
        ('dashboard/data.js não encontrado. Rode <code>python scripts/build_dashboard.py</code> e recarregue.',
         'data.js não encontrado. Rode <code>python scripts/build_brasil_dashboard.py</code> e recarregue.'),
        ('  const INT_BY_V = new Map(INT.map((m) => [m.v, m]));',
         '''  const INT_BY_V = new Map(INT.map((m) => [m.v, m]));
  const UFS = D.meta.ufs || [];
  const BIOMAS = D.meta.biomas || [];
  const UF_BY_V = new Map(UFS.map((u) => [u.v, u]));
  const BIOMA_BY_V = new Map(BIOMAS.map((b) => [b.v, b]));'''),
        ('''  function selecionados() {
    if (S.nivel === "estado") return MUNS.map((m) => m.v);
    if (S.nivel === "intermediaria") return MUNS.filter((m) => m.int === S.id).map((m) => m.v);
    if (S.nivel === "imediata") return MUNS.filter((m) => m.ime === S.id).map((m) => m.v);
    return [S.id];
  }''',
         '''  function selecionados() {
    if (S.nivel === "estado") return MUNS.map((m) => m.v);
    if (S.nivel === "uf") return MUNS.filter((m) => m.uf === S.id).map((m) => m.v);
    if (S.nivel === "intermediaria") return MUNS.filter((m) => m.int === S.id).map((m) => m.v);
    if (S.nivel === "imediata") return MUNS.filter((m) => m.ime === S.id).map((m) => m.v);
    if (S.nivel === "bioma") return [];
    return [S.id];
  }'''),
        ('    if (S.nivel === "estado") return "Paraná (total)";',
         '''    if (S.nivel === "estado") return "Brasil (total)";
    if (S.nivel === "uf") return (UF_BY_V.get(S.id) || {}).nome || "—";
    if (S.nivel === "bioma") return (BIOMA_BY_V.get(S.id) || {}).nome || "—";'''),
        ('''  function firstAvailable(level) {
    const pool = level === "intermediaria" ? INT : level === "imediata" ? IME : MUNS;''',
         '''  function firstAvailable(level) {
    if (level === "uf") {
      const u = UFS.find((u) => MUNS.some((m) => m.uf === u.v && D.municipios[m.v]));
      return (u || UFS[0]).v;
    }
    if (level === "bioma") {
      const b = BIOMAS.find((x) => x.v > 0) || BIOMAS[0] || { v: 1 };
      return b.v;
    }
    const pool = level === "intermediaria" ? INT : level === "imediata" ? IME : MUNS;'''),
        ('''    const opts =
      S.nivel === "intermediaria"
        ? INT.map((x) => ({ v: x.v, label: x.nome }))
        : S.nivel === "imediata"
        ? IME.map((x) => ({ v: x.v, label: x.nome }))
        : MUNS.map((x) => ({ v: x.v, label: x.nome }));''',
         '''    const opts =
      S.nivel === "uf"
        ? UFS.map((x) => ({ v: x.v, label: x.sigla + " — " + x.nome }))
        : S.nivel === "bioma"
        ? BIOMAS.map((x) => ({ v: x.v, label: x.nome }))
        : S.nivel === "intermediaria"
        ? INT.map((x) => ({ v: x.v, label: x.nome }))
        : S.nivel === "imediata"
        ? IME.map((x) => ({ v: x.v, label: x.nome }))
        : MUNS.map((x) => ({ v: x.v, label: x.nome }));'''),
        ('''  function agregar(vs, key) {
    if (CACHE.has(key)) return CACHE.get(key);''',
         '''  function agregar(vs, key) {
    if (S.nivel === "bioma") return biomeAgg(S.id);
    if (CACHE.has(key)) return CACHE.get(key);'''),
        ('''    const out = { A, P, SM, NN, SH, T, presentes };
    CACHE.set(key, out);
    return out;
  }
''',
         '''    const out = { A, P, SM, NN, SH, T, presentes };
    CACHE.set(key, out);
    return out;
  }

  function biomeAgg(id) {
    const b = D.biomas[String(id)];
    if (!b) {
      return {
        A: Array.from({ length: NY }, () => new Float64Array(NU)),
        P: Array.from({ length: NY }, () => new Float64Array(NU)),
        SM: Array.from({ length: NY }, () => new Float64Array(NU)),
        NN: Array.from({ length: NY }, () => new Float64Array(NU)),
        SH: Array.from({ length: NY }, () => new Float64Array(NU)),
        T: {}, presentes: 1,
      };
    }
    const T = {};
    INTERVAL_KEYS.forEach((k) => {
      const arr = new Float64Array(NU * NU);
      (b.t[k] || []).forEach((tr) => { arr[tr[0] * NU + tr[1]] = tr[2]; });
      T[k] = arr;
    });
    return { A: b.area, P: b.a, SM: b.s, NN: b.n, SH: b.sh, T, presentes: 1 };
  }
'''),
        ('    $("#kMun").textContent = fmt0(agg.presentes) + " / " + fmt0(selN);',
         '    $("#kMun").textContent = S.nivel === "bioma" ? "—" : fmt0(agg.presentes) + " / " + fmt0(selN);'),
        ('''    $("#nivelSel").innerHTML =
      '<option value="estado">Estado total</option>' +
      '<option value="intermediaria">Região intermediária</option>' +
      '<option value="imediata">Região imediata</option>' +
      '<option value="municipio">Município</option>';''',
         '''    $("#nivelSel").innerHTML =
      '<option value="estado">Brasil total</option>' +
      '<option value="uf">UF</option>' +
      '<option value="bioma">Bioma</option>' +
      '<option value="intermediaria">Região intermediária</option>' +
      '<option value="imediata">Região imediata</option>' +
      '<option value="municipio">Município</option>';'''),
    ])


LOADER = r'''<script>
(function () {
  var ov = document.createElement("div");
  ov.style.cssText = "position:fixed;inset:0;z-index:99999;display:flex;align-items:center;justify-content:center;background:#f6f3ec;color:#3b3630;font:600 15px system-ui,sans-serif;text-align:center;padding:24px";
  ov.textContent = "Carregando o dashboard do Brasil…";
  document.body.appendChild(ov);
  function fail(msg) { ov.textContent = "Falha ao carregar: " + msg; }
  function loadJson(name) {
    return fetch(name, { cache: "force-cache" }).then(function (r) {
      if (!r.ok) throw new Error(name + " (HTTP " + r.status + ")");
      return r.arrayBuffer();
    }).then(function (buf) {
      var u8 = new Uint8Array(buf);
      if (u8[0] === 0x1f && u8[1] === 0x8b) {
        if (typeof DecompressionStream === "undefined") {
          throw new Error("navegador sem suporte a DecompressionStream");
        }
        var ds = new DecompressionStream("gzip");
        return new Response(new Blob([u8]).stream().pipeThrough(ds)).text();
      }
      return new TextDecoder().decode(u8);
    }).then(function (txt) { return JSON.parse(txt); });
  }
  loadJson("data.json.gz").then(function (d) {
    window.DASH_DATA = d;
    return loadJson("geo.json.gz");
  }).then(function (g) {
    window.DASH_GEO = g;
    return new Promise(function (res, rej) {
      var s = document.createElement("script");
      s.src = "app.js";
      s.onload = res;
      s.onerror = function () { rej(new Error("app.js")); };
      document.body.appendChild(s);
    });
  }).then(function () {
    setTimeout(function () { ov.remove(); }, 300);
  }).catch(function (e) { fail(e && e.message ? e.message : String(e)); });
})();
</script>'''

README = '''# Dashboard Brasil — Estoque de COS × Uso e Cobertura

Página estática para GitHub Pages com os agregados dos **5.573 municípios** do Brasil.

## Arquivos

- `index.html` — página do dashboard.
- `data.json.gz` — agregados por município/bioma/UF (≈{data_mb:.1f} MB comprimidos).
- `geo.json.gz` — malha municipal simplificada (≈{geo_mb:.1f} MB comprimidos).
- `app.js`, `style.css`, `extra.css`, `icones/` — código e imagens.
- `.nojekyll` — evita o processamento do Jekyll no GitHub Pages.

Os arquivos `.gz` são baixados e descomprimidos no navegador com `DecompressionStream`.
Por isso a página precisa ser servida por **HTTP(S)**; abrir `index.html` como `file://`
não funciona (o navegador bloqueia o `fetch` local).

## Publicar no GitHub Pages

1. Crie um repositório vazio no GitHub.
2. Neste diretório:

   ```bash
   git init
   git add .
   git commit -m "Dashboard Brasil - COS x uso e cobertura"
   git branch -M main
   git remote add origin https://github.com/USUARIO/REPO.git
   git push -u origin main
   ```

3. No repositório: **Settings → Pages → Source** = `Deploy from a branch`;
   **Branch** = `main` e pasta `/ (root)`; salve.
4. Aguarde o build e acesse `https://USUARIO.github.io/REPO/`.

> Não use Git LFS: o GitHub Pages não publica arquivos que ficam no LFS.
> Envie o `data.json.gz` e o `geo.json.gz` diretamente no commit (o `git push`
> normal aceita; o upload pelo navegador tem limite de 25 MB por arquivo).

## Teste local

```bash
python -m http.server 8000
```

Depois abra `http://localhost:8000`.

## Números (2025)

- 5.573 municípios e 9.779.062.518 pixels.
- Área total: 850.936.086 ha (8,51 milhões de km²).
- Estoque de COS (0–30 cm): 39,56 Gt (média ponderada ~48 t/ha).

## Observações

- Requer navegador moderno com `DecompressionStream` (Chrome/Edge, Firefox 113+, Safari 16.4+).
- Primeiro carregamento: ~{total_mb:.0f} MB de download e ~126 MB de JSON
  descomprimido/parseado; os carregamentos seguintes usam o cache do navegador.
- Uso e cobertura: MapBiomas Coleção 11 (30 m).
- COS 0–30 cm: MapBiomas Solo Coleção 4 (t/ha).
- Malhas: IBGE 2025; biomas do MapBiomas.
- Valores brutos, sem reclassificação ou filtro de anomalias.
'''


def publish_site(pub, data_json):
    pub = Path(pub)
    pub.mkdir(parents=True, exist_ok=True)

    data_gz = pub / "data.json.gz"
    with gzip.open(data_gz, "wb", compresslevel=9) as f:
        f.write(data_json.encode("utf-8"))

    geo_text = (DASH / "geo.js").read_text(encoding="utf-8")
    geo_json = geo_text[geo_text.index("=") + 1:].strip().rstrip(";")
    geo_gz = pub / "geo.json.gz"
    with gzip.open(geo_gz, "wb", compresslevel=9) as f:
        f.write(geo_json.encode("utf-8"))

    for f in ["app.js", "style.css", "extra.css"]:
        shutil.copy2(DASH / f, pub / f)
    if (pub / "icones").exists():
        shutil.rmtree(pub / "icones")
    shutil.copytree(DASH / "icones", pub / "icones")

    html = (DASH / "index.html").read_text(encoding="utf-8")
    pat = re.compile(r'<script src="data\.js"></script>\s*<script src="geo\.js"></script>\s*<script src="app\.js"></script>')
    html, n = pat.subn(lambda m: LOADER, html, count=1)
    if n != 1:
        raise RuntimeError("bloco data.js/geo.js/app.js nao encontrado no index.html")
    (pub / "index.html").write_text(html, encoding="utf-8")
    (pub / ".nojekyll").write_text("", encoding="utf-8")
    total_mb = (data_gz.stat().st_size + geo_gz.stat().st_size) / 1e6
    (pub / "README.md").write_text(
        README.format(data_mb=data_gz.stat().st_size / 1e6,
                      geo_mb=geo_gz.stat().st_size / 1e6,
                      total_mb=total_mb),
        encoding="utf-8")
    print(f"publish: {pub} | data {data_gz.stat().st_size/1e6:.1f} MB | "
          f"geo {geo_gz.stat().st_size/1e6:.1f} MB | total {total_mb:.1f} MB")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--skip-geo", action="store_true")
    p.add_argument("--skip-dash", action="store_true")
    p.add_argument("--publish", metavar="DIR", default="",
                   help="prepara uma pasta estatica pronta para GitHub Pages")
    p.add_argument("--treinamento", default=str(TREIN_CSV),
                   help="CSV id,carbono_gm2,year,uso_c11,uso_c11_nome")
    args = p.parse_args()
    DASH.mkdir(parents=True, exist_ok=True)

    mun_data, present, biomas = load_aggregates()
    meta = build_meta(mun_data, present)
    trein = load_treinamento(args.treinamento)
    payload = {"meta": meta, "municipios": mun_data, "biomas": biomas, "treinamento": trein}
    print(f"treinamento: {len(trein)} classes | {sum(v['n'] for v in trein.values())} pontos validos")
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    tmp = DASH / "data.js.tmp"
    tmp.write_text("window.DASH_DATA = " + body + ";", encoding="utf-8")
    os.replace(tmp, DASH / "data.js")
    print(f"data.js: {len(present)} municipios | {len(biomas)} biomas | {(DASH / 'data.js').stat().st_size/1e6:.1f} MB")

    if not args.skip_geo:
        build_geo()
        print(f"geo.js: {(DASH / 'geo.js').stat().st_size/1e6:.1f} MB")
    if not args.skip_dash:
        copy_and_patch_dashboard()
        print("dashboard: index.html, app.js, css e icones prontos")
    if args.publish:
        publish_site(args.publish, body)


if __name__ == "__main__":
    main()
