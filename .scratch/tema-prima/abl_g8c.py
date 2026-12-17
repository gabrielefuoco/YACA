import sys, json
sys.path.insert(0,"services")
import graph.parametri as P
from graph.servizio import get_engine_v45
from graph.interessi import scaffali
eng=get_engine_v45()
files=["05_congruo","22_random","31_random","06_congruo","27_random","35_random"]
prof=[json.load(open(f".scratch/profili_sintetici/profilo_{x}.json",encoding="utf-8")) for x in files]
for label,flags in [("tutto",{}),("no-broad",{"BROAD_NON_NUDO":False})]:
    P.CANCELLO_FINALE_ATTIVO=True; P.LUNGHEZZA_OTTIMA_ATTIVA=True; P.BROAD_NON_NUDO=True; P.PROFILE_LIFT_ATTIVO=True
    for k,v in flags.items(): setattr(P,k,v)
    print("=== ",label)
    for f,p in zip(files,prof):
        for med in ("movie","series"):
            shs=scaffali(engine=eng, semi=p["semi"], medium=med, n=16, cap=100)
            print(f"  {f[:8]:8s} {med:7s}", [s.nome for s in shs])
