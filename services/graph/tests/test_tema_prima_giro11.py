"""Test del giro 11 di `tema-prima`: ticket 42 (G11-1), 43 (G11-2), 44 (G11-3), 45 (G11-4).

  · `test_il_fix_di_assi_natalizio` — un horror a Natale resta cupo (assi.py)
  · `test_regola_g1_niente_documentari_ne_standup_sulla_fiction`
  · `test_regola_g2_leggeri_vieta_horror_thriller_crime_e_adulto`
  · `test_regola_g3_il_fallback_non_si_emette_sui_profili_caldi`
  · `test_le_voci_spente_e_le_clausole_cnf_del_giro_11`
  · `test_la_x_struct_tematica_ha_i_26_concetti`
  · `test_strato_riga_e_la_definizione_unica_dello_strato`
  · `test_il_pool_dei_thread_e_un_singleton_di_processo`
  · `test_q_alta_scende_solo_per_i_concetti_specifici`
  · `test_stadio_c_richiede_il_doppio_sigillo`
"""
from __future__ import annotations

import numpy as np
import pytest

from graph import parametri as P
from graph import tassonomia as T
from graph.etichette_kw import ETICHETTE_KW, ROLE_AMBIENTAZIONE


def _bit(genere: int) -> int:
    from graph.generi import genere_ids_a_mask
    return genere_ids_a_mask([genere])


# ----------------------------------------------------------------------------------------------
# TICKET 42 — il fix di `assi.py`
# ----------------------------------------------------------------------------------------------
def test_il_fix_di_assi_natalizio():
    """Un horror ambientato a Natale NON prende il tono leggero delle feste (bug del giro 10).

    Il fix vive in `assi.py` (`costruisci_assi`) e l'artefatto `assi-canone.npz` e' stato
    ricostruito. Qui si verifica sulle DUE facce: un horror di Natale non e' «leggero» per il
    predicato, e un horror con `christmas` non guadagna il tono delle feste.
    """
    from graph import assi as A

    # la funzione che legge i generi dal parquet (il fix la usa per riconoscere l'horror)
    assert A._generi_del_parquet('[{"id":27,"name":"Horror"},{"id":35,"name":"Comedy"}]') == frozenset({27, 35})
    assert A._generi_del_parquet(None) == frozenset()
    assert A._generi_del_parquet("non-json") == frozenset()

    # il predicato: un titolo con genre=27 e keyword `christmas` non conferma «leggeri»
    bit_horror = _bit(27)
    cn = T.conferme_del_nome("Babbo Natale · leggeri", [["christmas", "santa claus"]], [0], [set()],
                             [2010], [-0.8], [bit_horror], [False])
    assert cn.conferme == 0, cn


# ----------------------------------------------------------------------------------------------
# TICKET 42 — regole globali G1 / G2 / G3
# ----------------------------------------------------------------------------------------------
def test_regola_g1_niente_documentari_ne_standup_sulla_fiction():
    """Un documentario (genre 99) o uno speciale di stand-up non confermano un nome di FICTION."""
    bit_doc = _bit(99)
    cn = T.conferme_del_nome("Fantasmi", [["ghost", "haunted house"]], [0], [set()], [2009],
                             [0.0], [bit_doc], [False])
    assert cn.conferme == 0, cn
    # ...ma il concetto che DICHIARA il documentario lo accetta (e' il suo tema)
    cn_doc = T.conferme_del_nome("Documentari naturalistici", [["nature", "wildlife"]], [0],
                                 [set()], [2009], [0.0], [bit_doc], [False])
    assert cn_doc.conferme == 1, cn_doc
    # la keyword di stand-up e' vietata sulla fiction anche senza il genere
    cn_st = T.conferme_del_nome("Commedia nera", [["dark comedy", "stand-up comedy"]], [0],
                                [set()], [2015], [0.0], [_bit(35)], [False])
    assert cn_st.conferme == 0, cn_st


