# F041 — Developer Dashboard

> **Epic:** E08 — Developer Experience
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.dashboard`
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-07

## 1. Obiettivo e risultato atteso

Mostrare localmente stato indice, analisi, raccomandazioni e attività senza diventare prerequisito del motore.

### Risultato osservabile

- DashboardSnapshot JSON e UI locale con sezioni status, recent analyses, recommendations, errors.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**. Lo stato reale deve essere confermato ispezionando sorgenti e test; la sola presenza di questo documento non prova l’implementazione.

### In scope

- Backend read-only separato dalla UI.
- Binding default `127.0.0.1`, porta configurabile.
- Snapshot paginato e aggiornamento polling limitato.
- HTML escape/sanitizzazione di contenuti repository.
- UI funziona anche con dati parziali e mostra unavailable.
- Nessuna CDN obbligatoria; asset locali.
- Azioni mutanti fuori scope v1.

### Fuori scope

- Multi-user, autenticazione remota o azioni di approvazione nella v1.

### Dipendenze

- [F027 — Analysis History](../E05-continuous-monitoring/F027-analysis-history.md)
- [F030 — Recommendation History](../E06-recommendation-engine/F030-recommendation-history.md)
- [F043 — Observability & Logs](F043-observability-logs.md)

### Vincoli trasversali

- Python 3.13; gestione dipendenze e comandi tramite `uv`.
- Standard library preferita; ogni nuova dipendenza deve essere motivata, pin/lock aggiornata e verificata.
- Architettura modulare, type hints completi sulle API pubbliche e docstring sui contratti non ovvi.
- Funzionamento locale per default; integrazioni cloud solo opzionali e con opt-in esplicito.
- Nessuna dipendenza runtime, import, file generato o configurazione obbligatoria di Sertor.
- Compatibilità con le API e i test esistenti; modifiche breaking richiedono decisione architetturale separata.
- Determinismo ove possibile: ordinamenti, ID, serializzazioni e tie-break devono essere documentati.
- Nessun commit, push, merge o modifica distruttiva durante l’implementazione senza approvazione umana esplicita.

## 3. Requisiti funzionali

### Input

- Query read-only ai servizi history, recommendations e observability.

### Comportamenti obbligatori

- Backend read-only separato dalla UI.
- Binding default `127.0.0.1`, porta configurabile.
- Snapshot paginato e aggiornamento polling limitato.
- HTML escape/sanitizzazione di contenuti repository.
- UI funziona anche con dati parziali e mostra unavailable.
- Nessuna CDN obbligatoria; asset locali.
- Azioni mutanti fuori scope v1.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.dashboard`
- Componenti/API previsti: `DashboardService`, `DashboardSnapshot`, `LocalDashboardServer`
- Le API pubbliche usano `pathlib.Path`, dataclass/enum e tipi di dominio invece di dizionari non tipizzati quando opportuno.
- I modelli serializzabili espongono una rappresentazione JSON-compatible versionata; i datetime sono UTC ISO-8601.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- DashboardSnapshot JSON e UI locale con sezioni status, recent analyses, recommendations, errors.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Porta occupata -> errore chiaro o next-port solo se configurato.
- Backend parziale -> widget degraded.

- Le eccezioni di dominio devono conservare la causa tecnica tramite exception chaining, senza esporre segreti.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Non bindare `0.0.0.0` senza opt-in e warning.
- CSP e nessun rendering HTML non sanificato.
- Nessun segreto.

- Applicare least privilege, validare i confini del repository e usare default conservativi.
- Non registrare contenuto integrale, prompt, token, chiavi, `.env` o dati potenzialmente sensibili.
- Le operazioni mutanti richiedono policy F023 e, quando previsto, approvazione F036.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Snapshot aggregation.
- [ ] Pagination.
- [ ] HTML escaping/XSS fixture.
- [ ] Bind default locale.
- [ ] Servizio parziale.
- [ ] Server start/stop.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Dashboard accessibile solo localmente default.
- [ ] UI non è necessaria per CLI/MCP.
- [ ] pytest e Ruff passano.
- [ ] Le API pubbliche sono tipizzate e documentate; non restano segnaposto incompleti o branch non testati introdotti dalla feature.
- [ ] Non sono introdotti riferimenti runtime a Sertor né file locali/sensibili nel repository.
- [ ] La documentazione della feature e gli eventuali esempi corrispondono al comportamento verificato.

### Definition of Done

- [ ] Implementazione limitata al perimetro approvato.
- [ ] Test nuovi e di regressione verdi.
- [ ] Ruff senza errori sui file modificati.
- [ ] Contratti, errori e scelte progettuali documentati.
- [ ] Nessun file generato, database locale, segreto o traccia di Sertor incluso nel commit.
- [ ] Diff revisionato; risultati dei comandi riportati con exit code.
- [ ] Nessun commit o push eseguito senza approvazione di Hervé.

## 8. Verifiche obbligatorie

Eseguire dalla root del repository:

```powershell
uv run pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
git status --short
git diff --check
```

