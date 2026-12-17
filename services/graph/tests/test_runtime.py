"""Test unitari veloci e offline per il runtime sparso V45 (services/graph/runtime).

VERIFICHE COPERTE:
- caricamento corretto dell'Engine (dimensione n=76.497, percorso esposto, artefatto fingerprint, nep esposto);
- stabilità dell'artefatto fingerprint tra due caricamenti e sensibilità alla potatura (pota);
- simmetria del supporto della matrice di transizione per pota=16 e pota=None (fixture asimmetrica);
- caricamento della transizione precalcolata (carica_transizione) con supporto simmetrico;
- regola 'dichiarare, non ingoiare':
  * peso non valido solleva ValueError (nessun fallback silenzioso);
  * plays o frazione non validi sollevano ValueError;
  * raccomanda senza grafo caricato solleva RuntimeError;
  * conteggio semi ed esclusi fuori canone registrato in Engine.ultimo_scarto;
- pesatura semi canonica tramite camminata.pesi_semi:
  * serie vista per intero (frazione=1.0 o plays=nep) supera una serie vista a metà (frazione=0.5);
  * film con 10 ri-visioni ha tetto a 3 (risultato identico a 3 ri-visioni);
  * peso numerico esplicito continua a sovrascrivere la formula;
  * frazione=1.0 equivale esattamente al passaggio di plays=nep;
- helper profilo freddo Engine.profilo_freddo(n_semi) basato sulla costante FREDDO_SOTTO (3);
- costante di default DEFAULT_CAP = 60 per il cap;
- raccomandazione da seme noto (Matrix, movie:603) con risultati coerenti;
- filtro medium ("movie", "series") che restituisce esclusivamente quel medium;
- applicazione di 'esclusi' prima del cap;
- determinismo (stessi semi producono due volte lo stesso output identico);
- sensibilità ai pesi (un seme con peso o tipo 'loved' batte un seme 'watched');
- casi limite (semi vuoti, cap <= 0, semi inesistenti);
- test a grafo intero escluso di default e attivabile con YACA_SLOW=1.
"""
from __future__ import annotations

import os
from pathlib import Path
import numpy as np
import pytest
import scipy.sparse as sp

from graph.runtime import Engine, DEFAULT_CAP
from graph import provenance as _PV
from conftest import richiedi_storia


@pytest.fixture(scope="module")
def engine():
    """Inizializza una sola volta l'Engine con pota=16 per l'intera sessione di test."""
    return Engine.carica(pota=16)


def test_engine_loads(engine):
    """Verifica che l'Engine esponga n, percorso, artefatto (fingerprint), nep e matrice sparsa."""
    assert engine.n == 76497
    assert engine.percorso is not None
    assert engine.percorso.endswith("v45-triangolo.npz")
    assert engine.artefatto is not None
    assert not engine.artefatto.endswith(".npz")
    assert engine.Tr is not None
    assert engine.Tr.shape == (76497, 76497)
    assert engine.Tr.nnz > 0
    assert engine.nep is not None
    assert len(engine.nep) == 76497


def test_transition_support_is_symmetric(engine, tmp_path):
    """Verifica che il supporto della matrice di transizione sia simmetrico sia per pota=16 sia per pota=None."""
    supp_16 = (engine.Tr != 0).astype(np.int8)
    diff_16 = supp_16 - supp_16.T
    diff_16.eliminate_zeros()
    assert diff_16.nnz == 0, f"Supporto Tr (pota=16) non simmetrico: {diff_16.nnz} asimmetrie"

    row = np.array([0, 1, 2, 3], dtype=np.int32)
    col = np.array([1, 2, 0, 4], dtype=np.int32)
    val = np.array([2.0, 3.0, 1.0, 5.0], dtype=np.float32)
    M_asym = sp.csr_matrix((val, (row, col)), shape=(5, 5))
    fixture_file = tmp_path / "asym_fixture.npz"
    _PV.scrivi(fixture_file, M_asym, step="test_fixture")

    eng_none = Engine.carica(path=fixture_file, pota=None)
    supp_none = (eng_none.Tr != 0).astype(np.int8)
    diff_none = supp_none - supp_none.T
    diff_none.eliminate_zeros()
    assert diff_none.nnz == 0, f"Supporto Tr (pota=None) non simmetrico: {diff_none.nnz} asimmetrie"


