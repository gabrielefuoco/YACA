"""test_tema_prima_giro8.py — i test del giro 8 (ticket 31-36).

Cosa coprono, ticket per ticket:
  · 31 — `GENRE_MASK` nell'artefatto, il predicato a firma (CNF) su *Documentari sportivi* e
    *Animazione per famiglie*, il Width Index offline che segnala le voci larghe;
  · 32 — il `broad` non esce nudo NEMMENO dal ramo `tema`, la specializzazione costruttiva
    verificata in testa, il massimo di due slot nel nome, `Q(r)` come utilita' del pool;
  · 34 — `seleziona_lunghezza_ottima`: 0 FALSE nella testa, la nicchia da 8-10 titoli sopravvive;
  · 35 — il cancello finale unico (`collisione_pool`), l'Exclusive Peeling, la regola dei >= 2
    semi, il gate a due regimi;
  · 36 — l'artefatto `pagerank-globale.npy` e il Profile Lift (che non cambia la purezza).
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest

from graph import parametri as P
from graph import tassonomia as T
from graph.interessi import (
    cancello_finale_righe,
    collisione_pool,
    costruisci_pool,
    nome_con_prefisso_formato,
    proietta_su_concetto,
    seleziona_lunghezza_ottima,
)

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"


# ----------------------------------------------------------------------------------------------
# TICKET 31 — GENRE_MASK, predicato a firma, Width Index
# ----------------------------------------------------------------------------------------------
def test_genre_mask_nell_artefatto():
    """`GENRE_MASK` e' nell'artefatto del canone: uint32, una riga per titolo, non vuoto."""
    from graph import canon as K
    meta = K.metadati()
    gm = meta.get("GENRE_MASK")
    assert gm is not None, "GENRE_MASK assente: rilanciare upstream/estrai-generi.py"
    assert gm.dtype == np.uint32 and len(gm) == len(meta["VOT"])
    assert int((gm > 0).sum()) / max(len(gm), 1) >= 0.95, "meno del 95% dei titoli ha i generi"
    # un film d'animazione ha il bit 16 (Animation) acceso
    from graph.generi import GENERE_ANIMAZIONE, TMDB_GENRE_BITS
    bit = 1 << TMDB_GENRE_BITS[GENERE_ANIMAZIONE]
    assert int(np.count_nonzero(gm & np.uint32(bit))) > 1000


def test_documentari_sportivi_non_accetta_film_di_finzione():
    """Il predicato a firma: un film di finzione sul pugilato NON conferma «Documentari sportivi».

    Il sacco di keyword lo confermava (porta `boxing`): il nome dice «documentari» e il genere
    TMDB (99 Documentary) e' la clausola HARD che lo smentisce.
    """
    from graph.generi import genere_ids_a_mask
    finzione = genere_ids_a_mask([18, 28])        # Drama + Action: NON Documentary
    doc = genere_ids_a_mask([99])                 # Documentary
    kws_finzione = [{"boxing", "athlete", "sport"}] * 5
    # con il genere di finzione: 0 conferme (la struttura violata e' un NO esplicito)
    cn_bad = T.conferme_del_nome("Documentari sportivi", kws_finzione, [0] * 5, [set()] * 5,
                                 [0] * 5, [None] * 5, [finzione] * 5, [False] * 5)
    assert cn_bad.conferme == 0, cn_bad
    # con il genere documentario: 5 su 5
    cn_ok = T.conferme_del_nome("Documentari sportivi", kws_finzione, [0] * 5, [set()] * 5,
                                [0] * 5, [None] * 5, [doc] * 5, [False] * 5)
    assert cn_ok.conferme == 5, cn_ok
    # senza il dato dei generi (artefatto assente) il predicato degrada: vale la keyword
    cn_deg = T.conferme_del_nome("Documentari sportivi", kws_finzione, [0] * 5, [set()] * 5)
    assert cn_deg.conferme == 5, cn_deg


def test_animazione_per_famiglie_non_accetta_svankmajer():
    """`Animazione per famiglie` pretende il genere Animation, non l'adulto, e vieta il surrealismo."""
    from graph.generi import genere_ids_a_mask
    gen_anim = genere_ids_a_mask([16])
    kws_surrealista = [{"surrealism", "stop motion"}] * 5
    cn = T.conferme_del_nome("Animazione per famiglie", kws_surrealista, [0] * 5, [set()] * 5,
                             [0] * 5, [None] * 5, [gen_anim] * 5, [False] * 5)
    assert cn.conferme == 0, "il surrealismo e' vietato dalla clausola NOT del predicato"
    kws_famiglia = [{"3d animation", "pixar"}] * 5
    cn2 = T.conferme_del_nome("Animazione per famiglie", kws_famiglia, [0] * 5, [set()] * 5,
                              [0] * 5, [None] * 5, [gen_anim] * 5, [True] * 5)
    assert cn2.conferme == 0, "il flag adulto e' un NO esplicito"


