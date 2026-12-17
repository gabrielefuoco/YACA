"""_prova_soglia_g13b.py — misura l'ALTERNATIVA di soglia (bacino bassa 800) senza toccare i default.

    py -3 .scratch/tema-prima/_prova_soglia_g13b.py --tag g13b_alt800
"""
import sys

sys.path.insert(0, "services")
import graph.parametri as P  # noqa: E402

P.STRUTT_BACINO_SOGLIA_BASSA = 800     # alternativa proposta: 500 -> 800
sys.argv = [sys.argv[0]] + sys.argv[1:]
sys.path.insert(0, ".scratch/tema-prima")
import misura  # noqa: E402

raise SystemExit(misura.main())
