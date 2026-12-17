"""Test del giro 5 di `tema-prima`: il buco delle conferme (24), il gate del lift (22), i semi orfani (23).

Tre cose, e si tengono: prima la misura diventa ONESTA (la guardia conta la stessa cosa dell'audit),
poi quella misura toglie i nomi incidentali (il lift), poi le regole rimaste fanno entrare in una
riga i semi che oggi non finiscono da nessuna parte.

  · `test_la_conferma_e_letterale_sul_nome_mostrato` (24)
  · `test_la_guardia_e_l_audit_contano_la_stessa_cosa` (24)
  · `test_l_artefatto_del_lift_ha_la_forma_attesa` (22)
  · `test_il_tag_incidentale_non_nomina` (22)
  · `test_un_orfano_senza_concetto_confermato_resta_fuori` (23)
  · `test_un_seme_orfano_library_puo_avere_una_riga_nominata` (23: il caso *Leon* -> Neo-noir)
"""
from __future__ import annotations

import json

import pytest

from graph import parametri as P
from graph.etichette_kw import ROLE_AMBIENTAZIONE, ROLE_FORMATO
from graph.tassonomia import (
    conferme_del_nome,
    lift_del_nome,
    nome_ammesso_dal_lift,
    soglia_lift_per,
)

# ----------------------------------------------------------------------------------------------
# TICKET 24 — il predicato letterale, uno e uno solo
# ----------------------------------------------------------------------------------------------
# Le righe sono CONGELATE: nome mostrato, keyword dei primi 5 titoli serviti, fatto strutturale
# (regista, studi) e il numero che la riga deve dire. Sono righe vere del dump del giro 4, scelte
# perche' coprono i quattro percorsi che il buco usava (tema, composto, fatto, ripescata).
RIGHE_CONGELATE: tuple[dict, ...] = (
    # TICKET 48 (G13-2): «Fantasmi» ha la clausola CNF che vieta il Natale (`christmas`,
    # `christmas eve`, `scrooge`, `holiday`): la riga congelata `Fantasmi · Vigilia di Natale`
    # (8 versioni del *Canto di Natale*, P02 S del giro 12) oggi vale 0, non 4. Era il nome che
    # diceva «fantasmi» su un film di Natale.
    {"nome": "Fantasmi · Vigilia di Natale", "atteso": 0,
     "kws": [["christmas", "christmas eve", "ghost", "holiday"],
             ["christmas", "christmas eve", "ghost", "spirit"],
             ["christmas", "christmas eve", "ghost"],
             ["christmas", "christmas eve", "ghost"],
             ["christmas", "christmas eve"]],
     "dirs": [0, 0, 0, 0, 0], "comps": [[], [], [], [], []]},
    # TICKET 42: «Halloween» e' un'etichetta SPENTA; la riga congelata con la stessa forma (una
    # parola, 4 titoli su 5, un quinto titolo che non la porta) e' «Zombie».
    {"nome": "Zombie", "atteso": 4,
     "kws": [["zombie", "outbreak"], ["zombie"], ["zombie", "party"],
             ["zombie", "ghost"], ["scream"]],
     "dirs": [0, 0, 0, 0, 0], "comps": [[], [], [], [], []]},
    # un composto in cui una parte NON e' confermata: il numero e' il minimo, non il massimo
    {"nome": "Demoni · Magia", "atteso": 3,
     "kws": [["demon", "magic"], ["demon"], ["magic", "demon"], ["demon"], ["magic", "demon"]],
     "dirs": [0, 0, 0, 0, 0], "comps": [[], [], [], [], []]},
    # il ternario: un titolo senza keyword e senza fatto e' IGNOTO, non un no
    # (TICKET 42: «Natale» e' spenta; la stessa forma si misura su «Vigilia di Natale»)
    {"nome": "Vigilia di Natale", "atteso": 3,
     "kws": [["christmas eve"], ["christmas eve"], ["christmas eve"], [], []],
     "dirs": [0, 0, 0, 0, 0], "comps": [[], [], [], [], []]},
)