def test_il_width_index_segnala_le_voci_larghe():
    """Il Width Index offline segnala almeno 10 voci note come larghe, e non «Isekai»."""
    p = DATA / "width-index.json"
    assert p.is_file(), "width-index.json assente: rilanciare upstream/width-index.py"
    d = json.loads(p.read_text(encoding="utf-8"))
    voci = d["voci"]
    da_conv = set(d["da_convertire"])
    assert len(da_conv) >= 10
    for nome in ("tas:Documentari sportivi", "tas:Animazione per famiglie", "tas:Cyberpunk",
                 "tas:Documentari naturalistici", "tas:Cucina", "tas:Poliziesco britannico",
                 "tas:Storie di Natale", "tas:Animazione per adulti"):
        assert nome in da_conv, f"{nome} non segnalata dal Width Index"
    for stretto in ("kw:isekai", "kw:gundam", "kw:real robot", "kw:samurai"):
        v = voci.get(stretto)
        assert v is None or v["classe"] == "specific", (stretto, v)
    # i quattro segnali ci sono tutti, con il valore grezzo e quello normalizzato
    v = voci["tas:Documentari sportivi"]
    for k in ("non_sig_dominance", "genre_entropy", "axis_spread", "leave_out_coherence",
              "width_index", "classe"):
        assert k in v


# ----------------------------------------------------------------------------------------------
# TICKET 32 — broad mai nudo, specializzazione, max 2 slot
# ----------------------------------------------------------------------------------------------
def test_broad_non_esce_nudo_anche_da_tema():
    """Un tema largo non puo' essere il nome da solo: nemmeno dal ramo `tema`, che era il buco."""
    ev = {
        "size": 5, "medium": "series", "anime_pct": 1.0, "adult_pct": 0.0,
        "member_kws": [{"anime"}, {"anime"}, {"anime"}, {"anime"}, {"anime"}],
        "languages": {"ja": 5}, "countries": {"JP": 5},
        "repr_seeds": ["A", "B", "C"], "solo_watchlist": False,
        "tema": (("anime", 5, 0, 2.97),),
        "titoli_kws": [{"anime"}] * 5,
    }
    nome, fonte, _c, _e = T.assegna_etichetta_cluster(ev, tassonomia=[])
    assert nome != "Anime", "il `broad` nudo e' uscito dal ramo tema"
    assert T.largo_nudo("anime", "series_anime") is True
    # …e un concetto STRETTO dello stesso ramo esce normale
    ev2 = dict(ev, tema=(("isekai", 5, 0, 7.0),), titoli_kws=[{"isekai"}] * 5,
               member_kws=[{"isekai"}] * 5)
    nome2, fonte2, _c2, _e2 = T.assegna_etichetta_cluster(ev2, tassonomia=[])
    assert nome2 == "Isekai" and fonte2 == "tema", (nome2, fonte2)


