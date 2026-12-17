"""Test del giro 6 di `tema-prima`: il cancello a 4/5 (25), il pool per concetto (26), la rotazione (27).

  · `test_il_cancello_rifiuta_tre_su_cinque` (25)
  · `test_lift_stratificato_salva_magia_e_uccide_anni_quaranta` (25)
  · `test_il_gate_di_massa_uccide_il_candidato_vuoto` (26)
  · `test_la_ppr_proiettata_non_peggiora_la_testa` (26)
  · `test_una_faccetta_ha_la_testa_disgiunta_dal_padre` (26)
  · `test_la_rotazione_non_ripete_titoli_nei_primi5` (27)
  · `test_la_variante_di_nome_e_sempre_verificata` (27)
  · `test_il_pool_e_stabile_a_parita_di_semi_e_data` (27)
  · `test_i_parametri_del_giro6_sono_dichiarati`
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib

import pytest

from graph import parametri as P
from graph.etichette_kw import ROLE_AMBIENTAZIONE, ROLE_FORMATO
from graph.interessi import (
    costruisci_pool,
    proietta_su_concetto,
    riga_pool_da_shelf,
    ruota_pool,
    varianti_verificate,
)
from graph.tassonomia import (
    QUALIFICATORI_PER_LABEL,
    confermato,
    conferme_del_nome,
    lift_del_nome,
    nome_ammesso_dal_lift,
    reset_cache_lift,
    soglia_lift_per,
    stato_qualificatore,
)

STRATI = ("movie_live", "movie_anime", "series_live", "series_anime")


# ----------------------------------------------------------------------------------------------
# TICKET 25 — il cancello a 4/5, il lift stratificato, l'arricchimento locale
# ----------------------------------------------------------------------------------------------
def test_il_cancello_rifiuta_tre_su_cinque():
    """3 su 5 non nomina piu' (ticket 25); 4/5 si'; 1 IGNOTO ammesso solo con 4 veri su 4."""
    assert int(P.RIGA_TESTA_MIN) == 4 and int(P.RIGA_TESTA_N) == 5

    # 3/5: due intrusi su cinque nella prima schermata -> rifiutata
    cn3 = conferme_del_nome("Dark fantasy", [{"dark fantasy"}] * 3 + [{"comedy"}, {"drama"}])
    assert (cn3.conferme, cn3.valutabili, cn3.ignoti) == (3, 5, 0)
    assert confermato(cn3.conferme, cn3.valutabili, cn3.ignoti) is False

    # 4/5: passa
    cn4 = conferme_del_nome("Dark fantasy", [{"dark fantasy"}] * 4 + [{"comedy"}])
    assert confermato(cn4.conferme, cn4.valutabili, cn4.ignoti) is True

    # 1 IGNOTO + 4 veri: passa (4/4, precisione 1,0)
    cn_u = conferme_del_nome("Dark fantasy", [{"dark fantasy"}] * 4 + [[]])
    assert (cn_u.conferme, cn_u.valutabili, cn_u.ignoti) == (4, 4, 1)
    assert confermato(cn_u.conferme, cn_u.valutabili, cn_u.ignoti) is True

    # 1 IGNOTO + solo 3 veri: rifiutata (non e' «i restanti sono tutti TRUE»)
    cn_u3 = conferme_del_nome("Dark fantasy", [{"dark fantasy"}] * 3 + [{"comedy"}, []])
    assert (cn_u3.conferme, cn_u3.valutabili, cn_u3.ignoti) == (3, 4, 1)
    assert confermato(cn_u3.conferme, cn_u3.valutabili, cn_u3.ignoti) is False

    # 2 IGNOTI: la riga non ha abbastanza evidenza, anche con 3 veri su 3
    cn_u2 = conferme_del_nome("Dark fantasy", [{"dark fantasy"}] * 3 + [[], []])
    assert confermato(cn_u2.conferme, cn_u2.valutabili, cn_u2.ignoti) is False

    # il composto vale il MINIMO fra le clausole: 5/5 sulla prima non salva 2/5 sulla seconda
    cn_c = conferme_del_nome(
        "Demoni · Magia",
        [{"demon", "magic"}, {"demon"}, {"demon"}, {"demon", "magic"}, {"demon"}],
    )
    assert (cn_c.conferme, cn_c.valutabili) == (2, 5)
    assert confermato(cn_c.conferme, cn_c.valutabili, cn_c.ignoti) is False


def test_lift_stratificato_salva_magia_e_uccide_anni_quaranta():
    """Il lift dello STRATO (con il globale come pavimento) salva i temi veri e uccide i decenni.

    Artefatto v2: quattro strati `(movie|series) x (anime|live)`, piu' la prevalenza per strato
    (serve all'arricchimento locale). Il lift di strato misura i vicini DENTRO lo strato sulla
    densita' del catalogo: dentro le serie anime `magia` e' portato dal 14% del catalogo, quindi
    il rapporto con la densita' di strato crollerebbe a 0,5 — con la densita' del catalogo vale
    5,4 e il nome e' ammesso dove lo strato lo sostiene, mentre in `movie_live` (1,8) no.
    """
    p = pathlib.Path(__file__).resolve().parents[1] / "data" / "lift-etichette.json"
    assert p.is_file()
    grezzo = json.loads(p.read_text(encoding="utf-8"))
    man = grezzo["manifest"]
    assert man["versione"] == 2
    assert man["strati"] == list(STRATI)
    nomi = grezzo["nomi"]
    for nome, v in list(nomi.items())[:80]:
        assert set((v.get("lift_strato") or {}).keys()) <= set(STRATI), (nome, v)
        assert "prevalenza" in v

    # MAGIA: lo strato delle serie anime lo sostiene (>= 5), i film live no.
    assert lift_del_nome("Magia", stratum="series_anime") >= P.NAMING_LIFT_MIN
    assert nome_ammesso_dal_lift("Magia", stratum="series_anime") is True
    assert nome_ammesso_dal_lift("Magia", stratum="movie_live") is False

    # ROMANTICO: lo strato delle serie live lo sostiene, i film live no (4,54 globale).
    assert nome_ammesso_dal_lift("Romantico", stratum="series_live") is True
    assert nome_ammesso_dal_lift("Romantico", stratum="movie_live") is False

    # I DECENNI restano esclusi in TUTTI e quattro gli strati (e in globale).
    for decennio in ("Anni Quaranta", "Anni Cinquanta", "Anni Sessanta", "Anni Settanta",
                     "Anni Ottanta", "Anni Novanta", "Anni Trenta"):
        if decennio not in nomi:
            continue
        assert decennio in ROLE_AMBIENTAZIONE
        for s in STRATI:
            assert nome_ammesso_dal_lift(decennio, stratum=s) is False, (decennio, s)
        assert nome_ammesso_dal_lift(decennio) is False

    # ARRICCHIMENTO LOCALE: un tag che nella testa non e' piu' frequente di 3x la prevalenza del
    # suo strato non nomina — anche se il lift lo permetterebbe.
    # TICKET 42: «Halloween» e' un'etichetta SPENTA (`clausole_g11.VOCI_DISATTIVATE_G11`): la
    # misura dell'arricchimento locale si fa su un'etichetta che resta in mappa, con la stessa
    # forma («Angeli», 0,1% dello strato movie_live).
    prev = nomi["Angeli"]["prevalenza"]["movie_live"]
    kws_rare = [set() for _ in range(5)]            # 0/5 nella testa
    assert nome_ammesso_dal_lift("Angeli", stratum="movie_live", testa_kws=kws_rare) is False
    kws_piene = [{"angel"} for _ in range(5)]
    assert nome_ammesso_dal_lift("Angeli", stratum="movie_live", testa_kws=kws_piene) is True
    assert prev < 1.0 / 3.0

    # il formato e' esente dal gate (ticket 16): le keyword di formato stanno in ROLE_FORMATO
    for kw_formato in ("anime", "based on manga"):
        assert kw_formato in ROLE_FORMATO
    assert nome_ammesso_dal_lift("Anime", stratum="series_anime") is True
    # TICKET 48 (G13-2): `Dal manga` e' un'etichetta SPENTA (era il nome delle righe di
    # adattamenti manga, P02 S); il formato resta esente per un'etichetta ancora in mappa.
    assert nome_ammesso_dal_lift("Dal manhwa", stratum="series_anime") is True
    assert nome_ammesso_dal_lift("Parola Inventata", stratum="series_anime") is True

    # IL QUALIFICATORE STRUTTURALE (ticket 26) e' una clausola come le altre. Dal ticket 29 i
    # decenni sono ESATTI: `anni '80` e' 1980-1989 (prima c'era un solo `anni '80-'90` 1980-1999).
    q = QUALIFICATORI_PER_LABEL["anni '80"]
    assert stato_qualificatore(q, 1985) == 1 and stato_qualificatore(q, 2015) == 0
    assert stato_qualificatore(q, 1995) == 0     # il decennio e' esatto: 1995 non e' anni '80
    assert stato_qualificatore(q, 0) == -1
    cn = conferme_del_nome(
        "Magia · anni '80",
        [{"magic"}] * 5,
        None, None,
        [1985, 1986, 1988, 2020, 2021],   # il qualificatore e' vero in 3 su 5 (anni '80 = 1980-1989)
        [0.0] * 5,
    )
    assert cn.conferme == 3
    assert confermato(cn.conferme, cn.valutabili, cn.ignoti) is False


# ----------------------------------------------------------------------------------------------
# TICKET 26 — PPR proiettata, gate di massa, faccette
# ----------------------------------------------------------------------------------------------
def _recs(pairs, start=1000):
    """`[(chiave, punteggio)]` -> i record della camminata, con la riga gia' risolta."""
    return [{"key": k, "punteggio": p, "_row": start + i} for i, (k, p) in enumerate(pairs)]


def test_il_gate_di_massa_uccide_il_candidato_vuoto():
    """Sotto `MASSA_PPR_MIN` (8%) la proiezione non trattiene massa: il candidato muore (ticket 26).

    E' la protezione contro l'over-filtering: una proiezione che tiene dentro il concetto poca
    massa PPR sta forzando un nome che il grafo non sostiene.
    """
    recs = _recs([("a", 1.0), ("b", 1.0), ("c", 1.0), ("d", 1.0)])
    # nessun titolo porta il concetto colonna 7
    out, ret = proietta_su_concetto(
        recs, col=7, porta_concetto=lambda row, col: False, propagati=(),
        ha_metadati=lambda row: True,
    )
    assert ret == 0.0
    assert ret < float(P.MASSA_PPR_MIN)
    assert out == []

    # un solo titolo su quattro porta il concetto: 25% di massa -> passa il gate
    out2, ret2 = proietta_su_concetto(
        recs, col=7, porta_concetto=lambda row, col: row == 1001, propagati=(),
        ha_metadati=lambda row: True,
    )
    assert abs(ret2 - 0.25) < 1e-9
    assert ret2 >= float(P.MASSA_PPR_MIN)
    assert [r["key"] for r in out2] == ["b"]


def test_la_ppr_proiettata_non_peggiora_la_testa():
    """La proiezione mette avanti i titoli che PORTANO il concetto: la testa non peggiora.

    Senza proiezione la testa e' quella della camminata libera (dove il concetto si diluisce):
    con la proiezione i primi 5 portano il concetto almeno quanto prima, e mai meno.
    """
    # camminata libera: il concetto (colonna 3) e' portato dai titoli con `_row` pari
    pairs = [("t0", 0.50), ("t1", 0.45), ("t2", 0.40), ("t3", 0.35), ("t4", 0.30),
             ("t5", 0.25), ("t6", 0.20), ("t7", 0.15)]
    recs = _recs(pairs)
    porta = {1000, 1002, 1004, 1005, 1006}
    testa_prima = [r["key"] for r in recs[:5]]
    n_prima = sum(1 for r in recs[:5] if r["_row"] in porta)

    out, ret = proietta_su_concetto(
        recs, col=3, porta_concetto=lambda row, col: row in porta, propagati=(),
        ha_metadati=lambda row: True,
    )
    testa_dopo = [r["key"] for r in out[:5]]
    n_dopo = sum(1 for r in out[:5] if r["_row"] in porta)
    assert n_dopo >= n_prima
    assert n_dopo == 5, (testa_prima, testa_dopo)
    assert ret > 0.0

    # i titoli che il concetto NEGA esplicitamente (hanno metadati e non lo portano) escono
    assert all(r["_row"] in porta for r in out)
    # un titolo senza metadati (UNKNOWN) resta, con il peso 0.35, e non conta nella retention
    out_u, ret_u = proietta_su_concetto(
        recs[:3], col=3, porta_concetto=lambda row, col: row == 1000, propagati=(),
        ha_metadati=lambda row: row != 1001,
    )
    assert [r["key"] for r in out_u] == ["t0", "t1"]
    assert abs(out_u[1]["punteggio"] - 0.45 * 0.35) < 1e-9
    assert abs(ret_u - 0.50 / (0.50 + 0.45 + 0.40)) < 1e-9


def test_una_faccetta_ha_la_testa_disgiunta_dal_padre():
    """Una faccetta (concetto + qualificatore anni '80) ha una testa DIVERSA dal padre.

    Stesso concetto, stessa camminata: il qualificatore strutturale (ANNO) fa uscire i titoli
    dell'epoca sbagliata. La testa della faccetta e' disgiunta da quella del padre.
    """
    pairs = [("v%d" % i, 1.0 - 0.05 * i) for i in range(10)]
    recs = _recs(pairs)
    porta = set(range(1000, 1010))                 # tutti portano il concetto
    # i PRIMI cinque della camminata libera NON sono gli anni '80: la faccetta deve pescarli DOPO
    anni = {1000 + i: (2005 + i) if i < 5 else (1985 + (i - 5)) for i in range(10)}
    q = QUALIFICATORI_PER_LABEL["anni '80"]

    padre, _ = proietta_su_concetto(
        recs, col=1, porta_concetto=lambda row, col: row in porta, propagati=(),
        ha_metadati=lambda row: True,
    )
    figlia, _ = proietta_su_concetto(
        recs, col=1, porta_concetto=lambda row, col: row in porta, propagati=(),
        ha_metadati=lambda row: True,
        stato_qual=lambda row: stato_qualificatore(q, anni[row]),
    )
    testa_p = [r["key"] for r in padre[:5]]
    testa_f = [r["key"] for r in figlia[:5]]
    assert len(testa_f) == 5
    assert set(testa_p) & set(testa_f) == set(), (testa_p, testa_f)
    assert all(1980 <= anni[r["_row"]] <= 1989 for r in figlia[:5])
    # il qualificatore nel nome e' una clausola del cancello come le altre
    cn = conferme_del_nome("Dark fantasy · anni '80",
                           [{"dark fantasy"}] * 5, None, None,
                           [anni[r["_row"]] for r in figlia[:5]], [0.0] * 5)
    assert confermato(cn.conferme, cn.valutabili, cn.ignoti) is True


# ----------------------------------------------------------------------------------------------
# TICKET 27 — il pool, la rotazione, le varianti
# ----------------------------------------------------------------------------------------------
def _pool_finto(n=14):
    righe = []
    for i in range(n):
        base = i * 100
        righe.append({
            "shelf_id": f"r{i:02d}",
            "medium": "movie",
            "parent": f"concetto{i // 2}",          # due righe per padre (faccette disgiunte)
            "qualifier": None if i % 2 == 0 else "recenti",
            "nomi": (f"Nome {i}", f"Variante {i}"),
            "top20": tuple(f"t{base + j}" for j in range(20)),
            "head5": frozenset(f"t{base + j}" for j in range(5)),
            "utilita": round(1.0 - 0.05 * i, 3),
            # TICKET 35 — la regola dei >= 2 semi: una riga da un seme solo non entra nel pool.
            # La fixture dichiara due semi (prima ne dichiarava uno: la regola e' cambiata).
            "semi": (f"s{i}", f"s{i}b"),
        })
    return righe


def test_la_rotazione_non_ripete_titoli_nei_primi5():
    """Nella stessa giornata due righe della board non condividono nessun titolo nei primi 5.

    Anche con un pool costruito per condividere un titolo nei primi 5 (il vincolo del POOL
    ammette 1 condiviso), la board del giorno non lo ammette: il vincolo e' 0.
    """
    pool = _pool_finto(14)
    # due righe che condividono un titolo nei primi 5: il pool le ammette, la board no
    pool[1]["top20"] = ("t000",) + pool[1]["top20"][1:]
    pool[1]["head5"] = frozenset(["t000"] + list(pool[1]["top20"][1:5]))
    giorno = dt.date(2026, 1, 5)
    for g in range(7):
        d = giorno + dt.timedelta(days=g)
        vista = ruota_pool(pool, "profilo_test", d, k_show=6)
        assert vista, d
        visti: set[str] = set()
        for v in vista:
            riga = next(x for x in pool if x["shelf_id"] == v["shelf_id"])
            assert not (set(riga["top20"][:5]) & visti), (d, v)
            visti.update(riga["top20"][:5])
        # nessun concetto padre ripetuto nella stessa giornata
        padri = [next(x for x in pool if x["shelf_id"] == v["shelf_id"])["parent"] for v in vista]
        assert len(padri) == len(set(padri)), (d, padri)
        # i nomi sono varianti VERIFICATE della riga (una delle `nomi`)
        for v in vista:
            riga = next(x for x in pool if x["shelf_id"] == v["shelf_id"])
            assert v["nome"] in riga["nomi"]


def test_la_variante_di_nome_e_sempre_verificata():
    """Una variante esiste solo se passa il cancello unico (>= 4/5) sulla testa attuale."""
    tema = (("dark fantasy", 4, 0, 6.0), ("comedy", 3, 1, 5.0))
    testa_ok = [{"dark fantasy", "comedy"}] * 4 + [{"comedy"}]
    var = varianti_verificate("Dark fantasy", tema, testa_kws=testa_ok)
    assert var[0] == "Dark fantasy"
    assert var == ("Dark fantasy",), var       # `comedy` e' 4/5 qui? vedi sotto

    testa_no = [{"dark fantasy"}] * 4 + [{"drama"}]   # `comedy` non c'e' nella testa
    var2 = varianti_verificate("Dark fantasy", tema, testa_kws=testa_no)
    assert var2 == ("Dark fantasy",)

    # una parola che la testa non conferma NON entra fra le varianti
    # TICKET 42: `halloween` non ha piu' un'etichetta in mappa (voce spenta): la seconda parola
    # del tema e' `zombie`, che resta in mappa e ha un lift alto.
    tema3 = (("dark fantasy", 4, 0, 6.0), ("zombie", 4, 1, 8.6))
    var3 = varianti_verificate("Dark fantasy", tema3,
                               testa_kws=[{"dark fantasy"}] * 5)
    assert "Zombie" not in var3
    var4 = varianti_verificate("Dark fantasy", tema3,
                               testa_kws=[{"dark fantasy", "zombie"}] * 5)
    assert "Zombie" in var4

    # una riga del pool porta solo nomi verificati
    class _Finto:
        nome = "Dark fantasy"
        medium = "movie"
        _nomi_varianti = var4
        top20_keys = ["t%d" % i for i in range(20)]
        catalog_id = "yaca_1_movie"
        _concetto_label = "Dark fantasy"
        _qualificatore = None
        confidenza = 0.9
        semi_keys = ()

    riga = riga_pool_da_shelf(_Finto())
    assert riga["nomi"][0] == "Dark fantasy"
    # TICKET 42: l'etichetta «Halloween» e' spenta; la variante verificata qui e' «Zombie».
    assert set(riga["nomi"]) <= {"Dark fantasy", "Zombie"}


def test_il_pool_e_stabile_a_parita_di_semi_e_data():
    """Stesso pool, stesso profilo, stessa data -> stessa board; e la rotazione e' PURA."""
    pool = _pool_finto(12)
    d = dt.date(2026, 1, 8)
    a = ruota_pool(pool, "profilo_A", d, k_show=6)
    b = ruota_pool(list(reversed(pool)), "profilo_A", d, k_show=6)
    assert a == b, "l'ordine del pool non deve cambiare la board"
    c = ruota_pool(pool, "profilo_A", d + dt.timedelta(days=1), k_show=6)
    assert a != c, "due giorni diversi non devono dare la stessa board"

    # `costruisci_pool` e' deterministico e applica i vincoli del pool
    cand = [{
        "shelf_id": r["shelf_id"], "medium": r["medium"], "parent": r["parent"],
        "qualifier": r["qualifier"], "nomi": r["nomi"], "top20": r["top20"],
        "head5": r["head5"], "utilita": r["utilita"], "semi": r["semi"],
    } for r in pool]
    p1 = costruisci_pool(cand, pool_budget=24)
    p2 = costruisci_pool(list(reversed(cand)), pool_budget=24)
    assert [x["shelf_id"] for x in p1] == [x["shelf_id"] for x in p2]
    # vincoli: al massimo 2 righe per concetto padre; RBO < 0.35 fra righe del pool
    from collections import Counter
    from graph.interessi import rbo_top
    padri = Counter(x["parent"] for x in p1)
    assert max(padri.values()) <= int(P.POOL_MAX_PER_PADRE)
    for i in range(len(p1)):
        for j in range(i + 1, len(p1)):
            assert rbo_top(list(p1[i]["top20"]), list(p1[j]["top20"])) < float(P.ACCORPA_RBO_HARD_POOL)


def test_i_parametri_del_giro6_sono_dichiarati():
    """I numeri del giro stanno in `parametri.py` con stato e fonte (non a mano nel codice)."""
    nomi = {n for n, *_ in P.SCHEDA}
    for n in ("RIGA_TESTA_MIN", "RIGA_TESTA_IGNOTI_MAX", "NAMING_ARRICCHIMENTO_MIN",
              "NAMING_LIFT_STRATO_MAX_GLOBALE", "CONCETTI_RIGHE", "CONCETTO_BACINO_MIN",
              "MASSA_PPR_MIN", "FACCETTE_SEMI_MIN", "FACCETTE_BACINO_MIN", "BLUEPRINT_MAX",
              "CONCETTO_CALIBRAZIONE_STIMA", "POOL_BUDGET", "POOL_BUDGET_MIN",
              "ACCORPA_RBO_HARD_POOL", "POOL_MAX_CONDIVISI_TESTA5", "POOL_MAX_PER_PADRE",
              "ROTATION_ENABLED", "ROTATION_K_SHOW", "ROTATION_ANCORE",
              "ROTATION_COOLDOWN_GIORNI", "ROTATION_JITTER", "ROTATION_ANIME_MAX"):
        assert n in nomi, n
    assert int(P.RIGA_TESTA_MIN) == 4
    assert float(P.MASSA_PPR_MIN) == 0.08
    assert int(P.ROTATION_K_SHOW) == 6