def test_fingerprint_stability_and_pota_sensitivity(tmp_path):
    """Verifica che Engine.artefatto sia stabile a parità di artefatto e cambi con pota."""
    row = np.array([0, 1, 2], dtype=np.int32)
    col = np.array([1, 2, 0], dtype=np.int32)
    val = np.array([1.0, 2.0, 3.0], dtype=np.float32)
    M = sp.csr_matrix((val, (row, col)), shape=(3, 3))
    fixture_path = tmp_path / "test_fp.npz"
    _PV.scrivi(fixture_path, M, step="fixture")

    e1 = Engine.carica(path=fixture_path, pota=1)
    e2 = Engine.carica(path=fixture_path, pota=1)
    e3 = Engine.carica(path=fixture_path, pota=2)
    e_none = Engine.carica(path=fixture_path, pota=None)

    assert e1.artefatto == e2.artefatto
    assert e1.artefatto != e3.artefatto
    assert e1.artefatto != e_none.artefatto


def test_carica_transizione_precomputed():
    """Verifica il caricamento rapido della transizione precalcolata (avvio a basso impatto di memoria)."""
    trans_path = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "v46-transizione"
        / "transizione-pota16.npz"
    )
    if not trans_path.is_file():
        pytest.skip("Artefatto transizione-pota16.npz non ancora generato")

    eng_trans = Engine.carica_transizione(trans_path, pota=16)
    assert eng_trans.n == 76497
    assert eng_trans.Tr.nnz > 0
    assert eng_trans.percorso == str(trans_path)
    assert eng_trans.artefatto is not None
    assert not eng_trans.artefatto.endswith(".npz")

    supp = (eng_trans.Tr != 0).astype(np.int8)
    diff = supp - supp.T
    diff.eliminate_zeros()
    assert diff.nnz == 0

    res = eng_trans.raccomanda([("movie:603", None, "loved")], cap=10)
    assert len(res) == 10
    top_keys = [r["key"] for r in res]
    assert "movie:604" in top_keys or "movie:605" in top_keys


def test_declare_dont_swallow_invalid_peso(engine):
    """Verifica che pesi, plays e frazioni non validi sollevino ValueError senza fallback silenziosi."""
    with pytest.raises(ValueError):
        engine.raccomanda([("movie:603", "invalido", "loved")])

    with pytest.raises(ValueError):
        engine.raccomanda([{"tmdbId": 603, "medium": "movie", "peso": -2.0}])

    with pytest.raises(ValueError):
        engine.raccomanda([("movie:603", float("nan"), "loved")])

    with pytest.raises(ValueError):
        engine.raccomanda([{"key": "movie:603", "plays": -1}])

    with pytest.raises(ValueError):
        engine.raccomanda([{"key": "tv:1396", "frazione": 1.5}])

    with pytest.raises(ValueError):
        engine.raccomanda([{"key": "tv:1396", "frazione": -0.1}])


def test_declare_dont_swallow_unloaded_engine():
    """Verifica che raccomanda() senza grafo caricato sollevi RuntimeError invece di tornare []."""
    unloaded = Engine()
    with pytest.raises(RuntimeError):
        unloaded.raccomanda([("movie:603", 1.0, "loved")])


def test_declare_dont_swallow_ultimo_scarto(engine):
    """Verifica che i titoli fuori canone vengano tracciati nel dizionario ultimo_scarto."""
    res = engine.raccomanda(
        semi=[
            ("movie:603", 1.0, "loved"),
            ("movie:999999999", 1.0, "loved"),
            ("tv:999999999", 1.0, "loved"),
        ],
        esclusi=["movie:888888888", 777777777],
        cap=10,
    )
    assert len(res) > 0
    assert engine.ultimo_scarto["semi_fuori_canone"] == 2
    assert engine.ultimo_scarto["esclusi_fuori_canone"] == 2


def test_fully_watched_series_outranks_half_watched(engine):
    """Verifica che una serie vista per intero (frazione=1.0) superi una serie vista a metà (frazione=0.5)."""
    # Usiamo Breaking Bad (tv:1396) e Mad Men (tv:1104)
    # Nel primo caso: Breaking Bad è a frazione=1.0 (peso base 3.0), Mad Men a frazione=0.5 (peso base 2.0)
    res_a = engine.raccomanda(
        [{"key": "tv:1396", "frazione": 1.0}, {"key": "tv:1104", "frazione": 0.5}],
        cap=60,
    )
    scores_a = {r["key"]: r["punteggio"] for r in res_a}
    assert scores_a["tv:1396"] > scores_a["tv:1104"]

    # Nel secondo caso invertito: Mad Men a frazione=1.0 (peso base 3.0), Breaking Bad a frazione=0.5 (peso base 2.0)
    res_b = engine.raccomanda(
        [{"key": "tv:1396", "frazione": 0.5}, {"key": "tv:1104", "frazione": 1.0}],
        cap=60,
    )
    scores_b = {r["key"]: r["punteggio"] for r in res_b}
    assert scores_b["tv:1104"] > scores_b["tv:1396"]


