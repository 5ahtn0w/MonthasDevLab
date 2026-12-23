# MonthasDevMind

Analisi locale e sicura dei repository. La CLI comprende `scan`, `changes`, `chunk`, `index`, `search` e `mcp`.

Stato e contratti completi: [F038 — CLI](docs/specifications/E08-developer-experience/F038-cli.md), sezione 12.

## Requisiti

- Python 3.13 (`requires-python = ">=3.13"`).
- [uv](https://docs.astral.sh/uv/). La CI usa la versione 0.13.13.
- Nessuna dipendenza runtime. Sertor non è richiesto.

## Installazione

```powershell
uv sync --locked
uv run monthasdevmind --help
```

Equivalente: `uv run python -m monthasdevmind --help`.

## Comandi

```text
monthasdevmind scan [REPOSITORY] [--json] [--show-denied]
monthasdevmind changes [REPOSITORY] [--state-dir DIR] [--json] [--show-denied]
monthasdevmind chunk FILE [--repository ROOT] [--json]
monthasdevmind --version
```

- `REPOSITORY` e `ROOT` valgono di default la directory corrente. Non serve una cartella `.git`.
- `--json` produce JSON su stdout, con chiavi ordinate e `schema_version` 1.
- `--show-denied` mostra solo percorsi relativi. Senza questa opzione i nomi dei file negati non compaiono.

Gli esempi usano un repository temporaneo `example-repo` con `app.py` e `docs/guide.md`. Non modificano repository di produzione.

### scan

Elenca i file eleggibili e conta le negazioni. Non legge il contenuto dei file.

```powershell
uv run monthasdevmind scan example-repo
```

```text
Repository: example-repo
File eleggibili: 2
Negazioni di policy: 0
Errori di scansione: 0
Completa: si
Non riportati: file con estensione non supportata e directory escluse.
File eleggibili:
  app.py
  docs/guide.md
```

```powershell
uv run monthasdevmind scan example-repo --json
```

```json
{"command": "scan", "complete": true, "counts": {"eligible": 2, "policy_denied": 0, "scan_errors": 0}, "denials": [], "denied_by_reason": {}, "eligible": ["app.py", "docs/guide.md"], "not_reported": ["candidates", "discovered", "excluded_by_scanner"], "repository": "example-repo", "schema_version": 1}
```

Se ci sono errori di scansione (permessi, I/O), `complete` è `false` ed exit code 7.

### changes

Rileva le modifiche rispetto al baseline salvato in una directory di stato. Il database è uno per repository e sta fuori dal repository.

```powershell
uv run monthasdevmind changes example-repo --state-dir .\mdm-state --json
```

Primo avvio (crea il baseline, nessun file è segnalato come `added`):

```json
{"added": [], "baseline": "created", "command": "changes", "deleted": [], "has_changes": false, "modified": [], "newly_excluded": [], "newly_excluded_count": 0, "previous_snapshot_id": null, "repository": "example-repo", "schema_version": 1, "snapshot_id": "s1:8cb486e0db2e429cac2387e0a8ab0b20008e84e9d85f437d40aea238b7546b9c", "unchanged_count": 0}
```

Avvii successivi: `baseline` vale `updated` e `added`, `modified`, `deleted` elencano le differenze rispetto all'ultimo baseline.

**Directory di stato (`--state-dir`):**

- Default per sistema operativo: `%LOCALAPPDATA%\MonthasDevMind\state` su Windows, `~/Library/Application Support/MonthasDevMind/state` su macOS, `$XDG_STATE_HOME/monthasdevmind` o `~/.local/state/monthasdevmind` altrove.
- Deve stare fuori dal repository. Una directory dentro il repository produce exit 4.
- Su POSIX è creata con permessi `0700`. Una directory con permessi per gruppo o altri produce exit 4.
- Su Windows non si modifica alcuna ACL: la directory eredita quella del padre. Una directory che l'utente non può elencare produce exit 4 e non viene ricreata.
- Non viene mai sostituito un baseline esistente in automatico.

### chunk

Suddivide un file autorizzato in chunk. Non stampa il contenuto: solo metadati e hash.

```powershell
uv run monthasdevmind chunk docs/guide.md --repository example-repo --json
```

```json
{"chunk_count": 1, "chunks": [{"chunk_id": "c1:aa64e3da81635bb186b63c232f35c7cc84ab7612233565790ef3a71677976812", "content_hash": "2ced68a1a84344a0599743c32c291c81bf538531170f64e1383a85512a687503", "end_offset": 28, "length": 28, "ordinal": 0, "start_offset": 0}], "command": "chunk", "repository": "example-repo", "schema_version": 1, "source_file": "docs/guide.md"}
```

Il file deve stare sotto `ROOT`. Un file negato dalla policy (per esempio `.env`) produce exit 3:

```json
{"command": "chunk", "error": {"category": "policy_denied", "kind": "access_denied", "reason_code": "sensitive_file"}, "schema_version": 1}
```

## Codici di uscita

| Exit | Significato |
|---|---|
| 0 | Esecuzione riuscita e completa. |
| 1 | Errore interno, senza dettagli. |
| 2 | Uso non valido: argomenti, repository inesistente o non directory, file fuori da `ROOT`. |
| 3 | Negato dalla policy (`chunk`). |
| 4 | Configurazione non valida: directory di stato non valida o non accessibile, directory dentro il repository. |
| 5 | Errore di rilevamento modifiche: baseline in conflitto, fingerprint della policy diverso, database non leggibile, e altri. |
| 6 | Errore di chunking (limiti o file non leggibile). |
| 7 | Scansione parziale (`scan`): alcuni elementi non sono stati valutati. |

Gli errori con `--json` vanno su stdout. In forma umana vanno su stderr. Non compaiono percorsi assoluti, contenuti o traceback.

## Limitazioni note di Alpha 0.1

- `scan` riporta solo metriche misurabili. I file scartati in silenzio non sono contati.
- `scan` non legge il contenuto: un file può risultare eleggibile e poi essere negato da `chunk` perché contiene dati binari (exit 3).
- Se un file tracciato diventa binario e non se ne può verificare l'esclusione, `changes` esce con 5 (`incomplete_snapshot`) e il baseline resta invariato. Non c'è un comando per riallinearlo.
- Il primo `changes` crea il baseline senza eventi `added`.
- Non esiste `establish_baseline()` da CLI.
- Non c'è una modalità di debug con traceback.
- Non è previsto il chunking basato su token.
- I grapheme cluster Unicode non sono preservati.
- Linux e macOS non sono ancora validati: la CI non è stata eseguita sul branch.

Il perimetro completo (`index`, `search`, `impact`, azioni mutanti, `--format json`) è **DEFERRED**.

## MCP locale su stdio (F039)

Usare la stessa radice e la stessa directory di stato privata per i due comandi.
Il primo crea l'indice fuori dalla repository. Configurare il secondo come processo del client.

```sh
monthasdevmind index /percorso/repo --no-embeddings
monthasdevmind mcp --repository /percorso/repo --timeout 30
```

Il trasporto usa la libreria standard Python 3.13. L'SDK ufficiale MCP è una scelta
opzionale per il client. Il server non richiede pacchetti esterni. Niente HTTP.
Inviare un oggetto JSON-RPC 2.0 UTF-8 per riga, aspettando la risposta a
`initialize` prima della notifica. Esempio di conversazione lato client:

```jsonl
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"demo","version":"1"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"search","arguments":{"query":"search_repository","mode":"lexical","top_k":5}}}
```

- `--tools search index_status` restringe gli strumenti. Di default è disponibile
  anche `repository_status`, alias di `index_status`. Entrambi senza argomenti,
  indicano presenza, file, chunk e vettori. La presenza non prova la freschezza.
- `symbols` legge `file` (percorso relativo POSIX) secondo la policy anche senza indice.
  Restituisce simboli e intervalli di righe, incluso il modulo quando presente.
- `impact` richiede `target` (file o simbolo), con `max_depth` 1–32 (default 3)
  e `max_nodes` 1–10000 (default 500). Distingue impatti confermati e potenziali.
  Se il nome è ambiguo, consultare `content.candidates`. Con `graph_stale`
  ricostruire il grafo dalla CLI.
- `search` accetta query di 1–4096 caratteri, `top_k` da 1 a 50 (default 10)
  e `mode` auto, lexical, semantic o hybrid. Per i vettori usare l'indice
  Ollama locale con il modello predefinito. Auto segnala il ripiego lessicale.
  La radice e il provider non sono configurabili nelle chiamate.
- Risposta v1 in `structuredContent` e copia JSON in `content[0].text`.
  `correlation_id` riprende l'id della richiesta come stringa. Le evidenze in ordine
  di rank includono percorso relativo POSIX, righe, estratto, punteggio e modalità.
  `isError` e `diagnostics` distinguono `index_missing`, `index_stale`,
  `index_not_semantic` e `timeout` da zero risultati. Reindicizzare dalla CLI.
- Limiti per sessione: 1 MiB per messaggio, due chiamate attive, 60 al minuto.
  Timeout del worker da 1 a 300 secondi. `notifications/cancelled` con
  `params.requestId` interrompe la chiamata senza risposta. EOF attende i lavori
  accettati. Nessun tool mutante. Impatto e raccomandazioni attendono M2 e M7.

Prova su una repository reale dalla radice del progetto con il pacchetto installato:
`python src/monthasdevmind/tests/test_mcp.py`. Usa stato temporaneo e indice lessicale.

## VS Code in una cartella di lavoro (F040)

Occorrono Python 3.13, Git, uv nel PATH e una versione di VS Code con
[supporto MCP](https://code.visualstudio.com/docs/agent-customization/mcp-servers).
Dalla radice di MonthasDevMind, preparare l'ambiente una volta con
`uv sync --locked --no-dev`. Esempio per una cartella di codice locale fidata
su Linux, con un indice separato dai sorgenti.

```sh
export MDM_PROJECT="$PWD"
repo="/percorso/al progetto"
uv run --offline --no-sync python -I -m monthasdevmind.integrations.vscode preview
uv run --offline --no-sync python -I -m monthasdevmind.integrations.vscode install "$repo" --write
uv run --offline --no-sync python -I -m monthasdevmind index "$repo" --no-embeddings
code "$repo"
```

Su Windows, da PowerShell nella stessa radice, impostare
`$env:MDM_PROJECT = (Get-Location).Path` e `$repo = 'C:\Progetti\Esempio locale'`.
Poi eseguire le stesse quattro righe da preview a code. Chiudere prima le
istanze aperte dell'editor perché ereditino il nuovo ambiente. Se code manca
dal PATH, impostare MDM_PROJECT nell'ambiente di avvio e aprire la cartella
dall'interfaccia. Se manca uv, installarlo e riaprire l'editor.

L'indice sta nella directory di stato dell'utente, che deve essere privata lungo tutto il
percorso. Se `index` risponde `state_dir_exposed`, una cartella che la contiene è
scrivibile dal gruppo (capita su Linux con umask 002): togliere quel permesso con
`chmod go-w` oppure indicare una cartella privata con `--state-dir`, la stessa anche
per il server e per i comandi.

Esaminare l'anteprima prima di confermare. Solo install con --write crea i
file mancanti .vscode/mcp.json e .vscode/tasks.json. I file usano variabili
del workspace e dell'ambiente. Il generatore non scrive settings.json.
Un file diverso, JSONC o illeggibile blocca l'installazione. In quel caso
confrontare l'anteprima e integrare manualmente le voci desiderate. Check
richiede la configurazione esatta generata, quindi segnala anche aggiunte
manuali valide. Tenere eventuali varianti con percorsi personali fuori da Git.

1. Nella tavolozza usare **MCP: List Servers**, scegliere monthasdevmind e
   avviare solo se fermo. Verificare la configurazione prima di autorizzarla.
   Chiamare `index_status` nella sessione esistente. Una risposta con
   `indexed: false` indica server raggiungibile e indice assente.
   `freshness_unchecked` non certifica l'aggiornamento. In caso di mancata
   risposta controllare l'output del server e il valore di MDM_PROJECT.
2. In **Tasks: Run Task** scegliere **MonthasDevMind: Check** per verificare
   localmente prerequisiti e configurazione senza lanciare un server.
   **Search** cerca testo, **Symbols** usa il file attivo, **Impact** accetta
   un simbolo o un percorso relativo e **Recommendations** ordina i suggerimenti.
   Via MCP usare rispettivamente search, symbols, impact e list_recommendations.
   Per index_missing o graph_stale ripetere esplicitamente il comando index.
3. **Analyze changes** confronta i file tracciati con HEAD, comprese le
   modifiche in staging. Richiede la radice Git e almeno un commit. Applica
   quality senza Ruff esterno e filtra per file ancora presente. Esclude file
   eliminati e non tracciati. Le righe relative POSIX con linea e colonna da 1
   alimentano **Problems**. Esempio `example.py:1:1: warning MDM003: funzione
   troppo complessa`. Exit 7 segnala copertura parziale o troncamento,
   2 errore, 124 timeout e 130 interruzione. Zero segnalazioni vale per i
   soli file analizzabili. Nessun comando dell'editor reindicizza o modifica
   il codice. Per disattivare fermare il server e togliere solo le voci aggiunte.

## Preparare una bozza locale (F037)

Dopo la validazione con `autonomy run` e la decisione umana registrata
con `autonomy decide`, prima di applicare la proposta o pulire il workspace,
usare la stessa repository, directory di stato e configurazione del giro.
Sostituire l'identificativo di esempio con quello della proposta approvata.

```sh
uv run monthasdevmind autonomy prepare-pr --repository . --id cp-0123456789abcdef
uv run monthasdevmind autonomy prepare-pr --repository . --id cp-0123456789abcdef --json
```

La modalità è sempre anteprima. Il JSON v1 contiene `dry_run: true`, ramo
di destinazione (`base`), commit di partenza (`base_sha`), ramo isolato
esistente (`head`) e albero validato (`head_tree`). Il campo `commits`
elenca i messaggi proposti. Il ramo isolato contiene le modifiche in staging.
Il comando non crea commit, non applica modifiche, non contatta servizi remoti
e non consuma il permesso. Riesaminare titolo, rischi, controlli incerti,
prove e checklist prima di decidere personalmente se procedere.

Se manca un'approvazione attiva per l'ultimo giro, la bozza viene negata.
Se sono cambiati ramo, base, file o indice, verificare le differenze e
ripetere validazione e approvazione quando necessario. Non scartare lavoro
manuale per superare il controllo. Una bozza già copiata resta una fotografia
del giro indicato e non conferisce alcuna autorizzazione.
