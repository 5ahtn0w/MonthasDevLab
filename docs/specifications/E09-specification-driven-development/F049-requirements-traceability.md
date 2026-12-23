# F049 — Requirements Traceability

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.traceability`
> **Livello di autonomia massimo:** L0 (sola lettura)
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Mantenere una **matrice di tracciabilità** verificabile tra requisiti, feature pianificate, componenti, simboli di codice, test ed evidenze di esecuzione, distinguendo collegamenti dichiarati, dedotti e verificati.

### Obiettivi funzionali

- Registrare e interrogare collegamenti `requisito ↔ feature ↔ componente ↔ simbolo ↔ test`.
- Rilevare requisiti senza implementazione, senza test, e codice o test senza requisito.
- Rilevare collegamenti obsoleti quando codice o specifica cambiano.
- Esportare la matrice (JSON, Markdown, CSV).

### Risultato osservabile

- Un `TraceabilityMatrix` interrogabile con stato per requisito e un `TraceabilityReport` con lacune e collegamenti obsoleti.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**.

### In scope

- Tre origini di link con livelli di fiducia diversi: `declared` (annotazioni esplicite, es. `# req: REQ-ab12cd34ef` o riferimenti in docstring/nome test), `inferred` (similarità, nomi, grafo di codice) e `verified` (test eseguito con esito positivo che dichiara il requisito).
- Annotazioni riconosciute da un parser a regole sui sorgenti già indicizzati; nessuna esecuzione di codice.
- Stato di copertura per requisito: `untraced`, `declared`, `inferred_only`, `tested`, `verified`, `stale`.
- Persistenza append-only dei link con timestamp e hash di sorgente (decisione D3 approvata: SQLite locale via `sqlite3` della standard library, migrazioni versionate, dietro `TraceStore`).

### Fuori scope

- Esecuzione dei test ([F034](../E07-autonomous-development/F034-automated-test-execution.md)) e verdetto di accettazione ([F052](F052-acceptance-validation.md)).
- Modifica del codice per aggiungere annotazioni.
- Dimostrazione che un test "copre" semanticamente un requisito: i link `inferred` non sono prove.

### Dipendenze

| Feature | Uso |
|---|---|
| [F045](F045-requirements-extractor.md), [F048](F048-feature-planner.md) | Requisiti e feature con ID stabili. |
| [F008 — Knowledge Store](../E02-knowledge-engine/F008-knowledge-store.md) | Opzionale: adapter alternativo di `TraceStore` (D3). |
| [F013 — Symbol Extraction](../E03-code-intelligence/F013-symbol-extraction.md) | Simboli di codice e test come nodi. |
| [F015 — Code Graph](../E03-code-intelligence/F015-code-graph.md) | Relazioni test → codice testato per link `inferred`. |
| [F034 — Automated Test Execution](../E07-autonomous-development/F034-automated-test-execution.md) | Esiti di esecuzione per promuovere link a `verified`. |

### Vincoli trasversali

Principi del [README delle specifiche](../README.md) e convenzioni del [README E09](README.md).

## 3. Requisiti funzionali

### Input

- `RequirementSet`, `FeaturePlan`, elenco di simboli/test (da F013), grafo di codice opzionale, risultati di test opzionali (da F034), `TraceabilityOptions`.

### Comportamenti obbligatori

1. FR-1: ogni `TraceLink` ha `link_id`, `requirement_id`, `target_kind` (`feature`, `component`, `symbol`, `test`, `evidence`), `target_ref`, `provenance` (`declared`|`inferred`|`verified`), `source_sha256` e `recorded_at` (UTC).
2. FR-2: i link `verified` richiedono un'evidenza di esecuzione con esito `passed` riferita a un test esistente e allo stesso `source_sha256`; altrimenti il link resta `declared`/`inferred`.
3. FR-3: se l'hash del sorgente cambia, i link relativi diventano `stale` finché non sono rivalutati; non sono eliminati.
4. FR-4: lo stato di un requisito è calcolato dal link più forte non `stale`; tutti `stale` → `stale`; nessun link → `untraced`.
5. FR-5: i link `inferred` non possono da soli portare un requisito a `tested` o `verified`.
6. FR-6: riferimenti a ID di requisito inesistenti sono segnalati come `dangling_reference`, mai creati implicitamente.
7. FR-7: le interrogazioni (`for_requirement`, `for_symbol`, `gaps`) hanno ordinamento deterministico.
8. FR-8: esportazione CSV con neutralizzazione delle formule (prefissi `=`, `+`, `-`, `@` escapati) per evitare formula injection.
9. FR-9: i link sono append-only; una revoca è un nuovo record `revoked`, preservando la storia.