def test_massimo_due_slot_nel_nome():
    """Tre slot sono vietati: il formato non si aggiunge a un composto, il qualificatore nemmeno."""
    # il prefisso di formato su un nome gia' composto non si mette
    assert nome_con_prefisso_formato(
        "A · B", 1.0, (("anime", 5, 0, 2.97),), modo_anime=False) == "A · B"
    # …mentre su un nome a UN slot si mette (e' la regola del ticket 16)
    assert nome_con_prefisso_formato(
        "Dark fantasy", 1.0, (("anime", 5, 0, 2.97), ("dark fantasy", 4, 1, 6.0)),
        modo_anime=False).count(" · ") == 1
    # il qualificatore strutturale non si appende a un composto
    assert T._nome_con_qual("A · B", "anni '90") == "A · B"
    assert T._nome_con_qual("A", "anni '90") == "A · anni '90"


def test_la_specializzazione_e_verificata_in_testa():
    """`Broad x Genere/Tono`: entra solo se la testa la conferma, altrimenti niente nome."""
    out = T.specializzazione_broad(
        "anime", "series_anime",
        testa_kws=[{"shounen", "super power"}] * 5, semi_kws=[{"shounen"}] * 3,
    )
    # TICKET 42: «Anime shōnen» e' rinominata «Anime d'azione» (la demografia non e' un genere).
    assert out is not None and out[0] == "Anime d'azione", out
    # la testa NON conferma: nessuna specializzazione (non si inventa un nome)
    out2 = T.specializzazione_broad(
        "anime", "series_anime",
        testa_kws=[{"anime"}] * 5, semi_kws=[{"anime"}] * 3,
    )
    assert out2 is None, out2


def test_q_premia_la_specificita_non_la_confidenza():
    """`Q(r)` (ticket 32): una nicchia precisa con 0.6 di confidenza batte un tema medio a 0.6."""
    from graph.interessi import qualita_riga

    class _R:
        def __init__(self, fonte, nome, purity, n):
            self.nome_fonte = fonte
            self.nome = nome
            self._purity_12 = purity
            self.confidenza = purity
            self.titoli = [{}] * n
            self._q_bonus = 1.0

    tass = _R("tassonomia", "Samurai e jidaigeki", 0.8, 12)
    tema = _R("tema", "Isekai", 0.8, 12)
    q_t = qualita_riga(tass)
    q_m = qualita_riga(tema)
    assert q_t > q_m, (q_t, q_m)
    # il bonus loved/liked vale 1.15
    tema._q_bonus = 1.15
    assert qualita_riga(tema) == pytest.approx(q_m * 1.15, rel=1e-6)


# ----------------------------------------------------------------------------------------------
# TICKET 34 — la lunghezza ottima L*
# ----------------------------------------------------------------------------------------------
def test_la_lunghezza_ottima_non_introduce_false():
    """0 FALSE nella testa restituita, e la nicchia da 9 veri su 12 sopravvive (la soglia 8/12 no)."""
    # 9 veri + 3 ignoti: con la finestra 12 rigida (8 veri su 12 e' ok, ma 12 titoli serviti)
    veri = [1] * 9 + [-1] * 3
    punteggi = [1.0 - 0.03 * i for i in range(len(veri))]
    tenuti, st = seleziona_lunghezza_ottima(veri, punteggi=punteggi)
    assert st["ok"] is True and st["L*"] >= 8 and st["false_12"] == 0, st
    assert all(veri[i] == 1 for i in tenuti if i < st["L*"]), st

    # un FALSE in mezzo non entra nella testa, e non torna nemmeno in coda
    veri2 = [1, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1]
    tenuti2, st2 = seleziona_lunghezza_ottima(veri2, punteggi=[1.0] * 13)
    assert st2["ok"] is True
    assert 3 not in tenuti2, "il FALSE e' tornato nella testa"
    assert st2["false_12"] == 0

    # purezza PROPORZIONALE: 8 veri + 4 ignoti sopravvive a L* = 8 (tutti veri nei primi 8);
    # la testa da 12 (8/12 = 0.667) non passa, quindi L* non arriva a 12.
    veri3 = [1] * 8 + [-1] * 4
    tenuti3, st3 = seleziona_lunghezza_ottima(veri3, punteggi=[1.0] * 12)
    assert st3["ok"] is True and st3["L*"] == 8, st3
    assert all(veri3[i] == 1 for i in tenuti3)
    # con 6 veri e 2 ignoti su 8 (0.75 esatto) passa; con 5 veri su 8 (0.625) la riga muore
    _, st4 = seleziona_lunghezza_ottima([1] * 5 + [-1] * 3, punteggi=[1.0] * 8)
    assert st4["ok"] is False, st4


