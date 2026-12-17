import sys, json
sys.path.insert(0,"services")
import graph.parametri as P
from graph.servizio import get_engine_v45
from graph.interessi import scaffali
eng=get_engine_v45()
files=[".scratch/profili_sintetici/profilo_01_congruo.json",".scratch/profili_sintetici/profilo_11_misto.json",
       ".scratch/profili_sintetici/profilo_21_random.json",".scratch/profili_sintetici/profilo_23_random.json"]
prof=[json.load(open(f,encoding="utf-8")) for f in files]
combos=[("tutto",{}),
        ("no-cancello",{"CANCELLO_FINALE_ATTIVO":False}),
        ("no-Lstar",{"LUNGHEZZA_OTTIMA_ATTIVA":False}),
        ("no-broad",{"BROAD_NON_NUDO":False}),
        ("no-lift",{"PROFILE_LIFT_ATTIVO":False}),
        ("solo31",{"CANCELLO_FINALE_ATTIVO":False,"LUNGHEZZA_OTTIMA_ATTIVA":False,"BROAD_NON_NUDO":False}),
       ]
for label,flags in combos:
    P.CANCELLO_FINALE_ATTIVO=True; P.LUNGHEZZA_OTTIMA_ATTIVA=True; P.BROAD_NON_NUDO=True; P.PROFILE_LIFT_ATTIVO=True
    for k,v in flags.items(): setattr(P,k,v)
    tot=0
    for p in prof:
        for med in ("movie","series"):
            tot+=len(scaffali(engine=eng, semi=p["semi"], medium=med, n=16, cap=100))
    print(f"{label:16s} {tot}", flush=True)