def test_film_plays_cap_at_three(engine):
    """Verifica che un film con 10 ri-visioni abbia tetto a 3 (PESO_FILM_MAX=3), equivalente a 3 ri-visioni."""
    seme_film = "movie:603"
    seme_compagno = "movie:550"

    res_3 = engine.raccomanda(
        [{"key": seme_film, "plays": 3}, {"key": seme_compagno, "plays": 1}],
        cap=20,
    )
    res_10 = engine.raccomanda(
        [{"key": seme_film, "plays": 10}, {"key": seme_compagno, "plays": 1}],
        cap=20,
    )
    res_1 = engine.raccomanda(
        [{"key": seme_film, "plays": 1}, {"key": seme_compagno, "plays": 1}],
        cap=20,
    )

    # Con cap a 3, 3 ri-visioni e 10 ri-visioni producono esattamente gli stessi punteggi
    assert res_3 == res_10
    # Invece con 1 sola ri-visione i punteggi differiscono
    assert res_3 != res_1


def test_explicit_numeric_peso_overrides_formula(engine):
    """Verifica che un peso numerico esplicito sovrascriva completamente il calcolo della formula."""
    seme_a = "movie:603"
    seme_b = "movie:550"

    # Con peso esplicito 10.0 (superiore al cap naturale di 3.0)
    res_explicit = engine.raccomanda(
        [{"key": seme_a, "peso": 10.0, "plays": 1}, {"key": seme_b, "plays": 1}],
        cap=20,
    )
    # Senza peso esplicito, con plays=1 (peso naturale = 1.0)
    res_formula = engine.raccomanda(
        [{"key": seme_a, "plays": 1}, {"key": seme_b, "plays": 1}],
        cap=20,
    )

    scores_explicit = {r["key"]: r["punteggio"] for r in res_explicit}
    scores_formula = {r["key"]: r["punteggio"] for r in res_formula}
    assert scores_explicit[seme_a] > scores_formula[seme_a]

    # Verifica backward compatibility con tupla (key, peso, tipo)
    res_tuple = engine.raccomanda([(seme_a, 10.0, None), (seme_b, 1.0, None)], cap=20)
    assert res_tuple == res_explicit


def test_frazione_one_equals_plays_nep(engine):
    """Verifica che per una serie frazione=1.0 sia esattamente equivalente a plays=nep."""
    bb_key = "tv:1396"
    nep_bb = engine.nep[engine.row_of[bb_key]]
    assert nep_bb > 1.0

    res_frazione = engine.raccomanda(
        [{"key": bb_key, "frazione": 1.0}, {"key": "movie:603", "plays": 1}],
        cap=30,
    )
    res_nep = engine.raccomanda(
        [{"key": bb_key, "plays": nep_bb}, {"key": "movie:603", "plays": 1}],
        cap=30,
    )

    assert res_frazione == res_nep


def test_series_unknown_nep_frazione_uses_declared_series_formula(engine):
    """Verifica che una serie con nep forzato a 1 e frazione=0.5 pesi esattamente 2.0 (1 + 2*0.5).

    Risolve la mappatura inventata: non deve usare fr * PESO_FILM_MAX (1.5), ma la formula
    dichiarata delle serie P.PESO_SERIE_BASE + P.PESO_SERIE_FASCIA * fr = 2.0.
    """
    from graph import parametri as P

    bb_key = "tv:1396"
    companion_key = "movie:603"

    # Test con nep forzato a 1.0 e frazione 0.5
    res_tested = engine.raccomanda(
        [{"key": bb_key, "nep": 1.0, "frazione": 0.5}, {"key": companion_key, "plays": 1}],
        cap=20,
    )
    # Benchmark con peso esplicito calcolato secondo la formula dichiarata (1 + 2*0.5 = 2.0)
    peso_atteso = P.PESO_SERIE_BASE + P.PESO_SERIE_FASCIA * 0.5  # 2.0
    res_expected_2_0 = engine.raccomanda(
        [{"key": bb_key, "peso": peso_atteso}, {"key": companion_key, "plays": 1}],
        cap=20,
    )
    # Vecchio valore inventato errato (0.5 * 3.0 = 1.5)
    res_old_1_5 = engine.raccomanda(
        [{"key": bb_key, "peso": 1.5}, {"key": companion_key, "plays": 1}],
        cap=20,
    )

    # Deve coincidere esattamente con il benchmark a 2.0
    assert res_tested == res_expected_2_0
    # E fallirebbe contro il vecchio 1.5
    assert res_tested != res_old_1_5
    scores_tested = {r["key"]: r["punteggio"] for r in res_tested}
    scores_old = {r["key"]: r["punteggio"] for r in res_old_1_5}
    assert scores_tested[bb_key] > scores_old[bb_key]