### Invarianti

- Nessuna copertura è dichiarata senza link con provenienza esplicita.
- I numeri di copertura distinguono sempre `declared`, `inferred` e `verified`.

## 4. Contratti tecnici

### Modulo e componenti

- `monthasdevmind.traceability`: `TraceabilityService`, `TraceLink`, `TraceabilityMatrix`, `TraceabilityReport`, `CoverageStatus`, `TraceStore` (Protocol), `InMemoryTraceStore`, `TraceabilityError`.

```python
class CoverageStatus(StrEnum):
    UNTRACED = "untraced"; DECLARED = "declared"; INFERRED_ONLY = "inferred_only"
    TESTED = "tested"; VERIFIED = "verified"; STALE = "stale"

@dataclass(frozen=True)
class TraceLink:
    link_id: str
    requirement_id: str
    target_kind: str
    target_ref: str
    provenance: str
    source_sha256: str
    recorded_at: datetime
    revoked: bool = False

class TraceStore(Protocol):
    def append(self, link: TraceLink) -> None: ...
    def links(self) -> Sequence[TraceLink]: ...

class TraceabilityService:
    def __init__(self, store: TraceStore, *, clock=None) -> None: ...
    def scan_annotations(self, texts: Mapping[str, str]) -> tuple[TraceLink, ...]: ...
    def record(self, link: TraceLink) -> None: ...
    def promote_with_evidence(self, requirement_id: str, test_ref: str, *,
                              passed: bool, source_sha256: str) -> TraceLink | None: ...
    def matrix(self, requirements: RequirementSet, plan: FeaturePlan | None = None) -> TraceabilityMatrix: ...
    def report(self, matrix: TraceabilityMatrix) -> TraceabilityReport: ...
    def export_csv(self, matrix: TraceabilityMatrix) -> str: ...
```

- `link_id = "LNK-" + sha256(requirement_id|target_kind|target_ref|provenance|source_sha256)[:12]`.
- `clock` iniettabile per test deterministici.

### Contratto di output

- `TraceabilityMatrix` e `TraceabilityReport` JSON-compatible, con `schema_version`.

### Compatibilità

- Lo store è un'interfaccia; l'implementazione su F008 è opzionale e dietro lo stesso Protocol.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Store non disponibile → `TraceabilityError(reason_code="store_unavailable")`; nessuna matrice parziale presentata come completa.
- Dati di test o simboli mancanti → report con `complete=False` e stato `unknown` per i requisiti interessati, non `untraced`.
- Annotazione malformata → segnalata, non ignorata silenziosamente.

### Sicurezza e privacy

- Il parser delle annotazioni opera su testo già letto in modalità protetta; non esegue né importa codice.
- Esportazione CSV con neutralizzazione di formule; nessun percorso assoluto fuori dalla root.
- Nessun contenuto di sorgenti nei log; solo ID, hash abbreviati e conteggi.
- I link non concedono autorizzazioni: non sono prove di accettazione ([F052](F052-acceptance-validation.md)).

## 6. Piano di test

### Test unitari

- [ ] Parsing annotazioni valide, malformate e riferimenti pendenti.
- [ ] Calcolo dello stato per requisito in tutti i rami (`untraced` … `stale`).
- [ ] `inferred` non promuove oltre `inferred_only`.
- [ ] `verified` solo con evidenza `passed` e hash coincidente.
- [ ] Obsolescenza al cambio di hash; revoca append-only.
- [ ] CSV con formula injection neutralizzata.
- [ ] Determinismo di query ed export con clock fake.

### Test di integrazione

- [ ] F045 + F048 + simboli fake: matrice con lacune attese.
- [ ] Ciclo completo: link dichiarato → test eseguito (risultato fake F034) → `verified` → modifica sorgente → `stale`.
- [ ] Store in memoria e store fake che fallisce → errore esplicito.
- [ ] Idempotenza: stessa scansione due volte non duplica link.
- [ ] Report con `complete=False` quando mancano input.