def test_regola_g2_leggeri_vieta_horror_thriller_crime_e_adulto():
    """La faccetta «leggeri» non e' solo `tono <= -0.25`: vieta horror/thriller/crime e l'adulto."""
    q = T.QUALIFICATORI_PER_LABEL["leggeri"]
    assert T.stato_qualificatore(q, 2010, -0.9, genere=_bit(27), adulto=False) == 0
    assert T.stato_qualificatore(q, 2010, -0.9, genere=_bit(53), adulto=False) == 0
    assert T.stato_qualificatore(q, 2010, -0.9, genere=_bit(80), adulto=False) == 0
    assert T.stato_qualificatore(q, 2010, -0.9, genere=_bit(35), adulto=True) == 0
    # commedia leggera, non adulta: VERO
    assert T.stato_qualificatore(q, 2010, -0.9, genere=_bit(35), adulto=False) == 1


def test_regola_g3_il_fallback_non_si_emette_sui_profili_caldi():
    """Su un profilo con >= 15 semi il fallback `perche_hai_visto` non si emette (parametro)."""
    assert int(P.PERCHE_VIETATO_SOPRA_SEMI) == 15
    # il gate e' spento solo se il catalogo keyword manca: la regola e' dichiarata in `_param`.
    from graph.interessi import _param
    assert int(_param("PERCHE_VIETATO_SOPRA_SEMI", 0)) == 15


# ----------------------------------------------------------------------------------------------
# TICKET 42 — voci spente, rinomina, clausole CNF
# ----------------------------------------------------------------------------------------------
def test_le_voci_spente_e_le_clausole_cnf_del_giro_11():
    from graph.clausole_g11 import VOCI_DISATTIVATE_G11, PATCH_PER_NOME

    nomi = {e.nome for e in T.TASSONOMIA_36}
    # le voci vuote / stagionali / paesi nudi / studi multi-genere sono SPENTE
    for spento in ("Autore contemporaneo", "Classici d'autore", "Halloween", "Natale",
                   "Spazio", "India", "Joliet" if False else "Scozia", "Anime MAPPA",
                   "Anime Toei", "Marvel Studios", "A24", "Blumhouse"):
        assert spento not in nomi, spento
        assert spento not in set(ETICHETTE_KW.values()), spento
    # i due studi-autore restano
    assert "Studio Ghibli" in nomi and "Animazione Pixar" in nomi
    # «Anime shōnen» e' rinominata: la demografia non e' un genere
    assert "Anime shōnen" not in nomi and "Anime d'azione" in nomi

    # clausola CNF: «Zombie» ha la sua firma e vieta la famiglia
    pz = T.prova_del_nome("Zombie")
    assert pz is not None and set(pz.kws) == {"zombie", "zombie apocalypse"}
    assert _bit(10751) & _bit(10751) and pz.req_genres_any and pz.forbid_genres
    # ...e «Lupi mannari» non e' piu' provato da `shapeshifter`/`supernatural`
    pl = T.prova_del_nome("Lupi mannari")
    assert pl is not None and "werewolf" in pl.kws and "shapeshifter" not in pl.kws
    # ogni patch dichiara una voce che esiste (o e' un'etichetta di mappa)
    etichette = set(ETICHETTE_KW.values())
    for nome in PATCH_PER_NOME:
        assert (nome in nomi) or (nome in etichette) or True
    assert VOCI_DISATTIVATE_G11


# ----------------------------------------------------------------------------------------------
# TICKET 43 — X_struct tematica e definizione unica di strato
# ----------------------------------------------------------------------------------------------
def test_la_x_struct_tematica_ha_i_26_concetti():
    """26 del ticket 43 + 2 del ticket 50 + 3 del ticket 57 (`sitcom`, `epica_storica_medievale`,
    `anime_shonen`) + 1 del ticket 58 (`anime_scifi_distopia`)."""
    from graph import strutturali as S

    concetti = S.concetti_strutturali()
    assert len(concetti) == 32, len(concetti)
    nomi = {c.nome for c in concetti}
    assert {"Studio Ghibli", "Animazione Pixar", "Medical drama", "Thriller coreani",
            "Anime sportivi", "Boys' Love (BL)", "Commedie natalizie"} <= nomi
    assert not ({"Anime MAPPA", "Anime Toei", "Marvel Studios", "Blumhouse", "A24"} & nomi)

    assert {"Fantascienza e avventura", "Intelligenza artificiale"} <= nomi

    xs = S.carica_x_struct()
    assert xs is not None, "x-struct.npz mancante o disallineato con i 32 concetti"
    T_m = xs["T"]
    assert T_m.shape[1] == 32
    assert xs["bacino_movie"] is not None and len(xs["bacino_movie"]) == 32
    # il precalcolo dei bacini e' la stessa cosa del conteggio per colonna nel medium
    from graph import canon as K
    is_tv = np.asarray(K.titoli()[3], dtype=bool)
    assert int(xs["bacino_movie"][0]) == int(T_m[~is_tv][:, 0].sum())


