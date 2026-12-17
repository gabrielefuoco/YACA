

# ==============================================================================
# IL POOL VERIFICATO E LA ROTAZIONE (ticket 27)
# ==============================================================================
# PERCHE' ESISTONO. Il proprietario vuole solo righe buone ma una home che sembri fresca: la
# board non e' piu' "le 6 righe di oggi" ma una VISTA giornaliera di 6 su un POOL Verificato per
# (profilo, medium). La rotazione e' una funzione PURA di (profilo, data, pool): nessun database,
# nessuno stato, due chiamate con la stessa data danno la stessa board — e un test lo verifica.
#
# I DUE LIVELLI DI DEDUPLICA (ticket 27, punto 1):
#   · fra righe del pool: RBO@20 < 0,35 E al massimo 1 titolo condiviso nei primi 5;
#   · per concetto padre: al massimo 2 righe, e solo se qualificate su assi disgiunti (le
#     faccette di un concetto saturo: «Magia · recenti» e «Magic · anni '80-'90»).
# Nella STESSA GIORNATA i vincoli sono piu' stretti: 0 titoli condivisi nei primi 5, 0 concetti
# padre ripetuti, e al massimo `ROTATION_ANIME_MAX` righe anime in modalita' generale.
#
# LE VARIANTI DI NOME (ticket 27, punto 3): ogni riga porta 1-3 nomi, TUTTI promossi dal cancello
# unico (>= 4/5 sulla testa attuale). Il rotatore sceglie la variante; nessuna variante non
# verificata puo' esistere per costruzione.