# ----------------------------------------------------------------------------------------------
# TICKET 35 — il cancello finale, il peeling, i due regimi, i >= 2 semi
# ----------------------------------------------------------------------------------------------
class _Riga:
    """Riga minima per il cancello finale (stessa forma che `cancello_finale_righe` legge)."""

    def __init__(self, nome, chiavi, punteggi=None):
        self.nome = nome
        self.nome_fonte = "tema"
        self.top20_keys = tuple(chiavi)
        n = len(chiavi)
        self.titoli = [{"key": k, "punteggio": float((punteggi or [1.0 - 0.01 * i for i in range(n)])[i])}
                       for i, k in enumerate(chiavi)]
        self.seeds_indices = list(range(2))


def test_il_cancello_finale_uccide_i_cloni():
    """Due righe con 8 titoli su 12 in comune: la seconda non passa (ne' come clone ne' pelata)."""
    base = [f"t{i}" for i in range(12)]
    a = _Riga("A", base + [f"a{i}" for i in range(8)])
    # un clone: gli stessi 12 titoli di testa + 2 -> dopo il peeling restano 2 titoli, la riga muore
    b = _Riga("B", base + ["b0", "b1"])
    acc, scarti = cancello_finale_righe([a, b])
    assert [r.nome for r in acc] == ["A"], [(r.nome) for r in acc]
    assert scarti and "collisione" in scarti[0]["motivo"], scarti
    assert collisione_pool(base, b.top20_keys[:12])[0] is True


def test_exclusive_peeling_salva_la_riga_distinta():
    """Tre blockbuster ponte in comune, il resto diverso: il peeling salva la seconda riga."""
    ponte = ["pont1", "pont2", "pont3"]
    a = _Riga("A", ponte + [f"a{i}" for i in range(12)])
    b = _Riga("B", ponte + [f"b{i}" for i in range(12)])
    acc, scarti = cancello_finale_righe([a, b])
    nomi = [r.nome for r in acc]
    assert nomi == ["A", "B"], (nomi, scarti)
    assert "pont1" not in [t["key"] for t in acc[1].titoli], "il peeling non ha tolto i titoli presi"
    assert len(acc[1].titoli) >= int(P.L_OTT_MIN)


def test_la_regola_dei_due_semi_e_il_gate_a_due_regimi():
    """Una riga da 1 seme non entra nel pool; il gate a due regimi chiede Q alta oltre K_MIN."""
    def cand(i, q):
        return {
            "shelf_id": f"r{i}", "medium": "movie", "parent": f"p{i}", "nomi": (f"Nome {i}",),
            "top20": tuple(f"t{i}_{j}" for j in range(20)),
            "head5": frozenset(f"t{i}_{j}" for j in range(5)),
            "head12": frozenset(f"t{i}_{j}" for j in range(12)),
            "utilita": q, "semi": (f"s{i}", f"s{i}b"),
        }

    uno_seme = cand(99, 0.99)
    uno_seme["semi"] = ("solo",)
    pool = costruisci_pool([uno_seme, cand(0, 0.60)], pool_budget=10)
    assert [r["shelf_id"] for r in pool] == ["r0"], pool

    # gate a due regimi: 12 righe a Q 0.80 (regime alto) e una a Q 0.60 (solo regime basso):
    # la 0.60 non entra appena il pool ha superato `Q_REGIME_K_MIN`, e il pool si ferma a K_MAX
    cands = [cand(i, 0.80) for i in range(12)] + [cand(99, 0.60)]
    pool2 = costruisci_pool(cands, pool_budget=24)
    ids = [r["shelf_id"] for r in pool2]
    assert "r99" not in ids, "Q 0.60 ammessa oltre K_MIN: il gate a due regimi non funziona"
    assert len(pool2) == int(P.Q_REGIME_K_MAX), len(pool2)


