        # ==========================================================================================
        # I CONCETTI DEL PROFILO (ticket 26): i semi si PROIETTANO sui concetti, non si partizionano
        # ==========================================================================================
        # PERCHE' ESISTE. Il Correlation Clustering e' una PARTIZIONE DISGIUNTA: un seme alimenta un
        # solo cluster, e 62 semi producono 6-9 cluster. Il tetto di 9 righe sul profilo vero non
        # era il budget, era la partizione. Qui, per ogni CONCETTO (keyword con etichetta in mappa,
        # non di formato, che passa il gate del lift nel SUO strato) che copre >= 2 semi del profilo
        # (o 1 seme loved/liked con lift >= 6) e ha un bacino nel canone >= `CONCETTO_BACINO_MIN`
        # titoli, nasce un candidato (concetto, semi, strato). Lo stesso seme puo' alimentare due
        # concetti ortogonali: la PPR PROIETTATA sul concetto (dopo la camminata) garantisce che le
        # due righe escano disgiunte. Faccette per i concetti saturi (>= `FACCETTE_SEMI_MIN` semi,
        # bacino >= `FACCETTE_BACINO_MIN`): epoca e tono, qualificatori STRUTTURALI (ANNO, asse
        # tono), mai keyword di ambientazione.
        #
        # LO YIELD ESTIMATOR (prima di pagare la PPR): retention a un passo sui vicini top-100
        # (`sum w_sj * 1[j nel concetto] / sum w_sj`, media pesata sui semi), bacino nel canone,
        # Jaccard fra i semi dei candidati. Stima le righe attese e le scrive in `diagnostica`.
        if bool(_param("CONCETTI_RIGHE", True)) and _Xriordino is not None:
            try:
                from graph.tassonomia import (
                    QUALIFICATORI as _QUAL_C,
                    lift_eff_del_nome as _lift_eff,
                    stato_qualificatore as _stato_q,
                )
                from graph.tassonomia import _idf_keywords as _idf_kw_c
                _kwC = _kw_riordino[0]
                _XC = _Xriordino
                _n_seed = len(righe_arr)
                _c_indptr, _c_indices = _XC.indptr, _XC.indices
                _idfC = _idf_kw_c(_XC)
                _med_seme = ["series" if str(chiavi[i]).startswith("tv:") else "movie"
                             for i in range(_n_seed)]
                _an_seme = [bool(anime_flags[int(righe_arr[i])])
                            if anime_flags is not None else False for i in range(_n_seed)]
                _strato_seme = [strato_di(_med_seme[i], 1.0 if _an_seme[i] else 0.0)
                                for i in range(_n_seed)]

                # 1. i concetti portati dai semi: (strato, colonna keyword) -> posizioni dei semi
                _gruppi_c: dict[tuple[str, int], list[int]] = {}
                for _i in range(_n_seed):
                    _r = int(righe_arr[_i])
                    for _c in _c_indices[_c_indptr[_r]:_c_indptr[_r + 1]].tolist():
                        _gruppi_c.setdefault((_strato_seme[_i], int(_c)), []).append(_i)

                # 2. bacino nel canone per medium (una volta per chiamata, cache di processo)
                _CONC = globals().setdefault("_CONCETTI_CPU_CACHE", {})
                def _conta_canone(med: str) -> np.ndarray:
                    _k = (id(_XC), med)
                    _got = _CONC.get(_k)
                    if _got is not None:
                        return _got
                    _tv = getattr(engine, "is_tv", None)
                    if _tv is None or len(_tv) != _XC.shape[0]:
                        _rows_m = np.arange(_XC.shape[0])
                    elif med == "series":
                        _rows_m = np.flatnonzero(np.asarray(_tv, dtype=bool))
                    else:
                        _rows_m = np.flatnonzero(~np.asarray(_tv, dtype=bool))
                    _arr = np.asarray((_XC[_rows_m] > 0).sum(axis=0)).ravel().astype(np.int32)
                    _CONC[_k] = _arr
                    return _arr

                # 3. retention a un passo (vicini top-100) per seme, calcolata una volta
                _Wc = W_aff if W_aff is not None else carica_matrice_affinita()
                _nbr_tot = np.ones(_n_seed, dtype=np.float64)
                _nbr_col: list[dict[int, float]] = []
                for _i in range(_n_seed):
                    _r = int(righe_arr[_i])
                    _lo, _hi = _Wc.indptr[_r], _Wc.indptr[_r + 1]
                    _vals = _Wc.data[_lo:_hi]
                    _tot = float(_vals.sum())
                    _nbr_tot[_i] = _tot if _tot > 1e-12 else 1.0
                    _d: dict[int, float] = {}
                    for _nb, _wv in zip(_Wc.indices[_lo:_hi].tolist(), _vals.tolist()):
                        _l2, _h2 = _c_indptr[_nb], _c_indptr[_nb + 1]
                        for _cc in _c_indices[_l2:_h2].tolist():
                            _d[int(_cc)] = _d.get(int(_cc), 0.0) + float(_wv)
                    _nbr_col.append(_d)

                def _retention(members: Sequence[int], col: int) -> float:
                    _num = _den = 0.0
                    for _m in members:
                        _w = float(seed_weights[_m])
                        _num += _w * (_nbr_col[_m].get(col, 0.0) / _nbr_tot[_m])
                        _den += _w
                    return (_num / _den) if _den > 1e-12 else 0.0

                def _pass_prob(ret: float, canon_n: int, n_m: int) -> float:
                    """Stima sigmoidea della probabilita' di superare il cancello con PPR proiettata."""
                    if canon_n < 25 or ret < 0.02:
                        return 0.0
                    _z = (ret - float(_param("MASSA_PPR_MIN", 0.08))) / 0.06
                    _pr = 1.0 / (1.0 + float(np.exp(-float(np.clip(_z, -8.0, 8.0)))))
                    _ps = min(1.0, (canon_n - 10) / 50.0)
                    _psd = 0.72 if n_m == 1 else min(1.0, 0.80 + 0.05 * n_m)
                    return float(np.clip(_pr * _ps * _psd, 0.0, 0.98))

                _bacino_min = int(_param("CONCETTO_BACINO_MIN", 25))
                _fac_semi = int(_param("FACCETTE_SEMI_MIN", 5))
                _fac_bac = int(_param("FACCETTE_BACINO_MIN", 120))
                _seme_solo_lift = float(_param("CONCETTO_SEME_SOLO_LIFT", 6.0))
                _max_bp = int(_param("BLUEPRINT_MAX", 64))
                _anno_arr = years
                _tono_arr = getattr(engine, "tono", None)
                _bps: list[dict[str, Any]] = []
                for (_st, _c), _memb in sorted(_gruppi_c.items()):
                    if medium is not None:
                        _med_att = "series" if str(medium) in ("series", "tv") else "movie"
                        if not _st.startswith(_med_att):
                            continue
                    if not (0 <= _c < len(_kwC)):
                        continue
                    _kw = str(_kwC[_c])
                    _lab = ETICHETTE_KW.get(_kw)
                    if not _lab or _kw in ROLE_FORMATO:
                        continue
                    if not nome_ammesso_dal_lift(str(_lab), stratum=_st):
                        continue
                    _med_i = "series" if _st.startswith("series") else "movie"
                    _n_can = int(_conta_canone(_med_i)[_c])
                    if _n_can < _bacino_min:
                        continue
                    _memb_u = sorted(set(_memb))
                    if len(_memb_u) == 1:
                        _i0 = _memb_u[0]
                        if _tipo_forte(spec_validi[_i0]) is None:
                            continue
                        if (_lift_eff(str(_lab), _st) or 0.0) < _seme_solo_lift:
                            continue
                    _ret = _retention(_memb_u, _c)
                    _p = _pass_prob(_ret, _n_can, len(_memb_u))
                    if _p < 0.15:
                        continue
                    _wsum = float(sum(float(seed_weights[_m]) for _m in _memb_u))
                    _bps.append({
                        "id": f"{_st}:{_lab}", "stratum": _st, "med": _med_i, "col": _c,
                        "kw": _kw, "label": str(_lab), "members": _memb_u, "qual": None,
                        "ret": _ret, "p": _p, "w": _wsum,
                    })
                    # LE FACCETTE (ticket 26, punto 3): un concetto SATURO si specializza su un
                    # qualificatore strutturale disgiunto e verificabile (epoca o tono).
                    if len(_memb_u) >= _fac_semi and _n_can >= _fac_bac:
                        for _q in _QUAL_C:
                            _sub = []
                            for _m in _memb_u:
                                _rr = int(righe_arr[_m])
                                _a_v = int(_anno_arr[_rr]) if _anno_arr is not None else 0
                                _t_v = (float(_tono_arr[_rr])
                                        if _tono_arr is not None and _rr < len(_tono_arr)
                                        else None)
                                if _stato_q(_q, _a_v, _t_v) == 1:
                                    _sub.append(_m)
                            if len(_sub) < 2 or len(_sub) >= len(_memb_u) - 1:
                                continue
                            _sret = _retention(_sub, _c) * 0.75
                            _sp = _pass_prob(_sret, max(_n_can // 3, 1), len(_sub)) * 0.85
                            if _sp < 0.25:
                                continue
                            _bps.append({
                                "id": f"{_st}:{_lab}:{_q.qual_id}", "stratum": _st, "med": _med_i,
                                "col": _c, "kw": _kw, "label": str(_lab), "members": _sub,
                                "qual": _q, "ret": _sret, "p": _sp,
                                "w": float(sum(float(seed_weights[_m]) for _m in _sub)),
                            })

                # 4. ordine deterministico + taglio al budget PPR
                _bps.sort(key=lambda b: (
                    -round(b["p"] * math.log1p(b["w"]), 8), -b["ret"], b["id"]))
                _bps = _bps[:_max_bp]

                # 5. yield estimator post-deduplica (Jaccard fra i semi; una faccetta non colloca
                #    col padre perche' ha assi disgiunti)
                _exp_raw = 0.0
                _exp_distinct = 0.0
                for _bi, _bp in enumerate(_bps):
                    _exp_raw += _bp["p"]
                    _load = 0.0
                    _si = set(_bp["members"])
                    for _bj, _bo in enumerate(_bps):
                        if _bi == _bj or _bo["stratum"] != _bp["stratum"]:
                            continue
                        _sj = set(_bo["members"])
                        _inter = len(_si & _sj)
                        if _inter == 0:
                            continue
                        _jacc = _inter / float(len(_si | _sj))
                        if _jacc > 0.55:
                            if _bp["label"] == _bo["label"] and _bp["qual"] != _bo["qual"]:
                                continue
                            _load += _bo["p"] * _jacc
                    _exp_distinct += _bp["p"] / (1.0 + _load)
                _concetti_stima = {
                    "blueprint": len(_bps),
                    "attese_grezze": round(_exp_raw, 2),
                    "attese_distinte": round(_exp_distinct, 2),
                }

                # 6. i candidati diventano Shelf: stessi campi di una riga di cluster, piu' il
                #    concetto e il qualificatore che la nomina e la guardia useranno.
                _cat_visti = {str(sh.catalog_id) for sh in eligible_cands}
                _nuovi_c: list[Shelf] = []
                for _bp in _bps:
                    _memb = list(_bp["members"])
                    _med_i = _bp["med"]
                    _rep_c: list[dict[str, Any]] = []
                    _mem_c: list[dict[str, Any]] = []
                    _cat_id = None
                    for _m in _memb:
                        _r_s = int(righe_arr[_m])
                        _k_s = str(chiavi[_m])
                        _t_id = int(_k_s.split(":")[1]) if ":" in _k_s else int(_r_s)
                        _tit_s = str(titles[_r_s]) if titles is not None else _k_s
                        _eta_v = float(eta_arr[_m])
                        _voce = {
                            "tmdbId": _t_id, "medium": _med_i, "titolo": _tit_s,
                            "anno": int(years[_r_s]) if years is not None else 0,
                        }
                        _mem_c.append(_voce)
                        _rep_c.append({
                            **_voce, "plays": float(plays_arr[_m]),
                            **({"eta_giorni": _eta_v} if not math.isnan(_eta_v) else {}),
                        })
                        if _cat_id is None and f"yaca_{_t_id}_{_med_i}" not in _cat_visti:
                            _cat_id = f"yaca_{_t_id}_{_med_i}"
                    if _cat_id is None:
                        continue
                    _cat_visti.add(_cat_id)
                    _sh_c = Shelf(
                        catalog_id=_cat_id,
                        nome="", nome_fonte="perche_hai_visto", confidenza=0.0, medium=_med_i,
                        semi_rappresentativi=_rep_c[:3], semi_membri=_mem_c,
                        size=len(_memb),
                        min_eta=min((float(eta_arr[_m]) for _m in _memb
                                     if not math.isnan(float(eta_arr[_m]))), default=float("inf")),
                        matched_entry=None, seeds_indices=list(_memb),
                    )
                    _sh_c.anime = _calcola_anime(_sh_c)
                    _sh_c._concetto_col = int(_bp["col"])
                    _sh_c._concetto_kw = str(_bp["kw"])
                    _sh_c._concetto_label = str(_bp["label"])
                    _sh_c._qualificatore = (_bp["qual"].label if _bp["qual"] is not None else None)
                    _sh_c._blueprint_id = str(_bp["id"])
                    _sh_c._ppr_retention_est = float(_bp["ret"])
                    _sh_c.weighted_support = float(_bp["w"])
                    _sh_c.consistenza = 0.0
                    if len(_memb) >= 2:
                        _sub_s = S[np.ix_(_memb, _memb)]
                        _iu = np.triu_indices(len(_memb), k=1)
                        _sh_c.consistenza = round(float(np.mean(_sub_s[_iu])), 4)
                    _sh_c.tema = ((str(_bp["kw"]), len(_memb), int(_bp["col"]),
                                   float(_idfC[int(_bp["col"])])),)
                    _nuovi_c.append(_sh_c)
                if _nuovi_c:
                    eligible_cands = eligible_cands + _nuovi_c
                    _debug_cluster("concetti-candidati", blueprint=_concetti_stima.get("blueprint"),
                                   attese=_concetti_stima.get("attese_distinte"),
                                   righe=len(_nuovi_c))
            except Exception as _e:  # degradazione dichiarata: senza concetti restano i cluster
                _debug_cluster("concetti-errore", messaggio=str(_e)[:110])