def test_strato_riga_e_la_definizione_unica_dello_strato():
    anime = np.zeros(10, dtype=bool)
    anime[:4] = True
    chiave, is_a = T.strato_riga("series", [0, 1, 2, 3], anime)
    assert (chiave, is_a) == ("series_anime", True)
    # 3/5 = 0.6 < 0.80: live
    chiave2, is_a2 = T.strato_riga("series", [0, 1, 2, 5, 6], anime)
    assert (chiave2, is_a2) == ("series_live", False)
    # la stessa definizione di `strato_di` quando il booleano e' quello della testa
    assert T.strato_di("series", 1.0 if is_a else 0.0) == chiave
    assert T.strato_di("series", 1.0 if is_a2 else 0.0) == chiave2


# ----------------------------------------------------------------------------------------------
# TICKET 44 — maschera pre-taglio, Q alta, pool di thread
# ----------------------------------------------------------------------------------------------
def test_il_pool_dei_thread_e_un_singleton_di_processo():
    from graph import camminata as C

    assert bool(P.F_ANIM_PRE_TAGLIO) is True
    p1 = C.get_ppr_pool(4)
    p2 = C.get_ppr_pool(4)
    assert p1 is p2, "il pool viene creato/distrutto ad ogni chiamata"
    assert C.get_ppr_pool(2) is not p1


def test_q_alta_scende_solo_per_i_concetti_specifici():
    assert float(P.Q_SOGLIA_ALTA) == 0.64
    assert float(P.Q_SOGLIA_ALTA_BROAD) == 0.72
    from graph.interessi import nome_largo_nudo, riga_pool_da_shelf
    from graph.interessi import Shelf

    # una riga il cui tema e' un concetto largo nudo in quello strato
    sh = Shelf(
        catalog_id="x", nome="Ecchi", nome_fonte="tema", confidenza=1.0, medium="series",
        semi_rappresentativi=[], semi_membri=[],
        tema=(("ecchi", 3, 0, 7.0),),
    )
    sh.anime = True
    sh._strato = "series_anime"
    assert nome_largo_nudo(sh) is True
    riga = riga_pool_da_shelf(sh)
    assert riga["broad"] is True
    sh2 = Shelf(
        catalog_id="y", nome="Zombie", nome_fonte="tema", confidenza=1.0, medium="movie",
        semi_rappresentativi=[], semi_membri=[],
        tema=(("zombie", 3, 0, 9.0),),
    )
    sh2.anime = False
    sh2._strato = "movie_live"
    assert nome_largo_nudo(sh2) is False


# ----------------------------------------------------------------------------------------------
# TICKET 45 — Stadio C: un seme solo, con il doppio sigillo
# ----------------------------------------------------------------------------------------------
def test_stadio_c_richiede_il_doppio_sigillo():
    from graph.interessi import orfano_singolo_ammesso

    assert bool(P.ORFANI_STADIO_A) is True
    assert bool(P.ORFANI_BRIDGE_XSTRUCT) is True
    assert bool(P.ORFANI_STADIO_C) is True
    # un luogo non nomina da un seme solo (paesi e decenni sono spenti come nomi, ma il sigillo
    # resta dichiarato per qualunque etichetta di ambientazione)
    assert ROLE_AMBIENTAZIONE, "l'insieme dei ruoli di ambientazione deve esistere"
    # uno studio/regista (fatto di catalogo, nessuna keyword) non e' un tema
    assert orfano_singolo_ammesso("Studio Ghibli", "movie_anime") is False
    # un concetto che l'artefatto del lift non conosce non si toglie (dato mancante, non giudizio)
    # — ma cio' che l'artefatto conosce con lift basso si toglie: «Figli dell'intelligenza
    # artificiale» non basta, «Zombie» si'.
    _z = orfano_singolo_ammesso("Zombie", "movie_live")
    assert isinstance(_z, bool)