### Qualità dei test

- Clock e store fake; nessun filesystem reale se non `tmp_path`.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Ogni requisito ha uno stato di copertura calcolato e spiegabile.
- [ ] La copertura separa `declared`, `inferred` e `verified`.
- [ ] I link obsoleti sono visibili e non cancellati.
- [ ] Nessuna esportazione consente formula injection.
- [ ] pytest e Ruff passano; nessun riferimento a Sertor.

### Definition of Done

- [ ] Perimetro rispettato; nessuna modifica di codice utente.
- [ ] Test nuovi e di regressione verdi; Ruff senza errori.
- [ ] Nessun file generato o database locale nel commit; nessun commit/push senza approvazione.

## 8. Verifiche obbligatorie

```powershell
uv run pytest -q
uv run ruff check src
uv run ruff format --check src
git status --short
git diff --check
```

Riportare exit code e limiti della verifica.

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa la feature F049 — Requirements Traceability di MonthasDevMind.

CONTESTO
- Epic: E09; modulo primario: monthasdevmind.traceability
- Dipendenze: F045, F048 (obbligatorie); F008/F013/F015/F034 tramite interfacce iniettate
- Python 3.13, uv, pytest, Ruff. Nessuna nuova dipendenza. Indipendenza da Sertor.

PRIMA DI MODIFICARE
1. Ispeziona il repository; verifica F045/F048 e le API reali di F008/F013/F015/F034 se esistono.
2. Rispetta la decisione D3 approvata: `SqliteTraceStore` (sqlite3 stdlib, migrazioni versionate) dietro il Protocol; mantieni `InMemoryTraceStore` per i test.
3. Presenta un piano breve.

REQUISITI
1. TraceLink con provenienza declared/inferred/verified e hash di sorgente.
2. Stato di copertura per requisito; inferred non promuove oltre inferred_only.
3. verified solo con evidenza passed e hash coincidente; obsolescenza al cambio di hash.
4. Append-only con revoca; query deterministiche; export CSV sicuro.
5. Store SQLite (sqlite3 stdlib, migrazioni versionate) e store in memoria dietro lo stesso Protocol.

TEST MINIMI
- Quelli della sezione 6.

REGOLE
- Solo questa feature; standard library; nessuna rete; non eseguire codice o test utente.

VERIFICA
pytest, ruff check, ruff format --check, git diff --check, git status --short con exit code.
Non eseguire commit, push o merge. Fermati per revisione umana.
```

## 10. Registro di revisione

| Data | Versione | Stato | Note |
|---|---:|---|---|
| 2026-12-09 | 1.0 | Specifica completa | Requisiti, contratti, test, sicurezza e prompt operativo definiti. |
| 2026-12-23 | 1.0 | Implementata, in attesa di revisione | Vedi «Esito implementazione». |

### Esito implementazione

**Stato:** implementata il 2026-12-23, in attesa di revisione dell'autore.

**File:** `src/monthasdevmind/traceability/store.py` (deposito in memoria e SQLite, decisione D3), `traceability/service.py`, comando `specs trace` (con `--evidence`, `--no-record`, `--csv`, `--markdown`, `--state-dir`) in `cli_specs.py`. Test: `tests/test_specs_traceability.py` (44) e `tests/test_specs_cli_design.py`.

**Come funziona.** Le annotazioni sono lette dal testo, senza eseguire né importare il codice: commento `# req: ID` o `// req: ID`, riga `Requisito: ID` in una docstring, nome di test che contiene `_req_<10 cifre esadecimali>`. Ogni annotazione diventa un collegamento `declared` verso il simbolo che la contiene, con l'hash del file. Un collegamento diventa `verified` solo con la prova di un test che esiste, è dichiarato per quel requisito, è passato e ha lo stesso hash. Lo stato di un requisito viene dal collegamento più forte non obsoleto verso codice o test.

**Decisioni prese durante l'implementazione, da confermare:**