def test_profilo_freddo_helper(engine):
    """Verifica l'helper Engine.profilo_freddo basato sulla soglia dichiarata FREDDO_SOTTO (3)."""
    assert Engine.FREDDO_SOTTO == 3
    assert Engine.profilo_freddo(0) is True
    assert Engine.profilo_freddo(1) is True
    assert Engine.profilo_freddo(2) is True
    assert Engine.profilo_freddo(3) is False
    assert Engine.profilo_freddo(4) is False
    assert Engine.profilo_freddo(10) is False

    # Verificabile anche come metodo sull'istanza
    assert engine.profilo_freddo(2) is True
    assert engine.profilo_freddo(3) is False


def test_default_cap_constant(engine):
    """Verifica che DEFAULT_CAP sia 60 e che raccomanda() lo usi come default."""
    assert DEFAULT_CAP == 60
    semi = [("movie:603", None, "loved")]
    res = engine.raccomanda(semi)
    assert len(res) == DEFAULT_CAP


def test_known_seed_returns_results(engine):
    """Verifica che un seme noto (The Matrix, movie:603) produca raccomandazioni coerenti."""
    semi_tupla = [("movie:603", None, "loved")]
    res_tupla = engine.raccomanda(semi_tupla, cap=60)

    semi_dict = [{"tmdbId": 603, "medium": "movie", "tipo": "loved"}]
    res_dict = engine.raccomanda(semi_dict, cap=60)

    assert len(res_tupla) == 60
    assert res_tupla == res_dict

    for r in res_tupla:
        assert "key" in r
        assert "tmdbId" in r
        assert "medium" in r
        assert "punteggio" in r
        assert isinstance(r["tmdbId"], int)
        assert r["medium"] in ("movie", "series")
        assert isinstance(r["punteggio"], float)

    scores = [r["punteggio"] for r in res_tupla]
    assert scores == sorted(scores, reverse=True)

    top_keys = [r["key"] for r in res_tupla[:10]]
    assert "movie:604" in top_keys
    assert "movie:605" in top_keys


def test_medium_filter_returns_only_that_medium(engine):
    """Verifica che il filtro per medium restituisca solo il medium richiesto."""
    semi = [("movie:603", None, "loved")]

    res_movie = engine.raccomanda(semi, cap=20, medium="movie")
    assert len(res_movie) == 20
    assert all(r["medium"] == "movie" for r in res_movie)
    assert all(r["key"].startswith("movie:") for r in res_movie)

    res_series = engine.raccomanda(semi, cap=20, medium="series")
    assert len(res_series) == 20
    assert all(r["medium"] == "series" for r in res_series)
    assert all(r["key"].startswith("tv:") for r in res_series)

    with pytest.raises(ValueError):
        engine.raccomanda(semi, cap=10, medium="anime")


def test_esclusi_applied_before_cap(engine):
    """Verifica che gli esclusi vengano rimossi PRIMA del cap, consentendo ai titoli successivi di salire."""
    semi = [("movie:603", None, "loved")]
    base = engine.raccomanda(semi, cap=5)
    assert len(base) == 5

    primo_key = base[0]["key"]
    secondo_key = base[1]["key"]
    quinto_key = base[4]["key"]

    filtrati = engine.raccomanda(semi, cap=5, esclusi=[primo_key])
    assert len(filtrati) == 5
    assert primo_key not in [r["key"] for r in filtrati]

    assert filtrati[0]["key"] == secondo_key
    assert filtrati[3]["key"] == quinto_key
    assert filtrati[4]["key"] not in [r["key"] for r in base]

    filtrati_id = engine.raccomanda(semi, cap=5, esclusi=[base[0]["tmdbId"]])
    assert len(filtrati_id) == 5
    assert base[0]["tmdbId"] not in [r["tmdbId"] for r in filtrati_id]


def test_determinism(engine):
    """Verifica che identici semi producano esattamente gli stessi risultati."""
    semi = [("movie:603", 2.5, "loved"), ("tv:1396", 1.0, "liked")]
    r1 = engine.raccomanda(semi, cap=30)
    r2 = engine.raccomanda(semi, cap=30)

    assert r1 == r2
    assert [x["key"] for x in r1] == [x["key"] for x in r2]
    assert [x["punteggio"] for x in r1] == [x["punteggio"] for x in r2]