def test_la_conferma_e_letterale_sul_nome_mostrato():
    """`conferme_del_nome` conta i titoli che portano la parola SCRITTA nel nome (ticket 24).

    Il difetto che chiude: la riga dichiarava `conferme=4` e ne mostrava 1, perche' il numero veniva
    dal tema (tutte le sue keyword) e non dal nome. Qui il predicato e' il testo: un composto vale
    il minimo delle parti, e l'ignoranza (titolo senza keyword ne' fatto) non conta come negazione.
    """
    for r in RIGHE_CONGELATE:
        cn = conferme_del_nome(r["nome"], r["kws"], r["dirs"], r["comps"])
        assert cn.conferme == r["atteso"], (r["nome"], cn)
        assert cn.canale in ("keyword", "fatto", "mista", "nessuna"), cn.canale
    # il composto e' il MINIMO delle parti, non il massimo: 5/5 su «Demoni», 0/5 su «Magia»
    cn = conferme_del_nome("Demoni", [["demon"]] * 5, [0] * 5, [[]] * 5)
    assert cn.conferme == 5
    cn = conferme_del_nome("Demoni · Magia", [["demon"]] * 5, [0] * 5, [[]] * 5)
    assert cn.conferme == 0, "una parte sola che regge non fa vero il composto"
    cn = conferme_del_nome("Demoni · Magia", [["demon", "magic"]] * 5, [0] * 5, [[]] * 5)
    assert cn.conferme == 5
    # il FATTO e' una prova come la keyword (ticket 21): i film di Miyazaki sono «Animazione
    # d'autore» anche senza `hand drawn animation` in nessun titolo.
    cn = conferme_del_nome("Animazione d'autore", [[]] * 5, [608] * 5, [[]] * 5)
    assert cn.conferme == 5 and cn.canale == "fatto", cn
    cn = conferme_del_nome("Animazione d'autore", [[]] * 5, [525] * 5, [[]] * 5)
    assert cn.conferme == 0, "Nolan non e' in lista: il fatto e' esatto, non elastico"
    # un nome che non e' ne' etichetta di mappa ne' voce: non risolvibile, non zero
    assert conferme_del_nome("Parola Inventata", [[]] * 5).canale == "non-risolvibile"


def test_la_guardia_e_l_audit_contano_la_stessa_cosa():
    """La guardia (`interessi._conferme_testa`) e l'audit contano con la STESSA funzione.

    Il ticket 24 vieta una seconda implementazione: qui si verifica che la funzione del predicato
    (usata dall'audit e dal campo `conferme` del dump) e la regola di maggioranza della guardia
    (`confermato`, usata in `interessi.py`) diano lo stesso verdetto sulle righe congelate. E che il
    dump — dopo il ticket 24 — non abbia piu' righe col campo `conferme` diverso dal nome mostrato.
    """
    from graph.tassonomia import confermato

    for r in RIGHE_CONGELATE:
        cn = conferme_del_nome(r["nome"], r["kws"], r["dirs"], r["comps"])
        # la guardia ammette la riga esattamente quando `confermato` dice di si' sul numero del nome.
        # DAL TICKET 25 la soglia e' 4 su 5 (era 3): la definizione vive in `parametri.RIGA_TESTA_MIN`,
        # e qui si verifica che `confermato` la segua (non che il numero sia quello di ieri).
        assert confermato(cn.conferme, cn.valutabili, cn.ignoti) == (
            cn.conferme >= int(P.RIGA_TESTA_MIN)), (r["nome"], cn)

    path = (__import__("pathlib").Path(__file__).resolve().parents[3]
            / ".scratch" / "tema-prima" / "dump-giro5a.json")
    if not path.is_file():
        pytest.skip("dump del giro 5 assente: la verifica sul banco si fa con il comando del report")
    rows = json.loads(path.read_text(encoding="utf-8"))
    # il FATTO STRUTTURALE si legge dai metadati grezzi, come fa l'audit (`DIR` del canone e il
    # sidecar degli studi): senza, le righe nominate dal regista sembrerebbero sbagliate.
    from graph import canon as K
    DIR = K.metadati().get("DIR")
    STUDI = K.studi()
    _keys, row_of, _n, _is_tv = K.titoli()
    diverse = 0
    for r in rows:
        if r["mini"] or r.get("size", 0) < 2 or r.get("nome_fonte") in ("perche_hai_visto", None):
            continue
        # TICKET 31 — «Cyberpunk» ha una firma NUOVA (co-occorrenza >= 2 segnali): il dump del giro
        # 5 dichiarava 4 conferme con il sacco di keyword, il predicato a firma ne conta 3 (una
        # riga su 552). La definizione e' cambiata per disegno, quindi la riga non si confronta
        # con un numero misurato da un altro predicato.
        # TICKET 38.5 — anche le tre voci recidive strette (Anime romantici, Anime shonen,
        # Fantascienza post-apocalittica) hanno un predicato NUOVO: stesso motivo.
        if any(_v in str(r.get("nome") or "") for _v in
               ("Cyberpunk", "Anime romantici", "Anime shōnen", "Fantascienza post-apocalittica")):
            continue
        # TICKET 42 — il giro 11 ha cambiato due definizioni per disegno:
        #   · le 32 voci spente e le 14 clausole CNF delle voci recidive (`clausole_g11`);
        #   · la regola G1: un titolo con una keyword di stand-up/concerto/making-of non conferma
        #     piu' un concetto di finzione (righe come «Rock», «Concerti», «Erotismo», «Amore gay»
        #     dichiaravano 4-5 conferme e oggi ne dichiarano 0-1 perche' nella testa c'e' un
        #     documentario musicale). Sono righe confrontate con un predicato che non esiste piu'.
        from graph.clausole_g11 import (VOCI_DISATTIVATE_G11 as _SPENTE_G11,
                                        PATCH_PER_NOME as _PATCH_G11,
                                        FICTION_FORBID_KEYWORDS as _G1_KW)
        _nome_r = str(r.get("nome") or "")
        if any(_v in _nome_r for _v in _SPENTE_G11) or any(_v in _nome_r for _v in _PATCH_G11):
            continue
        # TICKET 48 (G13-2): anche le clausole CNF strette (Documentari sportivi, Commedie
        # natalizie, Boys' Love) e le clausole paese del ticket 47 cambiano la definizione del
        # nome su questo dump: le righe con quei nomi non si confrontano con un numero misurato
        # da un predicato che non esiste piu'.
        if any(_v in _nome_r for _v in ("Documentari sportivi", "Commedie natalizie",
                                        "Boys' Love (BL)", "Commedie britanniche",
                                        "Poliziesco britannico", "Drammi francesi",
                                        "Nordic noir", "Thriller spagnoli",
                                        "Thriller coreani", "K-drama romantici",
                                        "Horror giapponese")):
            continue
        if any(set(t.get("kws") or ()) & set(_G1_KW) for t in (r.get("testa") or [])[:5]):
            continue
        testa = (r.get("testa") or [])[:5]
        kws = [set(t.get("kws") or ()) for t in testa]
        if len(kws) < 5:
            continue
        rr = [row_of.get(str(t.get("key") or "")) for t in testa]
        dirs = [int(DIR[x]) if (x is not None and DIR is not None) else 0 for x in rr]
        comps = [list(STUDI.get(int(x), ())) if x is not None else [] for x in rr]
        cn = conferme_del_nome(str(r["nome"]), kws, dirs, comps)
        if cn.canale == "non-risolvibile":
            continue
        diverse += int(cn.conferme != int(r.get("conferme", -1)))
    assert diverse == 0, f"{diverse} righe dichiarano un numero che il nome non mostra"


