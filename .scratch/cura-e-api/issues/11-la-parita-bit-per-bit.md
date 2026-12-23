Status: open
Type: task
Blocked by: 10

# 11 — La parità bit-per-bit di `/scaffali`

## Perché

Il motore è stato tarato in venti giri (`tema_prima_giro2..23`, impronta, fixture di parità).
Aggiungere un ingresso nuovo significa toccare `esegui_scaffali` (`services/graph/servizio.py`) e
`interessi.scaffali` (8.668 righe): il rischio è che, estraendo la funzione pura del clustering,
cambi l'ordine dei rami o dei float, e le righe di oggi diventino altre. Il requisito «tutti i
test esistenti restano verdi» qui vale alla lettera.

## Cosa deve uscire

- La funzione pura del clustering **estratta** da `esegui_scaffali`, riusata da `/scaffali` e dal
  nuovo ingresso: nessuna copia.
- Test di parità: stessi ingressi di oggi ⇒ `/scaffali` identico **bit-per-bit** (confronto
  profondo del JSON).
- I test esistenti del motore restano verdi, compresi quelli di latenza (<1,5 s) e di memoria
  (<400 MB di RSS): il nuovo ingresso non deve allungare il giro senza gruppi.
- Un test per il caso con gruppi dichiarati: la riga nasce verificata, senza titoli in due righe.

## Cosa NON deve uscire

- Cambiamenti di taratura, soglie, pesi o nomi: non è questo il ticket.

## Come si verifica

`pytest services/graph/tests` verde; la fixture di parità confrontata prima/dopo; il JSON di
`/scaffali` su un profilo di prova è identico byte per byte.