def test_heavier_seed_weight_behaves_sanely(engine):
    """Verifica che l'assegnazione di un peso maggiore a un seme ne aumenti l'influenza relativa."""
    seme_matrix = "movie:603"
    seme_bb = "tv:1396"

    res_matrix_heavy = engine.raccomanda(
        [(seme_matrix, 10.0, None), (seme_bb, 1.0, None)], cap=60
    )
    scores_a = {r["key"]: r["punteggio"] for r in res_matrix_heavy}

    res_bb_heavy = engine.raccomanda(
        [(seme_matrix, 1.0, None), (seme_bb, 10.0, None)], cap=60
    )
    scores_b = {r["key"]: r["punteggio"] for r in res_bb_heavy}

    assert scores_a[seme_matrix] > scores_a[seme_bb]
    assert scores_b[seme_bb] > scores_b[seme_matrix]

    res_tipo_matrix = engine.raccomanda(
        [(seme_matrix, None, "loved"), (seme_bb, None, "watched")], cap=60
    )
    res_tipo_bb = engine.raccomanda(
        [(seme_matrix, None, "watched"), (seme_bb, None, "loved")], cap=60
    )

    t_scores_a = {r["key"]: r["punteggio"] for r in res_tipo_matrix}
    t_scores_b = {r["key"]: r["punteggio"] for r in res_tipo_bb}

    ratio_matrix_loved = t_scores_a[seme_matrix] / t_scores_a[seme_bb]
    ratio_matrix_watched = t_scores_b[seme_matrix] / t_scores_b[seme_bb]
    assert ratio_matrix_loved > ratio_matrix_watched


def test_edge_cases(engine):
    """Verifica la robustezza sui casi limite."""
    assert engine.raccomanda([], cap=10) == []
    assert engine.raccomanda([("movie:603", None, "loved")], cap=0) == []
    assert engine.raccomanda([("movie:603", None, "loved")], cap=-5) == []
    assert engine.raccomanda([("movie:999999999", 1.0, "loved")], cap=10) == []


def test_sum_of_signals_seed_dict_combination(engine):
    """Verifica che un seme con signals=['watched', 'loved'] sommi i contributi (1.0 + 3.0 = 4.0)."""
    seme_matrix = "movie:603"
    seme_bb = "tv:1396"

    # Matrix con watched + loved -> peso 4.0; BB con solo loved -> peso 3.0
    res_multi = engine.raccomanda(
        [
            {"key": seme_matrix, "signals": ["watched", "loved"], "plays": 1},
            {"key": seme_bb, "signals": ["loved"]},
        ],
        cap=20,
    )
    scores = {r["key"]: r["punteggio"] for r in res_multi}
    # Matrix con peso 4.0 riceve punteggio proporzionalmente superiore a BB con peso 3.0
    assert scores[seme_matrix] > 0
    assert scores[seme_bb] > 0
    assert scores[seme_matrix] / scores[seme_bb] > (4.0 / 3.0) * 0.5


def test_sum_of_signals_cap_at_five(engine):
    """Verifica che la somma dei segnali sia limitata rigidamente a 5.0 (cap 5)."""
    seme = "movie:603"
    compagno = "movie:550"

    # plays=3 (peso 3.0) + loved (3.0) -> somma 6.0 -> capped a 5.0
    res_capped_6 = engine.raccomanda(
        [
            {"key": seme, "signals": ["watched", "loved"], "plays": 3},
            {"key": compagno, "peso": 1.0},
        ],
        cap=20,
    )
    # plays=3 (3.0) + loved (3.0) + liked (2.0) -> somma 8.0 -> capped a 5.0
    res_capped_8 = engine.raccomanda(
        [
            {"key": seme, "signals": ["watched", "loved", "liked"], "plays": 3},
            {"key": compagno, "peso": 1.0},
        ],
        cap=20,
    )
    # Con peso esplicito esattamente 5.0
    res_explicit_5 = engine.raccomanda(
        [
            {"key": seme, "peso": 5.0},
            {"key": compagno, "peso": 1.0},
        ],
        cap=20,
    )

    # Entrambi i casi con somma > 5.0 devono produrre lo stesso identico risultato di peso=5.0
    assert res_capped_6 == res_capped_8
    assert res_capped_6 == res_explicit_5


def test_sum_of_signals_duplicate_seeds_aggregated_and_capped(engine):
    """Verifica che più voci dello stesso seme vengano aggregate e cappate a 5.0."""
    seme = "movie:603"
    compagno = "movie:550"

    # Due voci per seme: watched (plays=3, peso 3.0) + loved (+2.0) -> somma 5.0
    res_dup_5 = engine.raccomanda(
        [
            {"key": seme, "tipo": "watched", "plays": 3},
            {"key": seme, "tipo": "loved"},
            {"key": compagno, "peso": 1.0},
        ],
        cap=20,
    )
    res_exp_5 = engine.raccomanda(
        [
            {"key": seme, "peso": 5.0},
            {"key": compagno, "peso": 1.0},
        ],
        cap=20,
    )
    assert res_dup_5 == res_exp_5

    # Tre voci per seme: watched (plays=3, base 3.0) + loved (+2.0) + liked (+1.0) -> min(5, 3+2+1) = 5.0
    res_dup_capped = engine.raccomanda(
        [
            {"key": seme, "tipo": "watched", "plays": 3},
            {"key": seme, "tipo": "loved"},
            {"key": seme, "tipo": "liked"},
            {"key": compagno, "peso": 1.0},
        ],
        cap=20,
    )
    assert res_dup_capped == res_exp_5


