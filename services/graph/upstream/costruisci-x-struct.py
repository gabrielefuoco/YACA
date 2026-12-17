"""costruisci-x-struct.py — costruisce `services/graph/data/x-struct.npz` (ticket 40).

    py -3 services/graph/upstream/costruisci-x-struct.py

Rigenerabile byte per byte: stessa tassonomia + stessi sidecar -> stesso sha256.
"""
from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from graph import strutturali as S  # noqa: E402


def main() -> int:
    man = S.salva_matrice_strutturale()
    print(json.dumps(man, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
