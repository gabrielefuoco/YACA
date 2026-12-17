"""candidati.py — le righe di cluster PRIMA della guardia sulla testa (ticket 21).

La guardia scarta le righe il cui nome la testa non conferma: sono proprio quelle che il canale
strutturale potrebbe riabilitare. Qui si spegne la guardia (monkeypatch di `confermato` -> True) e
si stampa ogni riga servita col suo nome, la sua testa, i registi e gli studi dei primi 5 titoli.

    py -3 .scratch/tema-prima/candidati.py --reale
"""
from __future__ import annotations

import json
import sys
import time

sys.path.insert(0, "services")
sys.path.insert(0, ".scratch/tema-prima")

import graph.canon as K  # noqa: E402
import graph.interessi as I  # noqa: E402
import graph.tassonomia as T  # noqa: E402
import struttura  # noqa: E402


def main() -> int:
    T.confermato = lambda c, v: True          # la guardia non esiste, per questa misura
    I.confermato = T.confermato
    from graph.servizio import get_engine_v45
    engine = get_engine_v45()
    payload = json.load(open(".scratch/payload_reale.json", encoding="utf-8"))
    adesso = time.time() * 1000.0
    TIT = K.metadati()["TIT"]
    for med, blocco in payload["media"].items():
        m_type = "series" if med == "series" else "movie"
        pref = "tv" if m_type == "series" else "movie"
        semi = []
        for tid in blocco["seeds"]:
            key = f"{pref}:{int(tid)}"
            if key not in engine.row_of:
                continue
            voce = {"key": key, "tipo": blocco["tipi"].get(tid, "watched"),
                    "plays": float(blocco.get("plays", {}).get(tid, 1.0)), "medium": m_type}
            ts = blocco.get("ultimaVisione", {}).get(tid)
            if ts:
                voce["eta_giorni"] = max(0.0, (adesso - float(ts)) / 86_400_000.0)
            semi.append(voce)
        righe = I.scaffali(engine=engine, semi=semi, medium=m_type, n=16, cap=100)
        print(f"\n=== {m_type} · {len(righe)} righe ===")
        for sh in righe:
            testa = []
            for t in (sh.titoli or []):
                r = engine.row_of.get(str((t or {}).get("key") or ""))
                testa.append({"key": (t or {}).get("key"),
                              "titolo": str(TIT[r]) if r is not None else None})
            struttura.stampa_testa(
                testa,
                f"{sh.nome!r} fonte={sh.nome_fonte} semi={sh.size} conferme={sh._conferme}"
                f"{' [mini]' if getattr(sh, 'is_miniriga', False) else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