def test_library_signal_rules_table(engine):
    """Verifica la tabella canonica dei segnali e della libreria:
    - only in library, never watched -> 1
    - watched (any plays) -> base, library ignored even if present
    - liked -> 2, library ignored
    - loved -> 3, library ignored
    - loved + watched 3x -> min(5, base+2) = 5
    - loved + watched 3x + library -> 5 (library ignored)
    - both-in-library-and-in-history resolving to the history weight
    """
    seme = "movie:603"
    compagno = "movie:550"

    # Baseline con peso 1.0, 2.0, 3.0, 5.0 espliciti
    exp_1 = engine.raccomanda([{"key": seme, "peso": 1.0}, {"key": compagno, "peso": 1.0}], cap=10)
    exp_2 = engine.raccomanda([{"key": seme, "peso": 2.0}, {"key": compagno, "peso": 1.0}], cap=10)
    exp_3 = engine.raccomanda([{"key": seme, "peso": 3.0}, {"key": compagno, "peso": 1.0}], cap=10)
    exp_5 = engine.raccomanda([{"key": seme, "peso": 5.0}, {"key": compagno, "peso": 1.0}], cap=10)

    # 1. Only in library, never watched -> 1 (con watched=False o library_only=True)
    res_lib_flag = engine.raccomanda([{"key": seme, "tipo": "library", "watched": False}, {"key": compagno, "peso": 1.0}], cap=10)
    res_lib_marker = engine.raccomanda([{"key": seme, "library_only": True}, {"key": compagno, "peso": 1.0}], cap=10)
    res_lib_only = engine.raccomanda([{"key": seme, "signals": ["library"], "watched": False}, {"key": compagno, "peso": 1.0}], cap=10)
    assert res_lib_flag == exp_1
    assert res_lib_marker == exp_1
    assert res_lib_only == exp_1

    # 2. Watched (any plays) -> base, library ignored even if present
    res_w1 = engine.raccomanda([{"key": seme, "tipo": "watched", "plays": 1}, {"key": compagno, "peso": 1.0}], cap=10)
    res_w1_lib = engine.raccomanda([{"key": seme, "signals": ["watched", "library"], "plays": 1}, {"key": compagno, "peso": 1.0}], cap=10)
    assert res_w1 == exp_1
    assert res_w1_lib == exp_1

    res_w2 = engine.raccomanda([{"key": seme, "tipo": "watched", "plays": 2}, {"key": compagno, "peso": 1.0}], cap=10)
    res_w2_lib = engine.raccomanda([{"key": seme, "signals": ["watched", "library"], "plays": 2}, {"key": compagno, "peso": 1.0}], cap=10)
    assert res_w2 == exp_2
    assert res_w2_lib == exp_2

    res_w3 = engine.raccomanda([{"key": seme, "tipo": "watched", "plays": 3}, {"key": compagno, "peso": 1.0}], cap=10)
    res_w3_lib = engine.raccomanda([{"key": seme, "signals": ["watched", "library"], "plays": 3}, {"key": compagno, "peso": 1.0}], cap=10)
    assert res_w3 == exp_3
    assert res_w3_lib == exp_3

    # 3. Liked -> 2, library ignored
    res_liked = engine.raccomanda([{"key": seme, "tipo": "liked"}, {"key": compagno, "peso": 1.0}], cap=10)
    res_liked_lib = engine.raccomanda([{"key": seme, "signals": ["liked", "library"]}, {"key": compagno, "peso": 1.0}], cap=10)
    assert res_liked == exp_2
    assert res_liked_lib == exp_2

    # 4. Loved -> 3, library ignored
    res_loved = engine.raccomanda([{"key": seme, "tipo": "loved"}, {"key": compagno, "peso": 1.0}], cap=10)
    res_loved_lib = engine.raccomanda([{"key": seme, "signals": ["loved", "library"]}, {"key": compagno, "peso": 1.0}], cap=10)
    assert res_loved == exp_3
    assert res_loved_lib == exp_3

    # 5. Loved + watched 3x -> min(5, base+2) = 5
    res_loved_w3 = engine.raccomanda([{"key": seme, "signals": ["watched", "loved"], "plays": 3}, {"key": compagno, "peso": 1.0}], cap=10)
    assert res_loved_w3 == exp_5

    # 6. Loved + watched 3x + library -> 5 (library ignored)
    res_loved_w3_lib = engine.raccomanda([{"key": seme, "signals": ["watched", "loved", "library"], "plays": 3}, {"key": compagno, "peso": 1.0}], cap=10)
    assert res_loved_w3_lib == exp_5

    # 7. Both in library AND in history -> resolves to the history weight
    # Caso 7a: film in watchlist (watched=False) + visto 2 volte in cronologia -> peso 2.0 (storia), libreria ignorata
    res_both_hist_w2 = engine.raccomanda(
        [
            {"key": seme, "tipo": "library", "watched": False},
            {"key": seme, "tipo": "watched", "plays": 2},
            {"key": compagno, "peso": 1.0},
        ],
        cap=10,
    )
    assert res_both_hist_w2 == exp_2

    # Caso 7b: film in watchlist (watched=False) + visto 3 volte e loved in cronologia -> peso 5.0 (storia), libreria ignorata
    res_both_hist_loved = engine.raccomanda(
        [
            {"key": seme, "library_only": True},
            {"key": seme, "tipo": "watched", "plays": 3},
            {"key": seme, "tipo": "loved"},
            {"key": compagno, "peso": 1.0},
        ],
        cap=10,
    )
    assert res_both_hist_loved == exp_5