# ----------------------------------------------------------------------------------------------
# TICKET 22 — il gate del lift
# ----------------------------------------------------------------------------------------------
def test_l_artefatto_del_lift_ha_la_forma_attesa():
    """`graph/data/lift-etichette.json`: manifest con sha256, un lift per etichetta e per voce."""
    p = __import__("pathlib").Path(__file__).resolve().parents[1] / "data" / "lift-etichette.json"
    assert p.is_file(), (
        "artefatto mancante: si rigenera con `py -3 services/graph/upstream/lift-etichette.py`")
    grezzo = json.loads(p.read_text(encoding="utf-8"))
    man = grezzo["manifest"]
    for chiave in ("versione", "formula", "canone", "archi", "keyword_misurate", "sha256_payload"):
        assert chiave in man, chiave
    assert man["versione"] == 2          # ticket 25: quattro strati + prevalenza
    assert man["canone"] == 76497
    assert man["strati"] == ["movie_live", "movie_anime", "series_live", "series_anime"]
    assert len(man["sha256_payload"]) == 64
    nomi = grezzo["nomi"]
    assert len(nomi) > 300
    for nome, v in list(nomi.items())[:200]:
        assert v["tipo"] in ("mappa", "tassonomia"), (nome, v)
        assert v["lift"] is None or isinstance(v["lift"], float)
        assert set((v.get("lift_strato") or {}).keys()) <= set(man["strati"]), (nome, v)
    # i valori di riferimento del ticket sono riprodotti (tolleranza 5%)
    for tag, atteso in (("new york city", 1.05), ("1970s", 1.63), ("anime", 2.56),
                        ("neo-noir", 6.49), ("isekai", 44.05)):
        etichetta = {"new york city": "New York", "1970s": "Anni Settanta",
                     "anime": "Anime", "neo-noir": "Neo-noir", "isekai": "Isekai"}[tag]
        got = lift_del_nome(etichetta)
        assert got is not None and abs(got - atteso) / atteso <= 0.05, (etichetta, got, atteso)


