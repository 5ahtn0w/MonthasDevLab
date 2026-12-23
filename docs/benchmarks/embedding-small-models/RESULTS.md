# Risultati del banco (23/12/2026)

Criterio e domande: `README.md`, registrati nel commit `1ee7011` prima di ogni misura.

**Verdetto: nessun candidato passa il criterio. `nomic-embed-text` resta il modello predefinito.**

## I numeri

Corpus: 70 file, 1924 chunk. 30 domande. Ollama 0.20.2 su CPU, 2 thread per richiesta.

| Modello | Ibrida: nei primi 5 | Ibrida: MRR | Solo semantica: MRR | Velocità (chunk/s) | Indice senza errori |
|---|---|---|---|---|---|
| `nomic-embed-text` (attuale) | 27 su 30 | 0,725 | 0,615 | 2,31 | sì |
| `granite-embedding:30m` | 27 su 30 | 0,719 | 0,660 | 1,50 | sì |
| `snowflake-arctic-embed:33m` | 25 su 30 | 0,674 | 0,335 | 3,38 | sì |
| `all-minilm:22m` | 8 su 30 | 0,240 | 0,217 | 7,04 | **no**: 42 file su 70 |
| solo ricerca per parole | 24 su 30 | 0,626 | n/d | n/d | n/d |

Soglie ricavate dal criterio: ibrida nei primi 5 ≥ 26, MRR ibrida ≥ 0,689, MRR semantica ≥ 0,554,
velocità ≥ 4,62 chunk/s.

## Perché ognuno cade

| Candidato | Qualità ibrida | Qualità semantica | Velocità ≥ 2× | Senza errori | Esito |
|---|---|---|---|---|---|
| `granite-embedding:30m` | passa | passa | **no** (0,65×) | passa | resta fuori |
| `snowflake-arctic-embed:33m` | **no** | **no** | **no** (1,46×) | passa | resta fuori |
| `all-minilm:22m` | **no** | **no** | passa (3,05×) | **no** | resta fuori |

- **granite** ha la stessa qualità di nomic, e sulle domande in inglese è migliore nella sola
  semantica (MRR 0,80 contro 0,56), ma è più lento in tutti e tre i giri del campione. Più piccolo
  sul disco non vuol dire più veloce.
- **snowflake** è una volta e mezza più veloce ma da solo trova poco (MRR 0,335); in modalità
  ibrida lo salva la ricerca per parole.
- **all-minilm** è il più veloce ma ha un contesto di 256 token: Ollama rifiuta i chunk più lunghi
  invece di troncarli (`the input length exceeds the context length`, anche con `truncate`), e il
  prodotto scarta l'intero file. Con i chunk da 1000 caratteri restano fuori 28 file su 70.

## Controlli del metro

- **Negativo**: con le risposte ruotate, nei primi 5 restano 3 domande su 30 per nomic, 4 per
  granite, 7 per snowflake, 1 per all-minilm. Tutti sotto la soglia di 0,25 (7,5 domande);
  snowflake ci arriva vicino, perché in un corpus di 70 file i file grandi escono spesso.
- **Riferimento**: la sola ricerca per parole trova 24 su 30. Il modello attuale ne aggiunge 3.

## La scoperta che conta di più: i thread, non il modello

La lentezza che ha fatto nascere questo banco, su una macchina occupata, non dipende dalla taglia
del modello. Stesso modello (`nomic-embed-text`), stessi 32 chunk, giri alterni:

| Carico della macchina (8 core) | Tutti i core | 2 thread |
|---|---|---|
| alto (carico 14 → 7) | 0,47 chunk/s | 2,08 chunk/s |
| basso (carico 6) | 9,51 chunk/s | 7,45 chunk/s |

A macchina occupata Ollama apre un thread per core e i thread si contendono la CPU: limitarli a 2
va oltre quattro volte più veloce. A macchina scarica conviene lasciare tutti i core. Per questo
la chiave nuova `knowledge.ollama_threads` nasce spenta (0 = decide Ollama): chi indicizza su una
macchina che fa altro la mette a 2.

```bash
MONTHASDEVMIND_KNOWLEDGE_OLLAMA_THREADS=2 monthasdevmind index /percorso/repo
```

Nella prima misura della giornata, con carico 27, la differenza era ancora più larga: 0,15 contro
3,15 chunk/s su `all-minilm`, 0,11 contro 0,91 su `nomic-embed-text` (16 chunk, un giro solo).

## Tempi dell'indice intero (non decidono)

nomic 1646 s, granite 1854 s, snowflake 785 s, all-minilm 281 s per i soli 42 file riusciti. I
giri sono avvenuti uno dopo l'altro mentre il carico della macchina cambiava da 30 a 7: per il
confronto vale il campione a giri alterni.

## Limiti

- Una repository, Python, 30 domande scritte da chi conosce il codice; una domanda vale 3,3 punti.
- Circa metà dei commenti del corpus è in italiano e i tre candidati sono addestrati sull'inglese.
- Nessun prefisso di ruolo: il prodotto non li usa. Con i prefissi nomic e snowflake potrebbero
  rendere di più; è una prova diversa, da fare con il criterio scritto prima.
- Macchina condivisa, senza GPU: i valori assoluti di velocità valgono qui e oggi.

## Cosa resta da provare

- Chunk più corti (o troncati dal prodotto) renderebbero utilizzabile `all-minilm`, tre volte più
  veloce: serve un banco suo, perché cambia anche la qualità.
- Il tempo massimo di 30 secondi per lotto non è configurabile: su una macchina molto lenta un
  lotto da 16 può superarlo.

## Riprodurre

```bash
python bench.py corpus  /percorso/monthasdevmind /tmp/banco/corpus
(cd /tmp/banco/corpus && git init -q && git add -A && git commit -qm corpus)
python bench.py run     /tmp/banco/corpus /tmp/banco/work 2 nomic-embed-text granite-embedding:30m snowflake-arctic-embed:33m all-minilm:22m
python bench.py speed   /tmp/banco/work 2 nomic-embed-text granite-embedding:30m snowflake-arctic-embed:33m all-minilm:22m
python bench.py report  /tmp/banco/work     # → results.json
```

La cartella di lavoro e quella che la contiene devono essere accessibili solo al proprietario
(`chmod 700`), altrimenti l'indice rifiuta di scrivere.
