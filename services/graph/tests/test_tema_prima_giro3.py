"""Test del giro 3 di `tema-prima`: dal nome-verifica al nome-contratto (ticket 14-20).

Un test per ticket, col nome che il ticket chiede:

  · 14 `test_una_riga_saga_contiene_la_saga`      (in `test_interessi.py`, riscritto)
  · 14 `test_una_collezione_da_due_film_non_nomina`
  · 15 `test_la_fusione_ricalcola_il_nome_e_i_semi`
  · 16 `test_il_formato_non_vince_su_un_tema_di_contenuto`
  · 16 `test_il_prefisso_rispetta_i_32_caratteri`
  · 17 `test_una_riga_a_un_seme_puo_avere_un_nome`
  · 17 `test_un_seme_senza_concetto_confermato_resta_mini`

I test di 14/15/16 lavorano sulle funzioni che decidono (nessun motore): la regola e' un predicato
sull'evidenza, e va provata li'. Il 17 e' l'unico che passa da `scaffali`, perche' e' li' che il seme
singolo prende (o non prende) un tema.
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import scipy.sparse as sp

from graph import interessi as I
from graph import parametri as P
from graph.tassonomia import assegna_etichetta_cluster

from test_interessi import _mondo_sintetico_minirighe


# ==============================================================================
# 14 — la saga si nomina solo se la collezione E' la riga
# ==============================================================================

def test_una_collezione_da_due_film_non_nomina():
    """Un franchise di 2 titoli non da' il nome: «Avatar» (2 film) non e' una riga-saga (ticket 14)."""
    ev = {
        "size": 2, "medium": "movie", "anime_pct": 0.0, "adult_pct": 0.0,
        "member_kws": [{"future"}, {"space"}], "languages": {}, "countries": {},
        "repr_seeds": ["Avatar", "Avatar - La via dell'acqua"], "solo_watchlist": False,
        "member_coll": [8354, 8354],
        "member_titoli": ["Avatar", "Avatar - La via dell'acqua"],
        # la testa mostra TUTTI e due i titoli della collezione: e' comunque troppo poco
        "titoli_coll": [8354, 8354, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        "titoli_testi": ["Avatar", "Avatar - La via dell'acqua",
                         "Dune", "Interstellar", "Gravity", "The Martian",
                         "Arrival", "Moon", "Contact", "Solaris", "Sunshine", "Elysium"],
    }
    nome, fonte, _c, _e = assegna_etichetta_cluster(ev, tassonomia=[])
    assert fonte != "saga", nome
    assert nome != "Avatar"


# ==============================================================================
# 15 — la fusione non puo' invalidare il nome
# ==============================================================================

def _riga(coll: int, semi: list[dict], nome: str, tema, fonte="tema") -> I.Shelf:
    return I.Shelf(
        catalog_id=f"yaca_{coll}_movie",
        nome=nome,
        nome_fonte=fonte,
        confidenza=0.5,
        medium="movie",
        semi_rappresentativi=[],
        semi_membri=semi,
        size=len(semi),
        seeds_indices=[],
        tema=tema,
    )


def test_la_fusione_ricalcola_il_nome_e_i_semi():
    """Dopo la fusione nome, tema, `_conferme` e `semi_membri` parlano della riga nuova (ticket 15)."""
    nomi_kw = ["artificial intelligence (a.i.)", "space opera", "dystopia", "robot"]
    # 6 semi (righe 0..5) e 6 titoli di testa (righe 10..15): la keyword c'e' nei semi e in 4/6 della
    # testa, quindi il nome e' confermato; i due temi NON sono disgiunti (stessa keyword).
    righe_kw = {r: {"artificial intelligence (a.i.)"} for r in range(6)}
    for r in (10, 11, 12, 13):
        righe_kw[r] = {"artificial intelligence (a.i.)"}
    righe_kw[14] = {"space opera"}
    righe_kw[15] = {"robot"}
    rr, cc = [], []
    for r, kws in righe_kw.items():
        for k in kws:
            rr.append(r)
            cc.append(nomi_kw.index(k))
    X = sp.csr_matrix((np.ones(len(rr), dtype=np.float32), (rr, cc)), shape=(20, len(nomi_kw)))
    engine = SimpleNamespace(row_of={f"movie:{500 + r}": r for r in range(20)}, n=20)
    titles = [f"Titolo {r}" for r in range(20)]
    righe_arr = np.arange(20, dtype=np.int64)

    tema_a = (("artificial intelligence (a.i.)", 2, 0, 6.31),)
    tema_b = (("artificial intelligence (a.i.)", 2, 0, 6.31), ("robot", 2, 3, 4.9))
    sa = _riga(1, [{"tmdbId": 1, "medium": "movie", "titolo": "A"},
                   {"tmdbId": 2, "medium": "movie", "titolo": "B"}],
               "Intelligenza artificiale", tema_a)
    sb = _riga(2, [{"tmdbId": 3, "medium": "movie", "titolo": "C"},
                   {"tmdbId": 4, "medium": "movie", "titolo": "D"}],
               "Intelligenza artificiale", tema_b)
    sa.seeds_indices = [0, 1]
    sb.seeds_indices = [2, 3]
    titoli_nuovi = [{"key": f"movie:{510 + i}"} for i in range(6)]
    nomi = {"Intelligenza artificiale"}

    ok = I._fonde_due_righe(
        sa, sb, [0, 1, 2, 3], titoli_nuovi,
        engine=engine, titles=titles, righe_arr=righe_arr,
        kw_names=nomi_kw, X_kw=X, coll_arr=None, lunghezza_riga=6,
        nomi_gia_usati=set(nomi),
    )
    assert ok, "la riga fusa ha il tema in 4 dei primi 6 titoli: deve fondere"
    assert sa.seeds_indices == [0, 1, 2, 3]
    assert sa.size == 4
    # IL DIFETTO DEL GIRO 2: `semi_membri` restava quello di prima (2 semi su una riga da 4)
    assert len(sa.semi_membri) == sa.size == 4
    assert sa.nome == "Intelligenza artificiale"
    assert sa.nome_fonte == "tema"
    # e `_conferme` e' calcolato DOPO la fusione, sui titoli nuovi
    assert sa._conferme >= int(P.RIGA_TESTA_MIN)
    assert sa.tema and sa.tema[0][0] == "artificial intelligence (a.i.)"


# ==============================================================================
# 16 — il formato e' un prefisso, non un concorrente
# ==============================================================================

def test_il_formato_non_vince_su_un_tema_di_contenuto():
    """Con 5 semi su 5 anime e 4 su `dark fantasy`, il nome e' il contenuto (ticket 16).

    L'accettazione del ticket e' «nome che e' SOLO una parola di formato quando esiste un tema di
    contenuto >= 3/5: 0». Sotto le 3 conferme il tema di contenuto non ha titolo per nominare (il
    nome e' un contratto, ticket 20) e resta il formato, nudo: e' il caso limite dichiarato.
    """
    ev = {
        "size": 5, "medium": "series", "anime_pct": 1.0, "adult_pct": 0.0,
        "member_kws": [{"anime"}, {"anime"}, {"anime"}, {"anime"}, {"anime"}],
        "languages": {"ja": 5}, "countries": {"JP": 5},
        "repr_seeds": ["A", "B", "C"], "solo_watchlist": False,
        "tema": (
            ("anime", 5, 0, 2.97),                 # vero su 5/5: e' il formato
            ("dark fantasy", 4, 1, 6.00),           # il contenuto, confermato 4/5 (cancello 25)
        ),
        "titoli_kws": [{"anime", "dark fantasy"}, {"anime", "dark fantasy"},
                       {"anime", "dark fantasy"}, {"anime", "dark fantasy"}, {"anime"}],
    }
    nome, fonte, _c, _e = assegna_etichetta_cluster(ev, tassonomia=[])
    assert nome == "Dark fantasy", nome
    assert fonte == "tema"
    # il formato resta come PREFISSO, non come nome
    con_prefisso = I.nome_con_prefisso_formato(nome, 1.0, ev["tema"])
    assert con_prefisso == f"Anime{P.NAMING_SEPARATORE}Dark fantasy"
    # ... ma in modo anime, o sopra i 32 caratteri, il prefisso si tace
    assert I.nome_con_prefisso_formato(nome, 1.0, ev["tema"], modo_anime=True) == "Dark fantasy"
    assert I.nome_con_prefisso_formato("Fantascienza post-apocalittica distopica", 1.0,
                                       ev["tema"]) == "Fantascienza post-apocalittica distopica"
    # niente «Anime · Isekai»: il tema dichiara gia' l'origine
    tema_isekai = (("isekai", 4, 2, 5.95),)
    assert I.nome_con_prefisso_formato("Isekai", 1.0, tema_isekai) == "Isekai"
    # niente «Anime · Anime»: il nome E' un formato
    tema_anime = (("anime", 5, 0, 2.97),)
    assert I.nome_con_prefisso_formato("Anime", 1.0, tema_anime) == "Anime"


def test_il_prefisso_rispetta_i_32_caratteri():
    """`Anime · <Tema>` si applica solo se il totale sta nei `NAMING_MAX_CHARS` (ticket 16)."""
    tema = (("psychological thriller", 3, 0, 6.4),)
    corto = "Thriller psicologico"           # 20 + 8 = 28: ci sta
    assert len(corto) + len("Anime") + len(P.NAMING_SEPARATORE) <= P.NAMING_MAX_CHARS
    assert I.nome_con_prefisso_formato(corto, 1.0, tema) == f"Anime{P.NAMING_SEPARATORE}{corto}"
    lungo = "Thriller psicologico investigativo"   # 8 + 35 > 32: si tiene il tema nudo
    assert len(lungo) + 8 > P.NAMING_MAX_CHARS
    assert I.nome_con_prefisso_formato(lungo, 1.0, tema) == lungo
    assert len(I.nome_con_prefisso_formato(corto, 1.0, tema)) <= P.NAMING_MAX_CHARS
    # sotto la quota di formato il prefisso non si mette
    assert I.nome_con_prefisso_formato(corto, 0.5, tema) == corto


# ==============================================================================
# 17 — righe a un seme: nome dal concetto del seme
# ==============================================================================

def _installa_keyword(monkeypatch, righe_kw: dict[int, set[str]], n_righe: int):
    """Sostituisce la matrice keyword del canone con una costruita a mano (deterministica)."""
    nomi = sorted({k for kws in righe_kw.values() for k in kws})
    rr, cc = [], []
    for r, kws in righe_kw.items():
        for k in kws:
            rr.append(r)
            cc.append(nomi.index(k))
    X = sp.csr_matrix((np.ones(len(rr), dtype=np.float32), (rr, cc)), shape=(n_righe, len(nomi)))
    monkeypatch.setattr(I, "_carica_tfidf_keywords", lambda dir_path=None: (nomi, X))
    I.reset_cache_tfidf_keywords()
    return nomi, X


def test_una_riga_a_un_seme_puo_avere_un_nome(monkeypatch):
    """Un seme solo con un concetto confermato dai suoi vicini prende quel nome (ticket 17).

    E' la regressione misurata contro HEAD: «Léon» dava una riga nominata *Neo-noir*, il giro 2
    «Altri come Léon».
    """
    eng, W_aff = _mondo_sintetico_minirighe(monkeypatch)
    # nodo 0 = il seme; i suoi vicini PPR sono le righe 30..54 (mondo sintetico)
    # `mahjong` ha un'etichetta in mappa e NON sta in nessuna voce di tassonomia: il nome puo'
    # venire solo dal concetto del seme, che e' quello che il ticket 17 chiede.
    # DAL TICKET 29 (M1) la testa deve avere >= 10 titoli col nome sui primi 12: 15 vicini col
    # concetto bastano, 8 no (il filtro hard della finestra 12 ucciderebbe la riga).
    righe_kw = {0: {"mahjong"}}
    for r in range(30, 45):
        righe_kw[r] = {"mahjong"}
    for r in range(45, 55):
        righe_kw[r] = {"competition"}
    _installa_keyword(monkeypatch, righe_kw, eng.n)

    semi = [{"key": "movie:100", "tipo": "loved", "plays": 1.0, "eta_giorni": 3.0}]
    righe = I.scaffali(eng, semi, n=8, medium="movie", W_aff=W_aff, cap=60)
    assert righe, "con un seme il profilo deve comunque servire una riga"
    nominate = [sh for sh in righe if sh.nome_fonte in I.FONTI_NOMINATE]
    assert nominate, [sh.nome for sh in righe]
    assert nominate[0].nome == "Mahjong", nominate[0].nome
    assert nominate[0].nome_fonte == "tema"


def test_un_seme_senza_concetto_confermato_resta_mini(monkeypatch):
    """Se il concetto del seme non e' confermato dalla testa, la riga resta senza nome (ticket 17)."""
    eng, W_aff = _mondo_sintetico_minirighe(monkeypatch)
    # il seme porta un concetto, i vicini no: 0/5 in testa
    righe_kw = {0: {"mahjong"}}
    for r in range(30, 55):
        righe_kw[r] = {"crime"}
    _installa_keyword(monkeypatch, righe_kw, eng.n)

    semi = [{"key": "movie:100", "tipo": "loved", "plays": 1.0, "eta_giorni": 3.0}]
    righe = I.scaffali(eng, semi, n=8, medium="movie", W_aff=W_aff, cap=60)
    assert righe
    for sh in righe:
        if sh.nome_fonte in I.FONTI_NOMINATE:
            assert sh.nome != "Mahjong", "il concetto non e' confermato dalla testa"