1. **Lo stato conta solo i collegamenti verso codice, test e prove.** Essere in una funzionalità del piano non rende «coperto» un requisito: funzionalità e componenti sono colonne della matrice, non coperture.
2. **Stato `unknown` aggiunto a quelli della scheda.** Se mancano i sorgenti o i simboli, un requisito senza collegamenti è `unknown` e la matrice è `complete: false`: `untraced` vuol dire «ho guardato e non c'è».
3. **Obsoleto** vuol dire hash diverso oppure file sparito. Il collegamento resta nel deposito e compare in `stale_link_ids`.
4. **Deposito in sola aggiunta anche a livello di base dati:** in SQLite due trigger rifiutano modifica e cancellazione; la revoca è un record nuovo. Il file sta nella directory di stato, fuori dalla repository analizzata, con permessi 0600; `--no-record` non scrive nulla.
5. **`verified` non si può registrare a mano**: solo `promote_with_evidence` lo crea.
6. **Criteri di accettazione legati al singolo requisito** (il limite dichiarato in F045–F046): `declared` se il criterio nomina l'identificativo del requisito; `inferred` se nello stesso documento i due testi condividono almeno due parole di contenuto e almeno metà di quelle del più corto, escluse le parole presenti in più di metà dei requisiti del documento. Un legame dedotto è un candidato da confermare e non cambia lo stato di copertura.
7. **Identificativo esplicito dichiarato da due requisiti:** il rinvio è `ambiguous`, non attribuito al primo. Rinvio a un requisito che non esiste: `dangling`, nessun requisito creato.
8. **Un modulo intero non è «codice senza requisito»**: nell'elenco entrano funzioni, classi e test.
9. **CSV:** una cella che comincia con `=`, `+`, `-`, `@`, tabulazione o ritorno a capo è prefissata con un apostrofo.

**Prova su dati reali:** `monthasdevmind specs trace --source docs/specifications --no-record` su questa repository: 884 requisiti, tutti `untraced`; 0 collegamenti dichiarati, dedotti e verificati; 2389 simboli e 3578 test senza requisito. È il risultato giusto: nessun sorgente di questa repository porta ancora un'annotazione. Sui criteri: dei 494 requisiti funzionali, 0 hanno un criterio dichiarato, 45 un candidato dedotto, 449 nessuno. Letti a campione i candidati dedotti: circa 6 su 10 sono giusti.

**Guardie provate nei due versi** (tolte dal codice una alla volta, i test falliscono): `verified` a mano, con test fallito, con hash diverso, da un collegamento solo dedotto; collegamenti obsoleti; formule nel CSV; identificativo ambiguo; `unknown` senza dati; modifica del deposito.

**Limiti residui, dichiarati:**

- **Il limite di F045–F046 è chiuso solo in parte.** Il legame criterio-requisito è certo dove la specifica nomina il requisito nel criterio; nelle 58 schede di questa repository non succede mai, quindi qui il legame è al massimo un candidato (45 su 494) con circa 4 errori su 10. Il meccanismo c'è; la copertura dipende da come sono scritte le specifiche.
- **La riga di comando non crea collegamenti `inferred`**: `infer_from_graph` esiste ed è provato, ma `specs trace` non gli passa il grafo delle chiamate (F012).
- **Le annotazioni sono riconosciute anche dentro una stringa** (per esempio in un test che ne contiene una di esempio): su questa repository danno 3 rinvii pendenti e 16 annotazioni malformate, tutti nei file di test di questa funzionalità.
- `--evidence` legge un file JSON di esiti scritto da chi chiama; l'aggancio diretto all'esecuzione dei test (F034) non c'è. Il test si indica col nome qualificato (`file::modulo.nome`) oppure come lo scrive pytest (`file::nome`, `file::Classe::nome`); un esito che non trova un test dichiarato è contato in `evidence_unmatched` e non promuove nulla.

**Verifiche eseguite il 2026-12-23** (contenitore `python:3.13-slim` senza rete, pytest 9 e Ruff, dopo l'unione del ramo comune):

| Comando | Esito |
|---|---|
| `pytest -q` (suite intera) | exit 0: 3814 passati, 193 saltati (gli stessi saltati di prima della modifica) |
| `ruff check src` | exit 0 |
| `ruff format --check src` | exit 0, 242 file già formattati |

**Approvazione umana:** in attesa. Il lavoro è in commit locali su un ramo di lavoro; nessun push.
