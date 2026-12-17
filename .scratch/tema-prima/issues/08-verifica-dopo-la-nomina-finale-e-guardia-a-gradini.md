Status: open
Type: task
Blocked-by: 07

# 08 — La verifica dopo la nomina finale; la guardia a gradini con un pavimento

## Perché

Due bloccanti della review:

1. **La guardia gira prima della nomina finale** (`interessi.py` ~3678-3722 contro `~4013-4047`). La nomina finale, con `nomi_gia_usati`, può ripiegare su `perche_hai_visto` una riga già ammessa: sul banco è la riga «Altri come Il bambino nella valigia» di `33_random`. La promessa «una riga esce solo se la testa conferma il nome» non è garantita.
2. **La guardia svuota il profilo**: scarta e nessuno riempie il budget. 13 profili su 40 sotto le 12 righe (minimo 4), le coppie profilo/medium con meno di 6 righe passano da 8 a 24 su 77. L'app mostra 6+6: sono schermate buche.

## Cosa fare

**(a) Verifica dopo la nomina.** Spostare il controllo «`nome_fonte ∈ FONTI_NOMINATE` **e** tema principale in ≥ `RIGA_TESTA_MIN` dei primi `RIGA_TESTA_N` titoli» **dopo** l'ultima chiamata ad `assegna_etichetta_cluster`. Una riga di ≥ 2 semi che alla fine ha `nome_fonte == "perche_hai_visto"` **non viene servita** (i suoi semi tornano nel pool delle mini-righe solo se `loved`/`liked`).

**(b) Gradini, non veto.** Se dopo la verifica le righe nominate sono meno di `RIGHE_PAVIMENTO` (default 12 tra film e serie; per medium `min(6, …)` come oggi), si riammettono le scartate in ordine di conferme decrescenti: prima quelle con 2 su 5, poi 1 su 5. Escono con il nome del tema, che è comunque un tema dei semi. Il ripescaggio riempie **fino al pavimento**, non fino a `n`: meglio una riga debole che un buco, peggio un profilo pieno di righe deboli.

**(c) Le mini-righe** restano fuori dal pavimento (sono il paracadute dei semi forti, max `MINIRIGHE_MAX`).

## Accettazione

- Banco: profili sotto le 12 righe servite: **0 su 40**; coppie profilo/medium con meno di 6 righe nominate + mini: **≤ 8 su 77** (il numero di prima).
- Righe di ≥ 2 semi servite con `nome_fonte == perche_hai_visto`: **0**.
- Il profilo reale mantiene ≥ 12 righe servite e ≥ 10 nominate.
- Nuovi test: `test_la_guardia_non_svuota_il_profilo` (profilo sintetico che senza ripescaggio darebbe 4 righe → asserisce ≥ 12), `test_nessuna_riga_di_cluster_servita_senza_nome`.
- Tempi: media per chiamata ≤ 2,5 s sul banco.

## File

`services/graph/interessi.py` (`scaffali`: guardia, nomina finale, ripescaggio), `parametri.py` (`RIGHE_PAVIMENTO`).