# ------------------------------------------------------------------------------
# FIX 1 & FIX 2: BATCHED PPR (raccomanda_multi) ED EARLY STOPPING
# ------------------------------------------------------------------------------
def test_raccomanda_multi_equivalenza_numerica_e_ordinamento(engine):
    """Verifica che raccomanda_multi produca risultati numericamente identici a raccomanda:
    - max |score_batch - score_single| <= 1e-10;
    - ordinamento identico dei candidati su 3 scaffali di un profilo reale.
    """
    from graph import canon as K
    from graph import interessi as I

    chiavi, _, plays, eta = richiedi_storia("warnok")
    semi = [{"key": str(k), "plays": float(pl), "eta_giorni": float(et)} for k, pl, et in zip(chiavi, plays, eta)]

    w_aff = I.carica_matrice_affinita()
    shs = I.scaffali(engine, semi, n=8, W_aff=w_aff)
    assert len(shs) >= 3

    test_shelves = [sh for sh in shs if sh.seeds_indices][:3]
    assert len(test_shelves) == 3
    semi_list = []
    medium_list = []
    for sh in test_shelves:
        s_shelf = [
            {"key": chiavi[i], "tipo": "watched", "plays": float(plays[i])}
            for i in sh.seeds_indices
        ]
        semi_list.append(s_shelf)
        medium_list.append(sh.medium)

    # 1. Chiamate singole per-scaffale
    single_results = []
    for s_shelf, med in zip(semi_list, medium_list):
        r_single = engine.raccomanda(s_shelf, cap=60, medium=med, tono=0.2, complessita=-0.1)
        single_results.append(r_single)

    # 2. Chiamata batched
    batch_results = engine.raccomanda_multi(
        semi_list,
        cap=60,
        medium=medium_list,
        tono=0.2,
        complessita=-0.1,
    )

    assert len(batch_results) == 3
    for j in range(3):
        s_res = single_results[j]
        b_res = batch_results[j]
        assert len(s_res) == len(b_res)

        s_keys = [x["key"] for x in s_res]
        b_keys = [x["key"] for x in b_res]
        assert s_keys == b_keys, f"Ordinamento chiavi disallineato sullo scaffale {j} ({test_shelves[j].nome})"

        s_scores = np.array([x["punteggio"] for x in s_res], dtype=np.float64)
        b_scores = np.array([x["punteggio"] for x in b_res], dtype=np.float64)
        max_d = np.max(np.abs(s_scores - b_scores))
        assert max_d <= 1e-10, f"Differenza di punteggio sullo scaffale {j}: {max_d} > 1e-10"


def test_raccomanda_multi_duplicati_e_filtri_per_colonna(engine):
    """Verifica che raccomanda_multi sommi correttamente i duplicati con np.add.at,
    gestisca medium ed esclusioni indipendenti per colonna.
    """
    seme_film = "movie:603"      # The Matrix
    seme_serie = "tv:1396"       # Breaking Bad

    # Query 1: duplicati dello stesso film con pesi diversi
    q1 = [
        {"key": seme_film, "peso": 1.5},
        {"key": seme_film, "peso": 2.5},
    ]
    # Query 2: serie con plays
    q2 = [
        {"key": seme_serie, "plays": 10.0, "tipo": "watched"},
    ]

    single_1 = engine.raccomanda(q1, cap=20, medium="movie")
    single_2 = engine.raccomanda(q2, cap=20, medium="series")

    batch = engine.raccomanda_multi(
        [q1, q2],
        cap=20,
        medium=["movie", "series"],
    )

    assert len(batch) == 2
    # Confronto query 1
    assert [x["key"] for x in batch[0]] == [x["key"] for x in single_1]
    d1 = np.max(np.abs(np.array([x["punteggio"] for x in batch[0]]) - np.array([x["punteggio"] for x in single_1])))
    assert d1 <= 1e-10

    # Confronto query 2
    assert [x["key"] for x in batch[1]] == [x["key"] for x in single_2]
    d2 = np.max(np.abs(np.array([x["punteggio"] for x in batch[1]]) - np.array([x["punteggio"] for x in single_2])))
    assert d2 <= 1e-10