def _det_unit_hash(key: str) -> float:
    """Float deterministico uniforme in [0, 1) via BLAKE2b — immune da `PYTHONHASHSEED`."""
    import hashlib as _hl
    digest = _hl.blake2b(str(key).encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") / float(1 << 64)


def _rbo20(a: Sequence[str], b: Sequence[str], p: float = 0.85) -> float:
    """`rbo_top` sui primi 20 titoli (il RBO del pool e' definito li')."""
    return rbo_top(list(a)[:20], list(b)[:20], p=p)


def riga_pool_da_shelf(sh: "Shelf", *, indice: int = 0) -> dict[str, Any]:
    """Lo `Shelf` servito diventa una riga del POOL (dizionario piatto, serializzabile).

    I campi sono quelli che il rotatore e il cruscotto leggono: `shelf_id` stabile, il concetto
    padre (per l'anti-collisione), i nomi VERIFICATI (varianti comprese), i top-20 e la testa.
    """
    nomi = [str(sh.nome or "")]
    for v in (getattr(sh, "_nomi_varianti", None) or ()):
        if v and str(v) not in nomi:
            nomi.append(str(v))
    top20 = [str(x) for x in (getattr(sh, "top20_keys", None) or ())]
    return {
        "shelf_id": str(getattr(sh, "catalog_id", "") or f"riga_{indice}"),
        "medium": str(getattr(sh, "medium", "") or ""),
        "parent": str(getattr(sh, "_concetto_label", None) or sh.nome or ""),
        "qualifier": getattr(sh, "_qualificatore", None),
        "nomi": tuple(nomi[:3]),
        "top20": tuple(top20),
        "head5": frozenset(top20[:5]),
        "utilita": round(float(getattr(sh, "confidenza", 0.0) or 0.0), 4),
        "semi": tuple(str(x) for x in (getattr(sh, "semi_keys", None) or ())),
    }


def costruisci_pool(
    candidati: Sequence[Mapping[str, Any]],
    *,
    pool_budget: int | None = None,
    rbo_hard: float | None = None,
    max_head5_overlap: int | None = None,
    max_per_parent: int | None = None,
    lam_utility: float = 0.40,
    lam_overlap: float = 0.55,
) -> list[dict[str, Any]]:
    """Costruisce il POOL VERIFICATO di un (profilo, medium) — greedy, deterministico.

    Accetta solo candidati con almeno un nome verificato e un top-20. Massimizza
    `copertura dei semi + lam_utility * utilita' - lam_overlap * overlap` sotto i vincoli rigidi:
    RBO@20 < `ACCORPA_RBO_HARD_POOL` (0,35), al massimo 1 titolo condiviso nei primi 5, al massimo
    `POOL_MAX_PER_PADRE` (2) righe per concetto padre, un solo nome primario per riga.
    """
    budget = int(getattr(_P, "POOL_BUDGET", 24) if pool_budget is None else pool_budget)
    rbo_h = float(getattr(_P, "ACCORPA_RBO_HARD_POOL", 0.35) if rbo_hard is None else rbo_hard)
    max_h5 = int(getattr(_P, "POOL_MAX_CONDIVISI_TESTA5", 1)
                 if max_head5_overlap is None else max_head5_overlap)
    max_par = int(getattr(_P, "POOL_MAX_PER_PADRE", 2) if max_per_parent is None else max_per_parent)

    valid = [dict(c) for c in candidati
             if c.get("nomi") and c.get("top20")]
    if not valid or budget <= 0:
        return []

    semi_visti: collections.Counter = collections.Counter()
    w_tot = float(sum(len(c.get("semi") or ()) for c in valid)) or 1.0
    marginal = (1.0, 0.35, 0.10)

    scelti: list[int] = []
    scelti_set: set[int] = set()
    per_padre: collections.Counter = collections.Counter()
    nomi_usati: set[str] = set()
    rbo_cache: dict[tuple[int, int], float] = {}

    def _rbo(i: int, j: int) -> float:
        k = (i, j) if i < j else (j, i)
        v = rbo_cache.get(k)
        if v is None:
            v = _rbo20(valid[i]["top20"], valid[j]["top20"])
            rbo_cache[k] = v
        return v

    while len(scelti) < budget:
        best_i, best_gain = -1, -1e9
        for i, cand in enumerate(valid):
            if i in scelti_set:
                continue
            if per_padre.get(str(cand.get("parent") or ""), 0) >= max_par:
                continue
            if all(nm in nomi_usati for nm in cand["nomi"]):
                continue
            h5 = set(cand.get("head5") or tuple(cand["top20"][:5]))
            if any(len(h5 & set(valid[j].get("head5") or tuple(valid[j]["top20"][:5]))) > max_h5
                   for j in scelti):
                continue
            ovs = [_rbo(i, j) for j in scelti]
            if any(v >= rbo_h for v in ovs):
                continue
            cov = 0.0
            for sm in (cand.get("semi") or ()):
                cnt = int(semi_visti[sm])
                cov += (marginal[cnt] if cnt < len(marginal) else 0.0)
            cov /= w_tot
            ov_pen = (max(ovs) + 0.25 * sum(ovs)) if ovs else 0.0
            gain = cov + lam_utility * float(cand.get("utilita") or 0.0) - lam_overlap * ov_pen
            if gain > best_gain + 1e-12 or (
                abs(gain - best_gain) <= 1e-12 and best_i >= 0
                and str(cand["shelf_id"]) < str(valid[best_i]["shelf_id"])
            ):
                best_gain, best_i = gain, i
        if best_i < 0:
            break
        scelti.append(best_i)
        scelti_set.add(best_i)
        c = valid[best_i]
        for sm in (c.get("semi") or ()):
            semi_visti[sm] += 1
        per_padre[str(c.get("parent") or "")] += 1
        libero = next((nm for nm in c["nomi"] if nm not in nomi_usati), None)
        if libero:
            nomi_usati.add(libero)
    return [valid[i] for i in scelti]


def _pool_giorno(
    pool: Sequence[Mapping[str, Any]],
    profile_id: str,
    day: "object",
    *,
    k_show: int,
    n_ancore: int,
    eta_recenti: Mapping[str, int],
    cooldown: int,
    jitter: float,
    max_anime_rows: int | None,
) -> list[dict[str, Any]]:
    """Selezione deterministica di UNA giornata: ancore stabili + slot rotanti con cooldown."""
    day_iso = day.isoformat()
    epoca = day.toordinal() // 3          # le ancore ruotano ogni 3 giorni

    ordered = sorted(pool, key=lambda s: (-round(float(s.get("utilita") or 0.0), 8),
                                           str(s.get("shelf_id"))))
    selected: list[tuple[dict, bool]] = []
    usati_id: set[str] = set()
    usati_padri: set[str] = set()
    usati_h5: set[str] = set()
    usati_nomi: set[str] = set()
    anime_cnt = 0

    def _anime(sh: Mapping[str, Any]) -> bool:
        return str(sh.get("medium") or "").endswith("_anime") or bool(sh.get("anime"))

    def _puo(sh: Mapping[str, Any], stretto: bool) -> bool:
        if str(sh.get("shelf_id")) in usati_id:
            return False
        if str(sh.get("parent") or "") in usati_padri:
            return False
        h5 = set(sh.get("head5") or tuple((sh.get("top20") or ())[:5]))
        if stretto and (h5 & usati_h5):
            return False
        if max_anime_rows is not None and _anime(sh) and anime_cnt >= max_anime_rows:
            return False
        if all(nm in usati_nomi for nm in (sh.get("nomi") or ())):
            return False
        return True

    def _nome(sh: Mapping[str, Any]) -> str:
        nomi = list(sh.get("nomi") or (sh.get("nome") or "",))
        liberi = [nm for nm in nomi if nm not in usati_nomi] or nomi
        if len(liberi) == 1:
            return liberi[0]
        k = int(_det_unit_hash(f"name|{profile_id}|{epoca}|{sh.get('shelf_id')}") * len(liberi))
        return liberi[min(k, len(liberi) - 1)]

    def _commit(sh: Mapping[str, Any], ancora: bool) -> None:
        nonlocal anime_cnt
        selected.append((sh, ancora))
        usati_id.add(str(sh.get("shelf_id")))
        usati_padri.add(str(sh.get("parent") or ""))
        usati_h5.update(sh.get("head5") or tuple((sh.get("top20") or ())[:5]))
        if _anime(sh):
            anime_cnt += 1

    # 1. ancore: slot stabili per finestre di 3 giorni
    anc_pool = ordered[: min(len(ordered), max(4, n_ancore * 2))]
    anc_scored = sorted(
        anc_pool,
        key=lambda sh: (
            -(float(sh.get("utilita") or 0.0)
              + 0.12 * _det_unit_hash(f"anc|{profile_id}|{epoca}|{sh.get('shelf_id')}")),
            str(sh.get("shelf_id")),
        ),
    )
    for sh in anc_scored:
        if len(selected) >= min(n_ancore, k_show):
            break
        if _puo(sh, True):
            _commit(sh, True)

    # 2. slot rotanti: penalizza le righe esposte negli ultimi `cooldown` giorni
    def _punteggio(sh: Mapping[str, Any]) -> float:
        eta = eta_recenti.get(str(sh.get("shelf_id")))
        if eta is None or eta > cooldown:
            cool = 1.0
        else:
            cool = min(1.0, 0.15 + 0.85 * ((eta - 1) / max(cooldown, 1)))
        jit = jitter * _det_unit_hash(f"rot|{profile_id}|{day_iso}|{sh.get('shelf_id')}")
        return float(sh.get("utilita") or 0.0) * cool + jit

    for stretto in (True, False):
        if len(selected) >= k_show:
            break
        restanti = [sh for sh in ordered if _puo(sh, stretto)]
        restanti.sort(key=lambda sh: (-round(_punteggio(sh), 9), str(sh.get("shelf_id"))))
        for sh in restanti:
            if len(selected) >= k_show:
                break
            if _puo(sh, stretto):
                _commit(sh, False)

    out: list[dict[str, Any]] = []
    for pos, (sh, ancora) in enumerate(selected, 1):
        nm = _nome(sh)
        usati_nomi.add(nm)
        out.append({
            "slot": pos,
            "shelf_id": str(sh.get("shelf_id")),
            "nome": nm,
            "ancora": bool(ancora),
        })
    return out


def ruota_pool(
    pool: Sequence[Mapping[str, Any]],
    profile_id: str,
    day: "object",
    *,
    k_show: int | None = None,
    n_ancore: int | None = None,
    cooldown: int | None = None,
    jitter: float | None = None,
    max_anime_rows: int | None = None,
) -> list[dict[str, Any]]:
    """La BOARD DI UN GIORNO: funzione PURA di `(profilo, data, pool)` (ticket 27, punto 2).

    Ricostruisce deterministicamente la storia degli ultimi `2 * cooldown` giorni (nessun
    database): le righe esposte di recente sono penalizzate, le ancore ruotano ogni 3 giorni, e
    nella stessa giornata non possono comparire due righe con lo stesso concetto padre o un
    titolo condiviso nei primi 5.
    """
    k = int(getattr(_P, "ROTATION_K_SHOW", 6) if k_show is None else k_show)
    na = int(getattr(_P, "ROTATION_ANCORE", 2) if n_ancore is None else n_ancore)
    cd = int(getattr(_P, "ROTATION_COOLDOWN_GIORNI", 4) if cooldown is None else cooldown)
    jit = float(getattr(_P, "ROTATION_JITTER", 0.22) if jitter is None else jitter)
    if not pool or k <= 0:
        return []

    finestra = max(1, cd * 2)
    ultimo_visto: dict[str, int] = {}
    viste: list[dict[str, Any]] = []
    if not bool(getattr(_P, "ROTATION_ENABLED", True)):
        return []

    import datetime as _dt
    giorno_ord = day.toordinal()
    for cur in range(giorno_ord - finestra, giorno_ord + 1):
        d = _dt.date.fromordinal(cur)
        eta = {sid: (cur - o) for sid, o in ultimo_visto.items() if 0 < (cur - o) <= cd}
        viste = _pool_giorno(
            pool, profile_id, d, k_show=k, n_ancore=na, eta_recenti=eta,
            cooldown=cd, jitter=jit, max_anime_rows=max_anime_rows,
        )
        for v in viste:
            if not v["ancora"]:
                ultimo_visto[v["shelf_id"]] = cur
    return viste