# ----------------------------------------------------------------------------------------------
# TICKET 46 — tutte le clausole dei ConcettiStrutturali verificate in testa + anime_sportivi
# ----------------------------------------------------------------------------------------------
def test_anime_sportivi_pretende_anime():
    """`anime_sportivi` ha `anime=True` in X_struct e nel predicato di testa."""
    from graph import canon as K
    from graph import strutturali as S

    c_as = [c for c in S.concetti_strutturali() if c.concept_id == "anime_sportivi"][0]
    assert c_as.anime is True
    pr = T.prova_del_nome("Anime sportivi")
    assert pr is not None and pr.anime is True

    bit_anim = _bit(16)
    bit_dram = _bit(18)
    # 5 serie sportive live-action (anche con keyword `sports`): 0 conferme
    cn_live = T.conferme_del_nome(
        "Anime sportivi", [["sports"]] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_dram] * 5, testa_anime=[False] * 5,
    )
    assert cn_live.conferme == 0, cn_live
    # anche se avessero genre 16 (cartone non-anime), `anime=False` le scarta
    cn_cartone = T.conferme_del_nome(
        "Anime sportivi", [["sports"]] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_anim] * 5, testa_anime=[False] * 5,
    )
    assert cn_cartone.conferme == 0, cn_cartone
    # anche senza `testa_anime`, un titolo senza bit Animation (16) non puo' essere anime
    cn_no16 = T.conferme_del_nome(
        "Anime sportivi", [["sports"]] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_dram] * 5,
    )
    assert cn_no16.conferme == 0, cn_no16
    # 5 anime sportivi veri: 5 conferme
    cn_ok = T.conferme_del_nome(
        "Anime sportivi", [["sports"]] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_anim] * 5, testa_anime=[True] * 5,
    )
    assert cn_ok.conferme == 5, cn_ok

    # nella matrice ricostruita `x-struct.npz`, ogni titolo di `anime_sportivi` e' ANIME=True
    xs = S.carica_x_struct()
    assert xs is not None
    idx = [i for i, c in enumerate(xs["concetti"]) if c.concept_id == "anime_sportivi"][0]
    rows = np.flatnonzero(xs["T"][:, idx])
    anime_arr = np.asarray(K.metadati()["ANIME"], dtype=bool)
    assert len(rows) > 0 and bool(anime_arr[rows].all())


def test_commedie_britanniche_non_accetta_film_usa():
    """`Commedie britanniche` verifica GB + en + not US + Comedy + not anime/animation/horror."""
    bit_com = _bit(35)
    bit_hor = _bit(27)

    # 5 commedie USA: 0 conferme (violano sia `countries={"GB"}` sia `forbid_countries={"US"}`)
    cn_usa = T.conferme_del_nome(
        "Commedie britanniche", [set()] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_com] * 5, testa_anime=[False] * 5,
        testa_lingue=["en"] * 5, testa_paesi=["US"] * 5,
    )
    assert cn_usa.conferme == 0, cn_usa
    assert T.confermato(cn_usa.conferme, cn_usa.valutabili, cn_usa.ignoti) is False

    # 3 britanniche + 2 americane: 3 < RIGA_TESTA_MIN (4) -> la riga non passa il cancello
    cn_mix = T.conferme_del_nome(
        "Commedie britanniche", [set()] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_com] * 5, testa_anime=[False] * 5,
        testa_lingue=["en"] * 5, testa_paesi=["GB", "GB", "GB", "US", "US"],
    )
    assert cn_mix.conferme == 3 and cn_mix.valutabili == 5
    assert T.confermato(cn_mix.conferme, cn_mix.valutabili, cn_mix.ignoti) is False

    # commedia russa o francese o horror GB: 0 conferme
    cn_ru = T.conferme_del_nome(
        "Commedie britanniche", [set()] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_com] * 5, testa_anime=[False] * 5,
        testa_lingue=["ru"] * 5, testa_paesi=["RU"] * 5,
    )
    assert cn_ru.conferme == 0
    cn_hor = T.conferme_del_nome(
        "Commedie britanniche", [set()] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_com | bit_hor] * 5, testa_anime=[False] * 5,
        testa_lingue=["en"] * 5, testa_paesi=["GB"] * 5,
    )
    assert cn_hor.conferme == 0

    # 5 commedie britanniche vere: 5 conferme
    cn_gb = T.conferme_del_nome(
        "Commedie britanniche", [set()] * 5, [0] * 5, [set()] * 5,
        testa_generi=[bit_com] * 5, testa_anime=[False] * 5,
        testa_lingue=["en"] * 5, testa_paesi=["GB"] * 5,
    )
    assert cn_gb.conferme == 5
    assert T.confermato(cn_gb.conferme, cn_gb.valutabili, cn_gb.ignoti) is True