Se la suite completa non è eseguibile, eseguire almeno i test mirati e dichiarare esplicitamente cosa non è stato verificato. Non scrivere “tutto passa” senza riportare i comandi eseguiti e i relativi exit code.

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa la feature F041 — Developer Dashboard di MonthasDevMind.

CONTESTO
- Epic: E08 — Developer Experience
- Modulo primario: monthasdevmind.dashboard
- Dipendenze funzionali: F027, F030, F043
- Python 3.13, uv, pytest e Ruff.
- MonthasDevMind deve restare indipendente da Sertor: Sertor può aiutare a cercare
  conoscenza durante lo sviluppo, ma non deve comparire in import, dipendenze,
  configurazioni runtime o file versionati.

PRIMA DI MODIFICARE
1. Ispeziona l’albero reale, pyproject.toml, i moduli e i test esistenti.
2. Verifica lo stato reale della feature; non dedurlo dalla documentazione.
3. Cerca le API delle dipendenze e preserva la compatibilità.
4. Presenta un piano breve con file da creare/modificare e rischi.

REQUISITI SPECIFICI
1. Backend read-only separato dalla UI.
2. Binding default `127.0.0.1`, porta configurabile.
3. Snapshot paginato e aggiornamento polling limitato.
4. HTML escape/sanitizzazione di contenuti repository.
5. UI funziona anche con dati parziali e mostra unavailable.
6. Nessuna CDN obbligatoria; asset locali.
7. Azioni mutanti fuori scope v1.

TEST MINIMI
- Snapshot aggregation.
- Pagination.
- HTML escaping/XSS fixture.
- Bind default locale.
- Servizio parziale.
- Server start/stop.

REGOLE DI IMPLEMENTAZIONE
- Implementa soltanto questa feature e il minimo adeguamento necessario.
- Preferisci la standard library; motiva ogni nuova dipendenza.
- Usa tipi di dominio, errori espliciti, ordinamento deterministico e dependency injection.
- Non usare shell=True, rete o servizi cloud salvo requisito esplicito e testato.
- Non nascondere fallback, dati mancanti o verifiche non eseguite.
- Non modificare il repository principale con azioni distruttive.

