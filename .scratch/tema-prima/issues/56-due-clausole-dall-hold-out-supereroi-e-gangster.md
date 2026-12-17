Status: done
Type: task

# 56 — Le due clausole emerse dall'hold-out: supereroi fuori da «Fantascienza e avventura», action fuori da «Film di gangster»

## Perché

Sul hold-out (81 profili Trakt reali, 1.709 righe, g13b = 64,6% B / 33,4% V / 2,05% S) le due
sbagliate più frequenti erano:
- **«Fantascienza e avventura» 7 su 35**: «è Supereroi con un altro nome» (Avengers, Black Panther,
  Transformers): il genere (878,12) prende quasi tutto l'MCU;
- **«Film di gangster» 3 su 35**: «è action: John Wick, The Batman, Kill Bill, The Fast and the
  Furious, Death Wish» (giustizieri da un uomo solo, supereroi).

## Cosa è stato fatto (g13c = g13b + queste due sole clausole)

In `services/graph/strutturali.py`:
- `scifi_avventura.forbid_keywords = {superhero, based on comic, superhero team, marvel cinematic
  universe (mcu), dc extended universe (dceu), masked vigilante, comic book}`;
- `gangster.forbid_keywords = {based on comic, superhero, superhero team, masked vigilante,
  vigilante, one man army, comic book, marvel cinematic universe (mcu), dc extended universe
  (dceu)}`.

Nient'altro: niente blacklist, niente split lgbtq, niente concetti nuovi, niente ordinamento
unificato (quelli sono sul ramo `tentativi/g16-17`, bocciato).

## Numeri

- Banco (40 sintetici, cieco): **74,4% B / 23,4% V / 2,19% S** su 593 righe (g13b: 71,4 / 26,9 /
  1,7 su 591). Appaiato, sui 24 profili parsabili: 16 migliorati / 1 peggiorato, mediana +7,7.
  Le due righe bersaglio: *Fantascienza e avventura* 4 → 7 righe, 0 S (prima 1 S); *Film di
  gangster* 5 righe, tutte B.
- Hold-out (solo metriche oggettive, senza giudici): *Fantascienza e avventura* 34 → 52 righe,
  *Film di gangster* 27 → 19, *Supereroi* 66 → 72; righe 1709 → 1708.
- Gate: 0 violazioni indipendenti, 0 FALSE su 18.884 titoli serviti, 20/20 sbagliate g12 chiuse,
  Purity@12 100%, audit `min_unione_4su5` 100%, suite 303 P + 1 F preesistente + 5 skip.

## Nota

Le 13 SBAGLIATE del banco (vs 10 di g13b) sono rumore di giudice (Monarchie ×3, Dramma coreano ·
cupi, Magia e stregoneria in P17-24, dove g13b aveva 1 S) più le solite singole; lo z è ~0,6.