def test_il_tag_incidentale_non_nomina():
    """Un'etichetta di ambientazione sotto soglia non puo' dare il nome (ticket 22).

    «New York» (1,05x), «Anni Quaranta» (3,44x), «Londra» (1,90x) sono TAG INCIDENTALI: il titolo li
    porta, i suoi vicini no. «Irlanda» (42x) e «Joseon» (87x) no: quelli sono generi. E i formati
    (`Anime`, `Dal manga`) restano esenti, perche' il loro lift basso non e' un errore (ticket 16).
    """
    assert "New York" in ROLE_AMBIENTAZIONE and "Anni Quaranta" in ROLE_AMBIENTAZIONE
    assert soglia_lift_per("New York") > soglia_lift_per("Neo-noir")
    assert nome_ammesso_dal_lift("New York") is False
    assert nome_ammesso_dal_lift("Anni Quaranta") is False
    assert nome_ammesso_dal_lift("Londra") is False
    assert nome_ammesso_dal_lift("Irlanda") is True
    assert nome_ammesso_dal_lift("Joseon") is True
    # i formati non si toccano (TICKET 48: `Dal manga` e' spenta come nome — il formato resta
    # esente per le etichette di formato ancora in mappa, es. `Dal manhwa`)
    for f in ("Anime", "Dal manhwa"):
        assert nome_ammesso_dal_lift(f) is True
    # una parola che l'artefatto non conosce non fa perdere un nome: non si toglie niente
    assert nome_ammesso_dal_lift("Parola Inventata") is True

    # e il gate agisce DENTRO la nomina: un tema incidentale non produce quel nome
    ev = {
        "size": 2, "medium": "movie", "anime_pct": 0.0, "adult_pct": 0.0,
        "member_kws": [{"new york city"}, {"new york city"}],
        "repr_seeds": ["A", "B"], "solo_watchlist": False,
        "tema": (("new york city", 2, 0, 6.0),),
        "titoli_kws": [{"new york city"}] * 5,
    }
    from graph.tassonomia import assegna_etichetta_cluster
    nome, fonte, _c, _e = assegna_etichetta_cluster(ev, tassonomia=[], kw_idf={}, priors={})
    assert "New York" not in str(nome), nome
    assert fonte == "perche_hai_visto"


# ----------------------------------------------------------------------------------------------
# TICKET 23 — i semi orfani
# ----------------------------------------------------------------------------------------------
def test_un_orfano_senza_concetto_confermato_resta_fuori():
    """Se il concetto del seme non e' confermato in testa, il seme resta fuori: niente nome inventato.

    La riga da seme orfano passa la stessa verifica di tutte le altre: qui il concetto
    (`neo-noir`) non c'e' nei titoli della testa, quindi `confermato` dice di no.
    """
    from graph.tassonomia import confermato

    kws_testa = [{"comedy"}, {"comedy"}, {"romance"}, {"comedy"}, {"drama"}]
    cn = conferme_del_nome("Neo-noir", kws_testa)
    assert cn.conferme == 0
    assert confermato(cn.conferme, cn.valutabili) is False

    # e il concetto di FORMATO non e' un concetto: `Anime` non nomina una riga orfana
    assert "anime" in ROLE_FORMATO
    assert nome_ammesso_dal_lift("Anime") is True     # esente dal gate...
    assert not [k for k in ("anime",) if k not in ROLE_FORMATO]   # ...ma escluso dalla regola


def test_un_seme_orfano_library_puo_avere_una_riga_nominata():
    """*Leon* e' `library`, porta `neo-noir` (lift 6,49x) e non aveva nessuna riga (ticket 23).

    Il caso simbolo: un seme isolato dentro un profilo da 21, escluso dalle mini-righe perche'
    `library` non e' un segnale forte. Se il concetto e' confermato in testa, il seme genera una
    riga — e quella riga e' una riga come le altre.
    """
    # la testa della camminata di Leon: Pulp Fiction, Seven, Il quinto elemento, I soliti sospetti,
    # Lock & Stock — tre dei cinque portano `neo-noir` (i primi tre).
    kws_testa = [{"neo-noir", "crime"}, {"neo-noir", "serial killer"},
                 {"neo-noir", "future"}, {"crime", "heist"}, {"crime", "comedy"}]
    cn = conferme_del_nome("Neo-noir", kws_testa)
    assert cn.conferme == 3
    from graph.tassonomia import confermato
    # DAL TICKET 25 il cancello e' 4/5: 3 su 5 non basta piu'. La riga di *Leon* deve arrivare a
    # 4/5 con la camminata PROIETTATA sul concetto (ticket 26), non con l'eccezione del vecchio 3/5.
    assert confermato(cn.conferme, cn.valutabili) is False
    assert nome_ammesso_dal_lift("Neo-noir") is True


def test_i_parametri_del_giro_sono_dichiarati():
    """I tre numeri del giro stanno in `parametri.py`, con stato e fonte (non a mano nel codice)."""
    nomi = {n for n, _v, _s, _p, _d in P.SCHEDA}
    for n in ("NAMING_LIFT_MIN", "NAMING_LIFT_MIN_AMBIENTE", "ORFANI_RIGHE_MAX",
              "ORFANI_MARGINE", "ORFANI_SEMI_MAX", "ORFANI_CONCETTI_MAX"):
        assert n in nomi, n
    assert P.NAMING_LIFT_MIN_AMBIENTE >= 3 * P.NAMING_LIFT_MIN