def test_early_stopping_convergenza_tolleranza(engine):
    """Verifica che con la tolleranza dichiarata (parametri.PPR_TOL = 1e-5)
    il top-60 dei candidati coincida esattamente con l'iterazione fissa a 20 passi.
    """
    from graph import parametri as P

    chiavi = ["movie:603", "movie:550", "tv:1396"]  # Matrix, Fight Club, Breaking Bad
    semi = [{"key": k, "plays": 2.0} for k in chiavi]

    res_early = engine.raccomanda(semi, cap=60)

    # Esegui forzando 20 iterazioni senza early stopping (tol=0.0)
    from graph import camminata
    orig_ppr = camminata.ppr
    try:
        def ppr_20iters(Tr, seme, pesi=None, alpha=None, iters=None, normalizza=False, tol=None):
            return orig_ppr(Tr, seme, pesi=pesi, alpha=alpha, iters=P.ITER, normalizza=normalizza, tol=0.0)
        camminata.ppr = ppr_20iters
        res_fixed20 = engine.raccomanda(semi, cap=60)
    finally:
        camminata.ppr = orig_ppr

    assert [x["key"] for x in res_early] == [x["key"] for x in res_fixed20]


def test_raccomanda_multi_deduplicazione_semi_identici(engine):
    """Verifica che raccomanda_multi deduplichi internamente i vettori di restart
    quando query multiple condividono lo stesso set di semi (es. primario e controparte).
    """
    semi_base = [{"key": "movie:603", "plays": 2.0}, {"key": "tv:1396", "plays": 1.0}]

    # 4 query: 2 per semi_base (movie, series) e 2 per semi_altri (movie, series)
    semi_altri = [{"key": "movie:550", "plays": 3.0}]

    queries = [semi_base, semi_base, semi_altri, semi_altri]
    mediums = ["movie", "series", "movie", "series"]

    batch_res = engine.raccomanda_multi(queries, cap=20, medium=mediums)

    assert len(batch_res) == 4
    for j in range(4):
        single_res = engine.raccomanda(queries[j], cap=20, medium=mediums[j])
        assert [x["key"] for x in batch_res[j]] == [x["key"] for x in single_res]
        d = np.max(np.abs(np.array([x["punteggio"] for x in batch_res[j]]) - np.array([x["punteggio"] for x in single_res])))
        assert d <= 1e-10


def test_scaffali_singolo_batched_walk_zero_chiamate_singole(engine):
    """Verifica che durante scaffali() non venga eseguita nessuna chiamata singola
    a engine.raccomanda (tutto collassato nel singolo batched PPR).
    """
    from graph import canon as K
    from graph import interessi as I

    chiavi, _, plays, eta = richiedi_storia("warnok")
    semi = [{"key": str(k), "plays": float(pl), "eta_giorni": float(et)} for k, pl, et in zip(chiavi, plays, eta)]

    w_aff = I.carica_matrice_affinita()

    single_calls = [0]
    orig_raccomanda = engine.raccomanda

    def forbidden_raccomanda(*args, **kwargs):
        single_calls[0] += 1
        return orig_raccomanda(*args, **kwargs)

    engine.raccomanda = forbidden_raccomanda
    try:
        shs = I.scaffali(engine, semi, n=8, cap=60, W_aff=w_aff)
    finally:
        engine.raccomanda = orig_raccomanda

    assert single_calls[0] == 0, f"scaffali() ha effettuato {single_calls[0]} chiamate singole invece di 0!"
    # TICKET 48 (G13-2): il profilo sintetico perde la riga anime `Fantasy · Shōnen`
    # (l'etichetta demografica `Shōnen` e' spenta: non e' un genere) -> 3 righe, non 4.
    assert 3 <= len(shs) <= 16
    assert all(len(sh.titoli) > 0 for sh in shs)


@pytest.mark.skipif(
    os.environ.get("YACA_SLOW") != "1",
    reason="Il test a grafo intero (pota=None) richiede YACA_SLOW=1 (salta di default)",
)
def test_full_graph_slow():
    """Test opzionale di caricamento del grafo completo (74,4M archi simmetrici)."""
    full_engine = Engine.carica(pota=None)
    assert full_engine.n == 76497
    assert full_engine.Tr.nnz == 74409922
    res = full_engine.raccomanda([("movie:603", None, "loved")], cap=10)
    assert len(res) == 10
