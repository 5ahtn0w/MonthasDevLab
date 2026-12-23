# Banco: modelli di embedding piccoli contro `nomic-embed-text`

Direzione 4C+A dell'autore (22/12): «indice incrementale, e un modello più piccolo». L'incrementale
c'è già; questo banco risponde alla seconda metà: conviene cambiare il modello predefinito?

**Questo file è stato scritto e registrato prima di lanciare le misure.** I risultati stanno in
`RESULTS.md`, aggiunto dopo.

## Cosa si confronta

| Modello | Peso | Dimensione | Ruolo |
|---|---|---|---|
| `nomic-embed-text` | 274 MB | 768 | predefinito attuale |
| `all-minilm:22m` | 46 MB | 384 | candidato (contesto 256 token) |
| `granite-embedding:30m` | 63 MB | 384 | candidato |
| `snowflake-arctic-embed:33m` | 67 MB | 384 | candidato |

Tutti dal registro ufficiale di Ollama, licenza Apache-2.0, soli pesi.

## Come

- **Corpus**: il codice sorgente di questo progetto senza test e senza file statici, ridotto ai 32
  file che contengono una risposta più i file più piccoli come distrattori (`bench.py corpus`).
- **Percorso misurato**: quello del prodotto. Si indicizza con `monthasdevmind index` e si cerca con
  `monthasdevmind search --json`; cambia solo `knowledge.model`.
- **Domande**: le 30 di `questions.json`, 15 in inglese e 15 in italiano. La risposta giusta è un file.
- **Qualità**: sui primi 10 risultati, a livello di file: quante domande hanno il file giusto al
  primo posto (hit@1), nei primi cinque (hit@5), e la media del reciproco della posizione (MRR@10).
  Due modalità: `semantic` (solo il modello) e `hybrid` (quello che l'utente ottiene davvero).
- **Velocità**: chunk al secondo sugli stessi 64 chunk, tre giri a modelli alterni, così un momento
  di carico pesa su tutti allo stesso modo. Il tempo dell'indice intero è riportato ma non decide:
  la macchina di prova è condivisa e carica.
- **Controlli del metro**: (1) negativo: con le risposte ruotate di sette posizioni hit@5 deve
  scendere sotto 0,25, altrimenti il metro non misura nulla; (2) riferimento: la ricerca solo
  lessicale sulle stesse domande.

## Criterio di decisione (scritto prima)

Un candidato sostituisce `nomic-embed-text` come predefinito solo se valgono **tutte**:

1. in modalità `hybrid`: hit@5 non più basso di una domanda rispetto a nomic **e** MRR@10 ≥ 0,95 × nomic;
2. in modalità `semantic`: MRR@10 ≥ 0,90 × nomic;
3. velocità ≥ 2 × nomic nel campione a giri alterni;
4. indice costruito senza errori.

Se passano più candidati vince l'MRR ibrido più alto; a parità entro 0,02 il più veloce. Se non
passa nessuno, il predefinito resta e il banco lo dice.

Con 30 domande una domanda vale 3,3 punti: differenze di una domanda sono rumore.

## Limiti noti prima di cominciare

- Le domande le ha scritte chi conosce il codice, e il corpus è il progetto stesso: la qualità
  assoluta è ottimistica, il confronto fra modelli resta valido.
- Buona parte dei commenti del corpus è in italiano; i tre candidati sono addestrati sull'inglese.
- Nessun prefisso di ruolo (`search_query:`, `search_document:`): il prodotto oggi non li usa, e il
  banco misura il prodotto com'è.
- Una sola repository, un solo linguaggio (Python).