VERIFICA
Esegui pytest mirato, suite completa, Ruff check, Ruff format --check,
git diff --check e git status --short. Riporta comando, exit code e sintesi.
Non eseguire commit, push o merge. Fermati e chiedi revisione umana.
```

## 10. Registro di revisione

| Data | Versione | Stato | Note |
|---|---:|---|---|
| 2026-12-07 | 1.0 | Specifica completa | Requisiti, contratti, test, sicurezza e prompt operativo definiti. |
| 2026-12-23 | 1.0 | Implementata | Confronto criterio per criterio ed esito in «Esito implementazione». |

### Esito implementazione

Compilato il 23/12/2026, dopo il confronto fra questa scheda e il codice.

**Criterio per criterio**

| Criterio della scheda | Esito | Dove si vede |
|---|---|---|
| Backend di sola lettura separato dall'interfaccia | coperto | `dashboard/service.py` non importa il server né i file statici; `test_api_works_without_the_interface_installed`, `test_local_sources_never_create_or_modify_state` |
| Ascolto predefinito su `127.0.0.1`, porta configurabile | coperto | `LocalDashboardServer` rifiuta ogni indirizzo non locale; `dashboard.port` e `--port`; `test_default_bind_is_loopback_and_other_addresses_are_refused` |
| Istantanea paginata | coperto | `recommendations` ed `errors` a pagine con cursore; `recent_analyses` è per scelta le ultime 20 concluse, senza pagine; `test_recommendations_pagination_walks_every_item_once_in_rank_order`, `test_errors_pagination_and_limits` |
| Aggiornamento a intervalli limitato | coperto | `refresh_seconds` nell'istantanea; l'interfaccia rilegge ogni 30 s, raddoppia l'attesa a ogni lettura mancata fino a 240 s e si ferma a scheda nascosta |
| Testo della repository mai reso come markup | coperto | JSON con `<`, `>`, `&` scritti come sequenze; interfaccia solo con `textContent`; CSP senza script né stili in linea; `test_repository_content_is_never_served_as_markup`, `test_recommendation_endpoint_serves_one_entry_as_json_text_only` |
| Interfaccia con dati parziali, «non disponibile» distinto da «vuoto» | coperto | cinque stati per sezione; `test_partial_backend_degrades_one_section_and_keeps_the_others`, `test_absent_source_is_unavailable_and_existing_empty_source_is_empty`; prova su browser nei tre stati |
| Nessuna CDN, risorse locali | coperto | CSP `default-src 'none'` con sole origini `'self'`; nessun indirizzo esterno nei file statici |
| Nessuna azione che modifica | coperto | ogni metodo diverso da `GET` riceve 405; la decisione sulle proposte resta al comando; `test_non_get_methods_are_refused_and_never_reach_the_service` |
| Sezioni status, recent analyses, recommendations, errors | coperto | tutte lette da dati veri; `recent_analyses` mostra anche il tipo `recommendations` e l'identificativo di correlazione che la lega al registro |
| Dettaglio della raccomandazione con soluzione e prove (contratto condiviso con F039) | coperto dal 23/12 | `GET /api/recommendation`; il pannello di dettaglio mostra descrizione, soluzione proposta, passi di verifica e prove, anche per una voce oltre le pagine caricate |
| Porta occupata: errore chiaro | coperto | codice `port_in_use`, exit 4; `test_port_in_use_is_a_clear_error`. La porta successiva automatica, facoltativa nella scheda, non c'è: `--port 0` chiede una porta libera al sistema |
| Nessun ascolto su `0.0.0.0` senza consenso esplicito | coperto in senso stretto | un indirizzo non locale è rifiutato sempre: non esiste l'opzione per aprirlo |
| Avvio e arresto del server | coperto | `test_start_stop_frees_the_port_and_is_idempotent` |
| L'interfaccia non serve a CLI e MCP | coperto | `monthasdevmind dashboard --snapshot` stampa l'istantanea senza aprire porte; nessun altro modulo importa `dashboard` |
| Dipendenze F027, F030, F043 | coperto | storico delle analisi, storico delle raccomandazioni e registro degli errori letti in sola lettura; ogni assenza diventa `unavailable` con il comando che la risolve |
| Più utenti, autenticazione remota, approvazioni dalla pagina | fuori perimetro | esclusi dalla scheda per la versione 1 |
| Testi delle raccomandazioni in inglese | fuori perimetro | li scrive il generatore (F028) in italiano; la pagina in inglese lo dichiara in testa all'elenco |

**Aggiunto il 23/12 per chiudere la scheda**

- `DashboardService.recommendation` e `GET /api/recommendation`: la singola raccomandazione per intero.
- `correlation_id` in `recent_analyses` e colonna corrispondente nella tabella delle analisi.
- Testi dei conteggi mancanti (`skipped`, `binary_files`, `findings_in_diff`, `impacted_components`);
  i conteggi `severity_*` della qualità mostrano il nome della gravità.
- Le righe `ERROR` e `CRITICAL` del registro tornano evidenziate: il confronto era sul nome in
  minuscolo, che il servizio non emette.
- Test nuovi: `test_dashboard_texts.py` (parità delle chiavi fra le lingue, testi per ogni codice
  che il motore emette, nessuna chiave usata dalla pagina e assente dai testi) più i test del
  dettaglio in `test_dashboard_service.py` e `test_dashboard_server.py`.
- Esempio `examples/full.json` con cinque analisi dei quattro tipi.

**Prove eseguite**

- Suite intera e Ruff: comandi ed esiti nel messaggio del commit di chiusura.
- Browser vero, servizio vero su 127.0.0.1 in tre stati (repository mai indicizzata; solo indice;
  indice, storico delle raccomandazioni, monitor e proposte), italiano e inglese, Chromium e WebKit:
  112 controlli su 112, console senza errori né avvisi. Casi negativi: voce inesistente (404, detto
  a parole nel pannello), esempio senza servizio (il pannello dice che soluzione e prove arrivano
  dal servizio). Nessuno sbordo orizzontale a 375 px.
- La parità dei testi è stata provata rompendola: tolta una chiave dall'inglese, il test la nomina.

**Limiti residui**

- Una voce aperta da un collegamento e non presente nelle pagine caricate non si rilegge da sola
  quando cambia: si aggiorna riaprendola.
- Quando il rapporto di qualità va ricalcolato (al più una volta al minuto) l'istantanea impiega
  alcuni secondi: 3,5 s misurati su 269 file.
- Browser minimo Chromium 123; Firefox e Safari non sono garantiti.
- Approvazione umana: in attesa. I commit sono locali, nessun push.

## Contratto condiviso con F039 per le raccomandazioni

La sezione delle raccomandazioni può usare lo stesso oggetto restituito da
`list_recommendations` in `structuredContent.content` (involucro MCP v1).
La classifica è calcolata in lettura sul grafo corrente con regole AST e grafo,
senza Ruff esterno e senza registrare eventi nello storico.

- `snapshot_id` identifica la versione analizzata. `complete` indica la copertura
  dell'analisi. Presentare i codici in `structuredContent.diagnostics` anche
  quando ci sono risultati parziali.
- `policy`, `total` e `by_priority` riguardano l'intera classifica F029.
  `ranked` contiene i primi `top_k` elementi (1–50, predefinito 10).
  `ranked_truncated` indica se restano elementi oltre il limite.
- Ogni riga conserva `id`, `rank`, `score`, `priority`, `breakdown` e
  `rank_reason` di F029. Il dettaglio `recommendation` è il documento F028
  con soluzione proposta e prove in `evidence`. La vista piatta MCP aggiunge
  `recommendation_id` a ciascuna prova per risalire alla riga.
- Una classifica vuota è valida. Con `isError` mostrare invece il codice
  diagnostico, ad esempio `index_missing` o `graph_stale`, e offrire le
  istruzioni per aggiornare l'indice dalla CLI.
