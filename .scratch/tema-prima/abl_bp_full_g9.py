"""Ablazione BLUEPRINT_MAX {16,24,32} sul banco intero (40x2), con righe/Purity@12/tempo."""
import json
import sys

sys.path.insert(0, "services")
sys.path.insert(0, ".scratch/tema-prima")

import numpy as np
import graph.parametri as P
import misura
import audit

for bpmax in (16, 24, 32):
    P.BLUEPRINT_MAX = bpmax
    tag = f"g9bp{bpmax}"
    path = misura.scarica(tag)
    rows = json.load(open(path, encoding="utf-8"))
    m = misura.analizza(path)
    m7 = audit.metriche_giro7(rows)
    ms = [r["ms"] for r in rows]
    print(json.dumps({
        "BLUEPRINT_MAX": bpmax,
        "righe": m["righe"],
        "righe_nominate": m["nominate"],
        "media_ms_per_riga": round(float(np.mean(ms)), 1),
        "mediana_ms_per_riga": round(float(np.median(ms)), 1),
        "purity_12_media_pct": m7["purity_12_media_pct"],
        "purity_12_min_pct": m7["purity_12_min_pct"],
        "tail_leak_righe": m7["tail_leak_righe"],
        "overlap12_oltre2": m7["overlap12_oltre2"],
        "overlap12_coppie": m7["overlap12_coppie"],
        "pool_mediana": m7["pool_mediana_per_profilo"],
        "p_eff_mediana": m7["p_eff_mediana_profilo"],
    }, ensure_ascii=False), flush=True)
