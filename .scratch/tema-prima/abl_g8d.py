import sys, json
sys.path.insert(0,"services")
import graph.parametri as P
from graph.servizio import get_engine_v45
from graph.interessi import scaffali
import graph.interessi as I
eng=get_engine_v45()
files=["05_congruo","22_random","31_random","06_congruo","27_random","35_random"]
prof=[json.load(open(f".scratch/profili_sintetici/profilo_{x}.json",encoding="utf-8")) for x in files]
def tot():
    return sum(len(scaffali(engine=eng, semi=p["semi"], medium=med, n=16, cap=100))
               for p in prof for med in ("movie","series"))
def calib_broad(kw, st):
    """blueprint gate with the calibrated spec threshold, same as largo_nudo."""
    return I.concetto_broad(kw, st) and I.T.largo_nudo(kw, st) if hasattr(I,'T') else None
import graph.tassonomia as T
orig=I.concetto_broad
def gate_calibrato(kw, st):
    if not orig(kw, st): return False
    d=T.broad_specific().get(str(st)) or {}
    v=d.get(str(kw)) or {}
    try: return float(v.get("spec")) < P.BROAD_SPEC_SOGLIA
    except (TypeError, ValueError): return True
print("baseline config (tutto)      ", tot(), flush=True)
P.PROFILE_LIFT_ATTIVO=False
print("no-lift                      ", tot(), flush=True)
I.concetto_broad=gate_calibrato
print("no-lift + blueprint calibrato", tot(), flush=True)
P.BROAD_NON_NUDO=False
print("no-lift + no-broad(tutto off)", tot(), flush=True)