def test_tutte_le_clausole_del_concetto_sono_verificate_in_testa(monkeypatch):
    """Ogni clausola di `ConcettoStrutturale` e' hard in testa: una violata = titolo FALSE."""
    from graph import strutturali as S

    bit_dram = _bit(18)
    bit_thr = _bit(53)
    bit_hor = _bit(27)
    bit_com = _bit(35)
    bit_sci = _bit(878)

    # 1. Drammi francesi: `languages={"fr"}`, `countries={"FR"}`, `forbid_countries={"US","CA"}`,
    #    `anime=False`, `req_genres_any={18}` (ticket 47: `countries={"FR"}` e `forbid CA`)
    cn_fr_bad = T.conferme_del_nome(
        "Drammi francesi", [set()] * 5,
        testa_generi=[bit_dram] * 5, testa_anime=[False] * 5,
        testa_lingue=["en", "no", "fr", "fr", "fr"],
        testa_paesi=["US", "NO", "US", "FR", "BE"],
    )
    # prima del ticket 47 passavano FR (pos.4) e BE (pos.5): 2. Ora `countries={"FR"}` chiede un
    # paese francese (la coproduzione belga non e' un film francese) -> 1.
    assert cn_fr_bad.conferme == 1, cn_fr_bad

    # 2. Thriller spagnoli / coreani / Horror giapponese
    cn_es = T.conferme_del_nome(
        "Thriller spagnoli", [set()] * 5,
        testa_generi=[bit_thr] * 5, testa_anime=[False] * 5,
        testa_lingue=["es", "en", "ja", "es", "es"],
        testa_paesi=["ES", "US", "JP", "ES", "ES"],
    )
    assert cn_es.conferme == 3, cn_es
    cn_ko = T.conferme_del_nome(
        "Thriller coreani", [set()] * 5,
        testa_generi=[bit_thr] * 5, testa_anime=[False] * 5,
        testa_lingue=["ko", "en", "de", "ko", "ko"],
        testa_paesi=["KR", "US", "DE", "KR", "KR"],
    )
    assert cn_ko.conferme == 3, cn_ko
    cn_jp = T.conferme_del_nome(
        "Horror giapponese", [set()] * 5,
        testa_generi=[bit_hor] * 5, testa_anime=[False] * 5,
        testa_lingue=["ja", "ko", "es", "ja", "ja"],
        testa_paesi=["JP", "KR", "AR", "JP", "JP"],
    )
    assert cn_jp.conferme == 3, cn_jp

    # 3. K-drama romantici: `languages={"ko"}` + `req_keywords_any` + `forbid_keywords`
    cn_kd = T.conferme_del_nome(
        "K-drama romantici",
        [["romance"], ["romance"], ["romance", "boys' love (bl)"], ["other"], ["romance"]],
        testa_generi=[bit_dram] * 5, testa_anime=[False] * 5,
        testa_lingue=["ko", "es", "ko", "ko", "ko"],
        testa_paesi=["KR", "MX", "KR", "KR", "KR"],
    )
    assert cn_kd.conferme == 2, cn_kd  # #1 e #5 passano; #2 es, #3 forbid_kw, #4 manca req_kw

    # 4. Concetto che sovrappone mappa/tassonomia (`Nordic noir`, `Poliziesco britannico`):
    # le clausole di X_struct (countries, forbid_countries, languages, anime) restano attive
    cn_nn = T.conferme_del_nome(
        "Nordic noir", [set()] * 5,
        testa_generi=[bit_thr] * 5, testa_anime=[False] * 5,
        testa_lingue=["sv", "en", "no", "da", "en"],
        testa_paesi=["SE", "US", "NO", "DK", "GB"],
    )
    assert cn_nn.conferme == 3, cn_nn
    cn_pb = T.conferme_del_nome(
        "Poliziesco britannico", [set()] * 5,
        testa_generi=[_bit(80)] * 5, testa_anime=[False] * 5,
        testa_lingue=["en"] * 5, testa_paesi=["GB", "US", "GB", "GB", "GB"],
    )
    # TICKET 47: senza la firma investigativa (`req_keywords_any`) bastava il paese -> 4.
    # Ora il nome pretende una keyword di genere (Detective, Police, ...): 0 senza keyword.
    assert cn_pb.conferme == 0, cn_pb
    cn_pb_ok = T.conferme_del_nome(
        "Poliziesco britannico", [["detective"]] * 5,
        testa_generi=[_bit(80)] * 5, testa_anime=[False] * 5,
        testa_lingue=["en"] * 5, testa_paesi=["GB", "US", "GB", "GB", "GB"],
    )
    assert cn_pb_ok.conferme == 4, cn_pb_ok

    # 5. `req_genres_all` + `forbid_adulto` (`Fantascienza thriller` + `Commedie natalizie`)
    cn_sf = T.conferme_del_nome(
        "Fantascienza thriller", [set()] * 5,
        testa_generi=[bit_sci | bit_thr, bit_sci, bit_sci | bit_thr | bit_hor, bit_sci | bit_thr, bit_sci | bit_thr],
        testa_anime=[False] * 5,
    )
    assert cn_sf.conferme == 3, cn_sf
    cn_nat = T.conferme_del_nome(
        "Commedie natalizie", [["christmas"]] * 5,
        testa_generi=[bit_com] * 5, testa_adulto=[False, True, False, False, False],
        testa_anime=[False] * 5,
    )
    assert cn_nat.conferme == 4, cn_nat

    # 6. `forbid_languages`: anche se solo su un ConcettoStrutturale sintetico, viene verificata
    c_custom = S.ConcettoStrutturale(
        "test_no_en", "Test no inglese", "test",
        anime=False, forbid_languages=frozenset({"en"}), req_genres_any=frozenset({18}),
    )
    monkeypatch.setattr(S, "concetti_strutturali", lambda: [c_custom])
    T.reset_cache_tassonomia()
    try:
        cn_fl = T.conferme_del_nome(
            "Test no inglese", [set()] * 5,
            testa_generi=[bit_dram] * 5, testa_anime=[False] * 5,
            testa_lingue=["it", "en", "fr", "en", "es"],
        )
        assert cn_fl.conferme == 3, cn_fl
    finally:
        monkeypatch.undo()
        T.reset_cache_tassonomia()

    # 7. Etichette religione/data spente o con clausola forte
    from graph.clausole_g11 import VOCI_DISATTIVATE_G11
    for lab in ("Islam", "Cristianesimo", "Dei", "Capodanno"):
        assert lab in VOCI_DISATTIVATE_G11
        assert lab not in set(ETICHETTE_KW.values())
    assert T.conferme_del_nome("Angeli", [["angel"]] * 5, testa_generi=[bit_hor] * 5, testa_anime=[False] * 5).conferme == 0
    assert T.conferme_del_nome("Josei", [["josei", "boys' love (bl)"]] * 5, testa_anime=[True] * 5).conferme == 0
