Status: open
Type: task

# 17 — Righe a un seme: nome dal concetto del seme

## Perché

`tema_riga` richiede `need = max(2, ceil(n/2))`: con un seme il tema è l'insieme vuoto, il naming salta
tema **e** arricchimento, resta il fallback. Regressione misurata contro `HEAD`:

| scenario | prima | adesso |
|---|---|---|
| 1 seme serie (`watched` = Dragon Ball DAIMA) | «Anime shōnen» | «Altri come Dragon Ball DAIMA» |
| 1 seme film (`watched` = Gremlins) | «Horror soprannaturale» | «Altri come Gremlins» |

E sul profilo reale uccide **Neo-noir**: `neo-noir` è in mappa, ma lo porta solo *Léon*.

## Cosa fare

Per una riga a **un** seme:

1. concetti candidati = keyword del seme che hanno un'etichetta (mappa) o una voce di tassonomia
   applicabile, **ordinate per specificità** (idf, e non formato);
2. il concetto è valido solo se è **confermato dai primi 5 titoli serviti** dal seme (≥ 3/5, con la
   verifica ternaria del ticket 20: i titoli senza metadati sono UNKNOWN, non FALSE);
3. se nessuno passa, la riga resta una mini-riga (fallback), come oggi.

## Accettazione

- `Léon` (1 seme) → una riga nominata **Neo-noir** (o un altro concetto confermato ≥3/5), non «Perché
  hai visto Léon».
- `Gremlins` (1 seme) → nome di concetto, non «Altri come Gremlins».
- Sul banco: righe a 1 seme con nome-frase quando esiste un concetto confermato: **0**.
- Le mini-righe **non aumentano** (≤ 4,3 per profilo): se il nome non è valido si resta mini-riga.
- `test_una_riga_a_un_seme_puo_avere_un_nome`, `test_un_seme_senza_concetto_confermato_resta_mini`.

## File

`services/graph/interessi.py` (`tema_riga` con `min_seed_hits=1` per i singoli, `scaffali`),
`tassonomia.py`.
