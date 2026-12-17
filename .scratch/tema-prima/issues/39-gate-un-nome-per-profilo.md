Status: open
Type: task

# 39 — G10-2: un nome canonico / una famiglia per profilo (intra + cross-medium)

## Perché

I valutatori vedono ancora **doppioni di nome** nello stesso profilo (3 righe Natale, 5 LGBT, due
«Anime romantici») mentre il nostro `overlap@12 > 2` misura 0: sono righe con **contenuti diversi
e nomi uguali/quasi uguali**. Cause:
(a) **cross-medium** — 7 nomi compaiono sia in film sia in serie nello stesso profilo (verificato
sul dump `g8e`: `Anime romantici`, `Commedia romantica` ×4, `Anime shōnen`, `Liceo giapponese`),
perché film e serie girano in chiamate separate e non si passano i nomi;
(b) **keyword sorelle** (`lgbt`/`gay`/`lesbian`/`queer`, `natale`/`commedie natalizie`) sono padri
diversi;
(c) **collisione tra fonti** («Anime romantici» da tassonomia vs «Anime · Romantico» da tema).
Inoltre `largo_nudo` non è applicato in `nomina_cluster_calibrato`: un nome largo ancora nudo esce
dal ramo tassonomia («Sitcom»).

## Cosa fare

1. **`chiave_nome_canonica(nome)`** (normalizza: minuscole, rimuove «Anime ·», «· anni …», sinonimi,
   parole funzione) e **`famiglia_semantica(nome, padre)`**: due righe con la stessa chiave o la
   stessa famiglia non possono stare nello stesso profilo.
2. Gate intra-medium (max 1 per famiglia per medium) **e** cross-medium (0 stessa chiave su film e
   serie; max 2 per famiglia nel profilo).
3. **`largo_nudo` anche in `nomina_cluster_calibrato`** (il buco del ramo tassonomia).
4. Codice di riferimento: `risp2.txt` §4.3 (`gate_nomi_profilo`) — adattare, non incollare.

## Accettazione

- 0 nomi duplicati (chiave canonica) nello stesso profilo, film+serie compresi.
- 0 famiglie con >2 righe nello stesso profilo.
- 0 nomi larghi nudi dal ramo tassonomia.
- `test_un_nome_per_profilo_cross_medium`, `test_una_famiglia_semantica_per_profilo`.

## File

`services/graph/interessi.py`, `tassonomia.py`, `parametri.py`.