# ----------------------------------------------------------------------------------------------
# TICKET 36 — l'artefatto del PageRank globale e il Profile Lift
# ----------------------------------------------------------------------------------------------
def test_l_artefatto_del_pagerank_globale_e_riproducibile():
    """`pagerank-globale.npy`: float32, N righe, somma 1, sha nel manifest e ricalcolo identico."""
    p = DATA / "pagerank-globale.npy"
    assert p.is_file(), "assente: `py -3 services/graph/upstream/estrai-pagerank-globale.py`"
    r = np.load(p)
    from graph import canon as K
    _keys, _row, n, _is_tv = K.titoli()
    assert r.dtype == np.float32 and len(r) == n
    assert np.isfinite(r).all() and abs(float(r.sum()) - 1.0) < 1e-4
    man = json.loads((DATA / "pagerank-globale-manifest.json").read_text(encoding="utf-8"))
    import hashlib
    assert man["sha256"] == hashlib.sha256(r.tobytes()).hexdigest()
    # ricalcolo con la stessa funzione: identico byte per byte
    from graph.camminata import ppr
    import scipy.sparse as sp
    from graph.servizio import risolvi_percorso_transizione
    pt = risolvi_percorso_transizione()
    with np.load(pt) as z:
        Tr = sp.csr_matrix((z["data"], z["indices"], z["indptr"]),
                           shape=tuple(int(x) for x in z["shape"])).tocsr()
    r2 = np.asarray(ppr(Tr, np.arange(Tr.shape[0], dtype=np.int64), iters=int(P.ITER),
                        normalizza=True), dtype=np.float32)
    assert np.allclose(r, r2, rtol=0, atol=1e-9)


def test_profile_lift_non_cambia_la_purezza():
    """Il Profile Lift rimodula i punteggi dei soli titoli del concetto, senza aggiungerne."""
    # punteggi nella STESSA scala del PageRank globale (distribuzione di probabilita' su 76k
    # nodi: ~1e-5), altrimenti il rapporto non ha senso
    recs = [{"key": f"k{i}", "_row": i, "punteggio": 2e-5 / (1 + i)} for i in range(6)]
    porta = {0, 1, 3}
    prop = {2}
    globale = np.array([5e-5, 1e-6, 1e-6, 2e-5, 1e-6, 1e-6])

    def _gira(lift):
        out, ret = proietta_su_concetto(
            recs, col=0, porta_concetto=lambda r, c: r in porta, propagati=prop,
            ha_metadati=lambda r: True, stato_qual=None, lift_globale=lift,
        )
        return out, ret

    # il Profile Lift e' SPENTO per default (misurato: costa righe, ticket 36): qui si accende
    # per verificare l'invariante del predicato (purezza inalterata, nessun titolo in piu').
    vecchio = P.PROFILE_LIFT_ATTIVO
    P.PROFILE_LIFT_ATTIVO = True
    try:
        base, ret0 = _gira(None)
        lift, ret1 = _gira(globale)
    finally:
        P.PROFILE_LIFT_ATTIVO = vecchio
    # nessun titolo in piu' e nessuno in meno: il cancello del concetto e' lo stesso
    assert {r["key"] for r in lift} == {r["key"] for r in base}
    assert ret0 == pytest.approx(ret1, rel=1e-12)
    # i punteggi cambiano: chi e' raro nel globale sale, chi e' popolare scende
    pb = {r["key"]: r["punteggio"] for r in base}
    pl = {r["key"]: r["punteggio"] for r in lift}
    assert pl["k1"] > pb["k1"], "un titolo raro nel globale non e' salito"
    assert pl["k0"] < pb["k0"], "un titolo popolare nel globale non e' sceso"
    # i titoli che NON portano il concetto restano a 0 (non entrano nella riga)
    assert "k4" not in pl and "k5" not in pl
