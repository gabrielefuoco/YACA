Status: open
Type: task

# 23 — I semi orfani entrano in una riga (Léon → Neo-noir)

## Perché (misurato sul profilo vero, giro 4)

Le righe sono più vere ma **più strette**: i semi coperti sono **10 su 21** nei film e **25 su 41**
nelle serie. Cioè **11 film e 16 serie non finiscono in nessuna riga**.

Caso simbolo: **Léon** è `library`, porta `neo-noir` (etichetta che esiste, lift 6,49x), ma non è una
«riga a un seme» — è un seme isolato dentro un profilo da 21. La regola del ticket 17 nomina una riga
fatta di **un solo seme**; qui il seme non ha riga affatto. E la mini-riga lo esclude perché
`library` non è un segnale forte e la quota (3) è già spesa.

## Cosa fare

1. **Estendere la regola del concetto del seme** a qualunque seme **orfano** (non coperto da nessuna
   riga), non solo ai profili a un seme: il seme può generare una riga se il suo concetto è
   **confermato ≥3/5** nei primi 5 titoli della sua camminata e il concetto non è un formato.
   Vale anche per `library`, ma con un tetto: al massimo `ORFANI_RIGHE_MAX` (2) righe da seme orfano
   per profilo, e solo se il concetto passa il gate del lift (ticket 22).
2. **Misurare la copertura**: aggiungere al dump e all'audit `semi_coperti / semi_totali` per profilo e
   per medium (oggi non c'è e non si vede).
3. **Non allargare il minestrone**: la riga da seme orfano è una riga come le altre e passa tutte le
   verifiche (nome confermato in testa, lift, 32 caratteri). Se non passa, il seme resta fuori e lo si
   dichiara — non si inventa un nome.

## Accettazione

- Profilo vero: **Léon → «Neo-noir»** (confermato ≥3/5); semi coperti nei film da 10 a **≥ 14** su 21;
  righe nominate totali da 10 a **≥ 12**; nessuna riga nuova con nome non confermato.
- Banco: righe servite ≤ 760 (l'aumento è contenuto), `HeadPrecision@5` **≥ 92,1%**, righe con nome
  <3/5 **≤ 39** (non deve peggiorare).
- `test_un_seme_orfano_library_puo_avere_una_riga_nominata`,
  `test_un_orfano_senza_concetto_confermato_resta_fuori`, e la copertura dei semi nel dump.
- Il report riporta: copertura prima/dopo per i 40 profili (media e minimo), non solo il profilo vero.

## File

`services/graph/interessi.py` (`scaffali`: generazione righe da orfani), `parametri.py`
(`ORFANI_RIGHE_MAX`), `.scratch/tema-prima/misura.py` (copertura semi nel dump).
