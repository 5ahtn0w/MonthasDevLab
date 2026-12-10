# MonthasDevMind

Analisi locale e sicura dei repository. La versione **Alpha 0.1** espone una CLI con tre comandi: `scan`, `changes` e `chunk`.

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
