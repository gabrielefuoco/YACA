"""_diag_g13b.py — copertura semi del profilo VERO + stato dei semi citati nei ticket 49/50.

    py -3 .scratch/tema-prima/_diag_g13b.py [--param NOME=valore]...

Stampa: copertura per medium (semi in canone coperti da `sh.seeds_indices` | in `semi_membri`),
e per ogni seme non coperto il nome. Con `--tutti` elenca anche i coperti con la riga che li copre.
"""
from __future__ import annotations

import json
import sys
import time

sys.path.insert(0, "services")

import graph.canon as K  # noqa: E402
import graph.parametri as P  # noqa: E402
from graph.interessi import scaffali  # noqa: E402
from graph.servizio import get_engine_v45  # noqa: E402


def main() -> int:
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--param":
            nome, _, valore = args[i + 1].partition("=")
            attuale = getattr(P, nome, None)
            if isinstance(attuale, bool):
                nuovo: object = valore.lower() in ("1", "true", "si", "yes", "on")
            elif isinstance(attuale, int):
                nuovo = int(valore)
            elif isinstance(attuale, float):
                nuovo = float(valore)
            else:
                nuovo = valore
            setattr(P, nome, nuovo)
            i += 2
            continue
        i += 1
    tutti = "--tutti" in args

    engine = get_engine_v45()
    TIT = K.metadati()["TIT"]
    payload = json.load(open(".scratch/payload_reale.json", encoding="utf-8"))
    adesso_ms = time.time() * 1000.0
    tot = cop = 0
    for med, blocco in payload["media"].items():
        m_type = "series" if med == "series" else "movie"
        pref = "tv" if m_type == "series" else "movie"
        semi = []
        chiavi_canone = []
        for tid in blocco["seeds"]:
            key = f"{pref}:{int(tid)}"
            if key not in engine.row_of:
                continue
            chiavi_canone.append(key)
            voce = {"key": key, "tipo": blocco["tipi"].get(tid, "watched"),
                    "plays": float(blocco.get("plays", {}).get(tid, 1.0)), "medium": m_type}
            ts = blocco.get("ultimaVisione", {}).get(tid)
            if ts:
                voce["eta_giorni"] = max(0.0, (adesso_ms - float(ts)) / 86_400_000.0)
            semi.append(voce)
        t0 = __import__("time").perf_counter()
        righe = scaffali(engine=engine, semi=semi, medium=m_type, n=16, cap=100)
        dt = __import__("time").perf_counter() - t0
        coperti: dict[str, str] = {}
        membri: set[str] = set()
        for sh in righe:
            for s_ in sh.seeds_indices:
                if 0 <= int(s_) < len(chiavi_canone):
                    coperti[chiavi_canone[int(s_)]] = str(sh.nome)
            for m in (sh.semi_membri or []):
                k = f"{'tv' if m['medium'] in ('tv', 'series') else 'movie'}:{m['tmdbId']}"
                if k in chiavi_canone:
                    membri.add(k)
        tot += len(chiavi_canone)
        cop += len(coperti)
        print(f"\n=== {m_type}: {len(chiavi_canone)} semi in canone · {len(righe)} righe · "
              f"coperti {len(coperti)} · in semi_membri {len(membri)} · {dt*1000:.0f} ms ===")
        for sh in righe:
            print(f"  {sh.nome!r:40s} semi={sh.size} membri={len(sh.semi_membri or [])} "
                  f"fonte={sh.nome_fonte} assorbiti={getattr(sh, '_assorbito', None)}")
        for k in chiavi_canone:
            r = engine.row_of[k]
            if k in coperti:
                if tutti:
                    print(f"    OK   {k:14s} {str(TIT[r])[:40]:42s} -> {coperti[k]}")
            else:
                print(f"    PERSO {k:14s} {str(TIT[r])[:44]:46s} tipo={blocco['tipi'].get(int(k.split(':')[1]))} "
                      f"plays={blocco.get('plays', {}).get(int(k.split(':')[1]))}")
    print(f"\nCOPERTURA TOTALE: {cop}/{tot} = {100.0*cop/max(tot,1):.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
