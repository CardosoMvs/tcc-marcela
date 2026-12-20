#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Agrega os Parquets pixel a pixel do Brasil em:
  - municipio x ano x uso: contagem, soma de COS, pixels validos, transicoes
  - bioma x ano x uso: idem, com area/ha e estoque/t calculados por municipio
  - totais por UF/estado (derivados dos municipios)

Saida: F:/mapbiomas-analise-pixel/processado/agregados/uf=XX.json
       F:/mapbiomas-analise-pixel/processado/checkpoints/agg_XX.json

Uso:
  python scripts/brasil_agregados.py --uf SE
  python scripts/brasil_agregados.py --all --workers 4
"""

import argparse
import ctypes
import importlib.util
import json
import logging
import os
import re
import shutil
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

_spec = importlib.util.find_spec("rasterio")
if _spec and _spec.submodule_search_locations:
    _proj = os.path.join(list(_spec.submodule_search_locations)[0], "proj_data")
    if os.path.isdir(_proj):
        os.environ["PROJ_LIB"] = _proj
        os.environ["PROJ_DATA"] = _proj

import numpy as np
import pandas as pd
import psutil
import pyarrow.parquet as pq

DATA = Path(r"F:\mapbiomas-analise-pixel")
OUT = DATA / "processado"
PIXEL = OUT / "pixel"
AGG = OUT / "agregados"
PART = OUT / "partials"
PART_VERSION = 1
LEG = OUT / "legendas"
USO_LEG = Path(r"D:\Marcos\Github\tcc-marcela\gee\legendas\legenda_uso_mapbiomas_col11.csv")

YEARS = list(range(1985, 2026))
INTERVALOS = [(1985, 1995), (1995, 2005), (2005, 2015), (2015, 2025),
              (1985, 2025), (2005, 2025)]
INT_KEYS = [f"{a}-{b}" for a, b in INTERVALOS]
NU = 34
N_BIOMA = 8  # 1..7 biomas + indice 7 = sem bioma (cd_bm 0)


def setup_logger():
    (OUT / "logs").mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("brasil_agregados")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(OUT / "logs" / "agregados.log", encoding="utf-8")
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


def load_use_legend():
    import csv
    usos = [{"cod": 0, "nome": "Sem dado", "cor": "#b3b9bf"}]
    with open(USO_LEG, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            usos.append({"cod": int(r["class_id"]), "nome": r["class_name_pt_br"].strip(),
                         "cor": r["hex_code"].strip()})
    code_to_idx = np.zeros(256, dtype=np.int16)
    for i, u in enumerate(usos):
        code_to_idx[u["cod"]] = i
    return usos, code_to_idx


def aggregate_state(sigla, force=False, keep=True, pause=0.0):
    logger = setup_logger()
    try:
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass
    done = OUT / "checkpoints" / f"agg_{sigla}.json"
    if done.exists() and not force:
        logger.info(f"[{sigla}] agregados ja concluidos; pulando")
        shutil.rmtree(PART / f"uf={sigla}", ignore_errors=True)
        return {"uf": sigla, "status": "skip"}

    mun = pd.read_csv(LEG / "municipios.csv", sep=";", encoding="utf-8-sig")
    ufs = pd.read_csv(LEG / "ufs.csv", sep=";", encoding="utf-8-sig")
    bio_leg = pd.read_csv(LEG / "biomas.csv", sep=";", encoding="utf-8-sig")
    usos, code_to_idx = load_use_legend()

    uf_row = ufs[ufs["SIGLA_UF"] == sigla]
    if uf_row.empty:
        raise RuntimeError(f"UF {sigla} nao encontrada")
    uf_code = int(uf_row.iloc[0]["CD_UF"])
    st = mun[mun["CD_UF"] == uf_code].copy()
    st = st.sort_values("CD_MUN").reset_index(drop=True)
    if st.empty:
        raise RuntimeError(f"sem municipios para {sigla}")
    n_mun = len(st)
    cds = st["CD_MUN"].astype("int64").to_numpy()
    area_ha = st["AREA_KM2"].to_numpy(dtype=np.float64) * 100.0
    max_cd = int(cds.max())
    lut = np.full(max_cd + 1, -1, dtype=np.int32)
    for i, cd in enumerate(cds):
        lut[cd] = i

    A = np.zeros((n_mun, N_BIOMA, len(YEARS), NU), dtype=np.int64)
    S = np.zeros((n_mun, N_BIOMA, len(YEARS), NU), dtype=np.float64)
    Nn = np.zeros((n_mun, N_BIOMA, len(YEARS), NU), dtype=np.int64)
    T = np.zeros((n_mun, N_BIOMA, len(INTERVALOS), NU, NU), dtype=np.int64)

    files = sorted((PIXEL / f"uf={sigla}").glob("*.parquet"))
    if not files:
        raise RuntimeError(f"sem tiles para {sigla}")
    part_dir = PART / f"uf={sigla}"
    part_dir.mkdir(parents=True, exist_ok=True)
    logger.info(f"[{sigla}] {n_mun} municipios, {len(files)} tiles")

    cols = ["CD_MUN", "cd_bm"] + [f"uso_{y}" for y in YEARS] + [f"cos_{y}" for y in YEARS]
    t0 = time.time()
    rows_total = 0
    cached = 0
    for it, path in enumerate(files, 1):
        part_path = part_dir / (path.stem + ".npz")
        data = None
        if part_path.exists():
            try:
                with np.load(part_path) as z:
                    if int(z["v"]) == PART_VERSION:
                        data = (z["uniq"].astype(np.int64), int(z["n_ok"]),
                                z["A"].copy(), z["S"].copy(), z["Nn"].copy(), z["T"].copy())
                        cached += 1
            except Exception:
                data = None

        if data is None:
            tbl = pq.read_table(path, columns=cols)
            mun_v = tbl["CD_MUN"].to_numpy()
            bio_v = tbl["cd_bm"].to_numpy().astype(np.int16)
            mi = lut[mun_v]
            bi = np.where((bio_v >= 1) & (bio_v <= 7), bio_v.astype(np.int16) - 1, 7)
            ok = (mi >= 0)
            if not ok.all():
                mun_v = mun_v[ok]; bio_v = bio_v[ok]; mi = mi[ok]; bi = bi[ok]
            if mi.size == 0:
                uniq = np.empty(0, dtype=np.int64)
                n_ok = 0
                A_loc = np.zeros((0, len(YEARS), NU), dtype=np.int64)
                S_loc = np.zeros((0, len(YEARS), NU), dtype=np.float64)
                Nn_loc = np.zeros((0, len(YEARS), NU), dtype=np.int64)
                T_loc = np.zeros((0, len(INTERVALOS), NU, NU), dtype=np.int64)
            else:
                combo = mi.astype(np.int32) * N_BIOMA + bi
                uniq, inv = np.unique(combo, return_inverse=True)
                n_combo = uniq.size
                n_ok = inv.size
                A_loc = np.zeros((n_combo, len(YEARS), NU), dtype=np.int64)
                S_loc = np.zeros((n_combo, len(YEARS), NU), dtype=np.float64)
                Nn_loc = np.zeros((n_combo, len(YEARS), NU), dtype=np.int64)
                T_loc = np.zeros((n_combo, len(INTERVALOS), NU, NU), dtype=np.int64)

                for j, y in enumerate(YEARS):
                    use = tbl[f"uso_{y}"].to_numpy()[ok]
                    ui = code_to_idx[use]
                    key = inv * NU + ui
                    cnt = np.bincount(key, minlength=n_combo * NU).reshape(n_combo, NU)
                    A_loc[:, j, :] += cnt

                    cos = tbl[f"cos_{y}"].to_numpy()[ok]
                    valid = cos != 0
                    if valid.any():
                        keyv = key[valid]
                        cv = cos[valid].astype(np.float64)
                        S_loc[:, j, :] += np.bincount(keyv, weights=cv, minlength=n_combo * NU).reshape(n_combo, NU)
                        Nn_loc[:, j, :] += np.bincount(keyv, minlength=n_combo * NU).reshape(n_combo, NU)

                for k, (ya, yb) in enumerate(INTERVALOS):
                    ua = code_to_idx[tbl[f"uso_{ya}"].to_numpy()[ok]]
                    ub = code_to_idx[tbl[f"uso_{yb}"].to_numpy()[ok]]
                    key = inv * NU * NU + ua * NU + ub
                    cnt = np.bincount(key, minlength=n_combo * NU * NU).reshape(n_combo, NU, NU)
                    T_loc[:, k, :, :] += cnt

            tmp = part_path.with_name(part_path.name + ".tmp")
            with open(tmp, "wb") as fh:
                np.savez_compressed(fh, v=np.int64(PART_VERSION),
                                    uniq=uniq.astype(np.int64), n_ok=np.int64(n_ok),
                                    A=A_loc, S=S_loc, Nn=Nn_loc, T=T_loc)
            os.replace(tmp, part_path)
            data = (uniq, n_ok, A_loc, S_loc, Nn_loc, T_loc)

        uniq, n_ok, A_loc, S_loc, Nn_loc, T_loc = data
        cm = (uniq // N_BIOMA).astype(np.int32)
        cb = (uniq % N_BIOMA).astype(np.int32)
        A[cm, cb, :, :] += A_loc
        S[cm, cb, :, :] += S_loc
        Nn[cm, cb, :, :] += Nn_loc
        T[cm, cb, :, :, :] += T_loc

        rows_total += n_ok
        if it % 20 == 0 or it == 1:
            logger.info(f"[{sigla}] tile {it}/{len(files)} | {rows_total:,} px | "
                        f"{(time.time()-t0)/60:.1f} min | cache {cached}")
        keep_awake(keep)
        if pause:
            time.sleep(pause)

    # f por municipio = area oficial / numero de pixels
    npixels = A[:, :, 0, :].sum(axis=(1, 2)).astype(np.float64)
    f = np.where(npixels > 0, area_ha / npixels, 0.0)

    a_mun = A.sum(axis=1)
    s_mun = S.sum(axis=1)
    n_mun_arr = Nn.sum(axis=1)
    t_mun = T.sum(axis=1)

    # bioma: area e estoque calibrados por municipio
    fb = f[:, None, None, None]
    a_bio = A.sum(axis=0)
    s_bio = S.sum(axis=0)
    n_bio = Nn.sum(axis=0)
    area_bio = (A * fb).sum(axis=0)
    sh_bio = (S * fb).sum(axis=0)
    t_bio_counts = T.sum(axis=0)
    ta_bio = (T * f[:, None, None, None, None]).sum(axis=0)

    # transitions sparse por municipio (contagens)
    t_by_mun = []
    for m in range(n_mun):
        d = {}
        for k, key in enumerate(INT_KEYS):
            arr = t_mun[m, k, :, :]
            fi, ti = np.nonzero(arr)
            d[key] = [[int(a), int(b), int(arr[a, b])] for a, b in zip(fi, ti)]
        t_by_mun.append(d)

    # transitions sparse por bioma (area ha)
    t_bio_sp = {}
    for k, key in enumerate(INT_KEYS):
        arr = ta_bio[:, k, :, :]
        triples = []
        for b in range(N_BIOMA):
            fi, ti = np.nonzero(arr[b])
            for a, c in zip(fi, ti):
                triples.append([int(a), int(c), round(float(arr[b, a, c]), 2)])
        t_bio_sp[key] = triples

    municipios = {}
    for m, cd in enumerate(cds):
        municipios[str(int(cd))] = {
            "a": a_mun[m].tolist(),
            "s": [[round(float(x), 1) for x in row] for row in s_mun[m].tolist()],
            "n": n_mun_arr[m].tolist(),
            "t": t_by_mun[m],
            "f": round(float(f[m]), 10),
        }

    biomas = {}
    for b in range(N_BIOMA):
        cd_key = str(b + 1) if b < 7 else "0"
        biomas[cd_key] = {
            "a": a_bio[b].tolist(),
            "s": [[round(float(x), 1) for x in row] for row in s_bio[b].tolist()],
            "n": n_bio[b].tolist(),
            "area": [[round(float(x), 2) for x in row] for row in area_bio[b].tolist()],
            "sh": [[round(float(x), 2) for x in row] for row in sh_bio[b].tolist()],
            "t": {},
        }
    # transitions area by biome (sparse), per interval
    for k, key in enumerate(INT_KEYS):
        arr = ta_bio[:, k, :, :]
        for b in range(N_BIOMA):
            fi, ti = np.nonzero(arr[b])
            cd_key = str(b + 1) if b < 7 else "0"
            biomas[cd_key]["t"][key] = [
                [int(a), int(c), round(float(arr[b, a, c]), 2)] for a, c in zip(fi, ti)
            ]

    payload = {
        "uf": sigla,
        "sigla": sigla,
        "municipios": municipios,
        "biomas": biomas,
        "n_municipios": n_mun,
        "n_tiles": len(files),
        "pixels": int(npixels.sum()),
        "elapsed_s": round(time.time() - t0, 1),
    }
    AGG.mkdir(parents=True, exist_ok=True)
    out = AGG / f"uf={sigla}.json"
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, out)
    done.parent.mkdir(parents=True, exist_ok=True)
    done.write_text(json.dumps({"uf": sigla, "status": "done", "pixels": int(npixels.sum()),
                                "municipios": n_mun, "tiles": len(files),
                                "elapsed_s": round(time.time() - t0, 1)},
                               ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"[{sigla}] CONCLUIDO: {int(npixels.sum()):,} px | {n_mun} municipios | "
                f"{len(files)} tiles | {(time.time()-t0)/60:.1f} min | {out.stat().st_size/1e6:.1f} MB")
    shutil.rmtree(part_dir, ignore_errors=True)
    return {"uf": sigla, "status": "done", "pixels": int(npixels.sum())}


def run_all(siglas, workers, logger, keep=True, force=False, pause=0.0):
    if workers <= 1:
        for s in siglas:
            try:
                aggregate_state(s, force=force, keep=keep, pause=pause)
            except Exception as e:
                logger.error(f"[{s}] erro: {e}")
        return
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(aggregate_state, s, force, keep, pause): s for s in siglas}
        for fut in as_completed(futs):
            s = futs[fut]
            try:
                r = fut.result()
                logger.info(f"[{s}] futuro concluido: {r.get('status')}")
            except Exception as e:
                logger.error(f"[{s}] erro no processo: {e}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--uf")
    p.add_argument("--all", action="store_true")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--force", action="store_true")
    p.add_argument("--no-keep-awake", action="store_true")
    p.add_argument("--sleep", type=float, default=0.0,
                   help="pausa em segundos entre tiles (modo leve)")
    args = p.parse_args()
    AGG.mkdir(parents=True, exist_ok=True)
    (OUT / "checkpoints").mkdir(parents=True, exist_ok=True)
    logger = setup_logger()

    if not args.uf and not args.all:
        raise SystemExit("use --uf SE ou --all")

    lock = OUT / "locks" / "brasil_agregados.lock"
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
            ufs = pd.read_csv(LEG / "ufs.csv", sep=";", encoding="utf-8-sig")
            siglas = sorted(ufs["SIGLA_UF"].tolist())
        else:
            siglas = [args.uf.upper()]
        run_all(siglas, args.workers, logger, not args.no_keep_awake, args.force, args.sleep)
    finally:
        release_awake(not args.no_keep_awake)
        lock.unlink(missing_ok=True)
        logger.info("fim dos agregados")


if __name__ == "__main__":
    main()
