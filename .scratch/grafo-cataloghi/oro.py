"""Quanto e' popolare l'ORO (il futuro dell'utente)? Il controllo che dice se il bias c'e' davvero."""
import sys, glob, os
import numpy as np
sys.path.insert(0, 'services')
from graph import canon as K, parametri as P

_, row_of, N, is_tv = K.titoli(); m = K.metadati()
VOT = np.asarray(m['VOT'], float)
fas = K.fasce(K.voti())
files = sorted(glob.glob('.cache/trakt/users/show-*.json'))
np.random.default_rng(20261208).shuffle(files)
utenti = []
for f in files:
    u = os.path.basename(f)[len('show-'):-len('.json')]
    _, righe, plays, _ = K.storia_trakt(u, ordine='cronologico')
    if len(righe) < int(P.BANCO_MIN_TITOLI): continue
    utenti.append((u, righe, plays))
    if len(utenti) >= 100: break

oro_all, oro_mv, oro_tv, semi_all = [], [], [], []
for u, righe, plays in utenti:
    t = int(len(righe) * float(P.TAGLIO_TEMPORALE))
    if t < 1 or len(righe) - t < 5: continue
    seme, oro = righe[:t], righe[t:]
    oro_all.append(fas[oro]); semi_all.append(fas[seme])
    oro_mv.append(fas[oro[~is_tv[oro]]]); oro_tv.append(fas[oro[is_tv[oro]]])
def mix(x, nome):
    x = np.concatenate(x)
    print('%-22s testa %5.1f%%  mezzo %5.1f%%  coda %5.1f%%   (n=%d)'
          % (nome, 100*(x==0).mean(), 100*(x==1).mean(), 100*(x==2).mean(), len(x)))
print('composizione per fascia (testa = top 5% per voti; nel canone: testa 5%, mezzo 20%, coda 75%)\n')
mix(semi_all, 'semi (passato)')
mix(oro_all, 'oro (futuro)')
mix(oro_mv, 'oro film')
mix(oro_tv, 'oro serie')
