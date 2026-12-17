Status: open
Type: task
Blocked-by: 26

# 27 — Pool, rotazione deterministica, viste dichiarate, cruscotto

## Perché

Il proprietario vuole **solo righe buone** ma **≥10-15 righe decenti** su un profilo da 200 semi, e un
pool da cui **ruotare** (6+6 al giorno, con nomi/ordine che cambiano per far sembrare la home fresca).
Oggi non c'è né pool né rotazione, e le due cose che tenevano su la home erano bugie: le 45 righe
ripescate (`RIGHE_PAVIMENTO`) e le mini-righe «Perché hai amato X» (24-31% delle righe, mai buone).

## Cosa fare

1. **Pool verificato** (per profilo e medium): le righe con nome ≥4/5; deduplica a **due livelli** —
   RBO@20 < 0,35 fra righe del pool **e** al massimo 1 titolo condiviso nei primi 5; massimo 2 righe
   per concetto padre, e solo se qualificate su assi disgiunti. Target **18-24 righe per medium**;
   se il pool è più corto, si dichiara (niente riempimento).
2. **Rotazione deterministica** `data + profilo`: slot 1-2 «ancora» (ruotano lenti: una fissa, una
   semi-fissa a 3 giorni), slot 3-6 giornalieri con cooldown (`qualità × f(distanza dall'ultima
   esposizione) + jitter deterministico` da hash del profilo+data+riga). Vincoli **nella stessa
   giornata**: 0 titoli condivisi nei primi 5, 0 concetti padre ripetuti, max 2 righe `Anime · ` in
   modalità generale.
3. **Nomi che cambiano solo se restano veri**: ogni riga porta 1-3 **varianti di nome tutte verificate
   ≥4/5** sulla testa attuale; il rotatore sceglie la variante. Nessuna variante non verificata.
4. **Viste dichiarate** (2-3 per medium, non concettuali ma vere per costruzione): *Perle nascoste per
   te* (`VOT` basso + `VAVE ≥ 7,2`), *Uscite recenti per te* (`ANNO ≥ 2025`), *I classici del tuo
   gusto* (`ANNO ≤ 1999` + `VAVE ≥ 7,5`). Entrano **solo** quando il pool concettuale è < 12, e il
   loro nome dichiara il predicato (predicato oggettivo ⇒ mai SBAGLIATA, al massimo VAGA).
5. **Spegnere**: `RIGHE_PAVIMENTO` (ripescaggi) e le mini-righe per i profili con ≥40 semi. Restano
   solo per i profili freddi (< 10 semi) come paracadute dichiarato.
6. **Cruscotto** (script, < 30 s sui 40 profili): `P_eff` = `Σ 1/(1+Σ RBO)`, passaggio stretto a 4/5,
   copertura dei semi, freschezza a 7 giorni (nuove righe/giorno ≥ 50%, collisioni nei primi 5 nella
   stessa giornata = 0, righe-frase = 0 su profili ≥ 40 semi).
7. **Cache e Stremio**: il client tiene in cache il manifest; il backend deve tenere risolvibile
   **l'intero pool** per ≥ 7 giorni (non solo le 6+6 di oggi), o un manifest di ieri mostra righe
   vuote. Va scritto e verificato dove si serve il manifest.

## Accettazione

- Simulazione di 7 giorni sui 40 profili: **0** collisioni nei primi 5 nella stessa giornata; **≥ 50%**
  di righe nuove al giorno rispetto al giorno prima; **0** righe-frase e **0** ripescaggi su profili
  ≥ 40 semi.
- `P_eff ≥ 10` per profilo (mediana), pool ≥ 12 sul profilo vero (≥ 5 per medium).
- Le viste dichiarate: nessuna riga giudicata SBAGLIATA in cieco (al massimo VAGA), e compaiono solo
  dove il pool è corto (verifica: nei profili con pool ≥ 12 non ci sono).
- Profilo vero: ≥ 12 righe nel pool, ≥ 6 nominate sulla board del giorno, tutte ≥ 4/5.
- `test_la_rotazione_non_ripete_titoli_nei_primi5`, `test_la_variante_di_nome_e_sempre_verificata`,
  `test_il_pool_e_stabile_a_parita_di_semi_e_data` (stesso input → stesso output).
- Il cruscotto produce un file leggibile e i 4 numeri sono nel report.

## File

`services/graph/interessi.py` (pool), `services/graph/servizio.py` (rotazione al serving),
`src/catalog/registry.js` + `src/stremio/shelvesResolver.js` (pool risolvibile, manifest),
`.scratch/tema-prima/cruscotto.py` (nuovo), `parametri.py`.
