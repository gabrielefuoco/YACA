"""Dettaglio: quali semi della VECCHIA ricostruzione cadono nel canone ma su un altro titolo.

La vecchia ricostruzione prende il suffisso numerico di `itemId`: per `tt0095327` quel numero e'
l'IMDB id (95327), non il tmdbId (12477). Quando il numero capita per caso su una riga del canone,
il seme e' FALSO ma entra lo stesso: e' il caso `tv:10` (Monster -> «All in Good Faith», 1985).
"""
import json
import re
import sys

sys.path.insert(0, "/app/services")
sys.path.insert(0, "/tmp/diag")

from graph import canon as K

keys, row_of, N, is_tv = K.titoli()
m = K.metadati()
TIT = m.get("TIT")
ANNO = [int(x) for x in m["ANNO"]]

old = json.load(open("/tmp/seeds_reoz.json"))
prod = json.load(open("/tmp/semi_prod.json"))


def num(v):
    mm = re.search(r"(\d+)$", str(v) or "")
    return int(mm.group(1)) if mm else None


fed = {("movie:" if med == "movie" else "tv:") + str(int(k)) for med, v in prod.items() for k, _w in v["seeds"]}
nome = {}
for it in old["items"]:
    if it["removed"]:
        continue
    t = num(it["id"])
    if not t:
        continue
    k = ("tv:" if it["type"] in ("series", "tv", "anime") else "movie:") + str(t)
    nome.setdefault(k, (str(it["id"]), it.get("name")))

for k in sorted(nome):
    if k in row_of and k not in fed:
        r = row_of[k]
        item_id, n = nome[k]
        tit = str(TIT[r])
        coerente = bool(n) and str(n).lower()[:8] in tit.lower()
        print(f"{k:12s} itemId={item_id:18s} DB={str(n)[:30]:32s} canone={tit[:32]:34s} {ANNO[r]} "
              f"{'' if coerente else '<-- ALTRO TITOLO'}")
