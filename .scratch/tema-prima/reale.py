"""reale.py — le righe del profilo reale (proxy locale) con i parametri correnti.

IL PROFILO VERO. Le righe buone che il proprietario non vuole perdere sono quelle di `REOZrGNRr3`
(*Anime shōnen*, *Isekai · Magia*, *Dark fantasy*, *Fantascienza post-apocalittica*, *Magia*,
*Animazione d'autore*, *Animazione 3D*, *Neo-noir*, *Medical drama*, *Supereroi*, *Sitcom*,
*Altri come Avatar*). Il payload che l'app manda (41 semi serie + 21 film) sta solo sul server
(`/tmp/payload_reale.json`) e il brief vieta SSH: qui si usa il miglior proxy disponibile in
locale, `.scratch/payload-warnok.json` (476 semi: la cronologia COMPLETA dello stesso account,
filtrata sui titoli presenti in canone). E' piu' grande del payload vero, quindi la verifica e'
piu' severa (piu' coppie, piu' modo di sbagliare) ma non identica: va letta come "non ho rotto
niente di evidente", non come la misura di accettazione.

    py -3 .scratch/tema-prima/reale.py
    py -3 .scratch/tema-prima/reale.py --param CLUSTERING_TEMA_IDF_MIN=6
"""
from __future__ import annotations

import json
import sys

sys.path.insert(0, "services")

import graph.canon as K  # noqa: E402
import graph.parametri as P  # noqa: E402
from graph.interessi import scaffali  # noqa: E402
from graph.servizio import get_engine_v45  # noqa: E402

BENE = ["Anime shōnen", "Isekai", "Dark fantasy", "Fantascienza post-apocalittica", "Magia",
        "Animazione d'autore", "Animazione 3D", "Neo-noir", "Medical drama", "Supereroi",
        "Sitcom", "Altri come Avatar"]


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

    engine = get_engine_v45()
    TIT = K.metadati()["TIT"]
    semi = [s for s in json.load(open(".scratch/payload-warnok.json", encoding="utf-8"))["semi"]
            if s["key"] in engine.row_of]
    print(f"proxy: {len(semi)} semi · PROVA_TEMA={getattr(P, 'CLUSTERING_PROVA_TEMA', None)} "
          f"IDF_MIN={getattr(P, 'CLUSTERING_TEMA_IDF_MIN', None)}")
    tot_nom = 0
    tutti: list[str] = []
    for med in ("movie", "series"):
        ss = [s for s in semi if s["key"].startswith("tv:") == (med == "series")]
        shs = scaffali(engine=engine, semi=ss, medium=med, n=16, cap=100)
        nom = [s.nome for s in shs if s.nome_fonte != "perche_hai_visto"]
        tot_nom += len(nom)
        tutti += nom
        print(f"\n== {med}: {len(shs)} righe, {len(nom)} nominate")
        for s in shs:
            testa = ", ".join(str(TIT[engine.row_of[t["key"]]])[:22]
                              for t in (s.titoli or [])[:2] if t.get("key") in engine.row_of)
            print(f"  {s.nome_fonte:16s} {s.size:2d} {s.nome[:40]:40s} | {testa}")
    print(f"\nrighe nominate totali: {tot_nom}")
    perse = [b for b in BENE if not any(b.lower() in n.lower() for n in tutti)]
    print(f"righe buone non piu' presenti: {perse if perse else 'nessuna'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
