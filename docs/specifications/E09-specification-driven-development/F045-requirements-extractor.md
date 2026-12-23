# F045 — Requirements Extractor

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.specs.requirements`
> **Livello di autonomia massimo:** L0 (sola lettura)
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Estrarre requisiti strutturati e verificabili dai documenti importati da [F044](F044-specification-importer.md), con provenienza completa, classificazione e ID stabili.

### Obiettivi funzionali

- Individuare requisiti funzionali, non funzionali, vincoli, regole di business, criteri di accettazione e assunzioni.
- Assegnare a ciascun requisito ID stabile, tipo, priorità (se dichiarata), attori e `SourceRef`.
- Funzionare in modalità deterministica a regole; opzionalmente raffinare con un `AssistProvider` iniettato.
- Definire il protocollo `AssistProvider` riusato da F046–F048.

### Risultato osservabile

- Un `RequirementSet` ordinato e serializzabile, con requisiti, elementi non classificati e statistiche di estrazione.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**. Verificare lo stato reale nel codice.

### In scope

- Regole deterministiche: pattern normativi ("deve", "shall", "must", "non deve", "è richiesto"), elenchi puntati e numerati sotto sezioni di requisiti, tabelle Markdown di requisiti, identificatori espliciti (`REQ-001`, `FR-1`).
- Riconoscimento della priorità MoSCoW dichiarata (must/should/could/won't).
- Deduplicazione esatta (testo normalizzato) e segnalazione di quasi-duplicati, senza fusione automatica.
- Modalità assistita opzionale (`origin="assisted"`).

### Fuori scope

- Validazione, rilevamento di ambiguità o contraddizioni ([F046](F046-requirements-validator.md)).
- Progettazione ([F047](F047-architecture-designer.md)).
- Fornire un provider AI concreto (decisione D1 del [README E09](README.md)).

### Dipendenze

| Feature | Uso |
|---|---|
| [F044](F044-specification-importer.md) | `SpecificationDocument`, `SourceRef`, `SpecificationError`. |
| [F009 — Embedding Provider](../E02-knowledge-engine/F009-embedding-provider.md) | Opzionale: similarità per quasi-duplicati. Senza F009 si usa similarità lessicale (Jaccard su token). |
| [F042 — Configuration Manager](../E08-developer-experience/F042-configuration-manager.md) | Abilitazione e opt-in del provider assistito. |
| [F043 — Observability & Logs](../E08-developer-experience/F043-observability-logs.md) | Eventi senza testo dei requisiti. |

### Vincoli trasversali

Principi del [README delle specifiche](../README.md) e convenzioni del [README E09](README.md); nessuna dipendenza da Sertor.

## 3. Requisiti funzionali

### Input

- `SpecificationSet` o singolo `SpecificationDocument`.
- `ExtractionOptions`: lingue (default `it`, `en`), `assist: bool = False`, `near_duplicate_threshold: float = 0.9`, `max_requirements` (default 5000).

### Comportamenti obbligatori

1. FR-1: ogni requisito ha `requirement_id`, `kind`, `text`, `priority`, `refs: tuple[SourceRef, ...]`, `origin` (`"rule"` | `"assisted"`) e `explicit_id` (ID dichiarato nel documento, se presente).
2. FR-2: `requirement_id = "REQ-" + sha256(document_id + "|" + "/".join(section_path) + "|" + testo_normalizzato)[:10]`; stabile al riordino di sezioni diverse. Collisione → suffisso `-2`, `-3` assegnato in ordine di apparizione, con warning.
3. FR-3: `kind` ∈ `functional`, `non_functional`, `constraint`, `business_rule`, `acceptance_criterion`, `assumption`, `unclassified`. La classificazione per regole usa parole chiave documentate; i casi incerti sono `unclassified`, non indovinati.
4. FR-4: un requisito composto ("deve A e deve B") è segnalato con `compound=True`, non diviso automaticamente in v1.
5. FR-5: gli elementi di codice, esempi e blocchi recintati non producono requisiti.
6. FR-6: modalità assistita: il provider riceve testo delimitato come dato, riceve solo le sezioni selezionate e restituisce proposte; ogni proposta è validata (testo presente nella sorgente, `SourceRef` valido) altrimenti scartata e contata in `stats.assist_rejected`.
7. FR-7: se il provider non è configurato o fallisce, l'estrazione procede in modalità a regole e il fallback è registrato in `stats.assist_status` (`not_requested`, `used`, `unavailable`, `failed`).
8. FR-8: ordinamento: per `document_id`, posizione nel documento, poi `requirement_id`.
9. FR-9: l'output non contiene requisiti senza `SourceRef`.

### Invarianti

- Modalità a regole: output byte-identico a parità di input.
- Un risultato assistito non sovrascrive mai un requisito `rule` con lo stesso ID; si aggiunge con `origin="assisted"` e `needs_review=True`.
- `max_requirements` raggiunto → `RequirementSet.complete=False`.

## 4. Contratti tecnici

### Modulo e componenti

- `monthasdevmind.specs.requirements`: `RequirementsExtractor`, `Requirement`, `RequirementSet`, `RequirementKind`, `Priority`, `ExtractionOptions`, `ExtractionStats`.
- `monthasdevmind.specs.assist`: `AssistProvider`, `AssistRequest`, `AssistResponse`, `AssistError` (decisione D1).

```python
class RequirementKind(StrEnum):
    FUNCTIONAL = "functional"; NON_FUNCTIONAL = "non_functional"
    CONSTRAINT = "constraint"; BUSINESS_RULE = "business_rule"
    ACCEPTANCE_CRITERION = "acceptance_criterion"
    ASSUMPTION = "assumption"; UNCLASSIFIED = "unclassified"

@dataclass(frozen=True)
class Requirement:
    requirement_id: str
    kind: RequirementKind
    text: str
    priority: Priority | None
    refs: tuple[SourceRef, ...]
    origin: str
    explicit_id: str | None = None
    compound: bool = False
    needs_review: bool = False
    schema_version: int = 1

@dataclass(frozen=True)
class RequirementSet:
    requirements: tuple[Requirement, ...]
    stats: ExtractionStats
    complete: bool
    schema_version: int = 1

class AssistProvider(Protocol):
    name: str
    def complete(self, request: "AssistRequest") -> "AssistResponse": ...

class RequirementsExtractor:
    def __init__(self, options: ExtractionOptions | None = None,
                 *, assist: AssistProvider | None = None) -> None: ...
    def extract(self, source: SpecificationSet | SpecificationDocument) -> RequirementSet: ...
```

- `AssistRequest` contiene `task`, `instructions` (testo fisso del sistema), `data` (contenuto non fidato, separato) e `max_output_tokens`; `AssistResponse` contiene `text` e metadati di utilizzo opzionali. Nessun campo di chiave o credenziale.
- Persistenza: vedi D3 (SQLite locale dietro Protocol) nel [README E09](README.md); l'extractor in sé non persiste.

### Contratto di output

- `RequirementSet` JSON-compatible; `stats` con conteggi per `kind`, `assist_status`, `assist_rejected`, `near_duplicates`.

### Compatibilità

- Nessun side effect all'import; `assist` non importa SDK di provider.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Documento senza requisiti → `RequirementSet` vuoto con `stats` e warning, non eccezione.
- `AssistError` → fallback a regole con `assist_status="failed"`; mai fallimento silenzioso.
- Opzioni non valide (soglia fuori [0,1], `max_requirements<=0`) → `InvalidExtractionOptionsError`.

### Sicurezza e privacy

- Prompt injection: il testo delle specifiche è sempre in `AssistRequest.data`; le istruzioni sono costanti e non contengono dati. L'output del provider è dato non fidato, validato (FR-6) e mai eseguito.
- Provider remoti solo con opt-in esplicito da configurazione; default `assist=False`. Il testo inviato è limitato alle sezioni selezionate e passa per redazione di pattern di segreti noti.
- Log senza testo dei requisiti, prompt o risposte del provider.
- Nessun accesso a filesystem o rete da parte dell'extractor (riceve solo modelli).

## 6. Piano di test

### Test unitari

- [ ] Pattern normativi it/en; negazioni ("non deve").
- [ ] ID stabili, collisioni, indipendenza dall'ordine di sezioni diverse.
- [ ] Priorità MoSCoW; `unclassified` per casi incerti.
- [ ] Code fence e esempi esclusi.
- [ ] Requisito composto marcato, non diviso.
- [ ] Quasi-duplicati rilevati con soglia, non fusi.
- [ ] Validazione delle proposte assistite (testo non presente nella sorgente scartato).

### Test di integrazione

- [ ] Pipeline F044 → F045 su una specifica di esempio in `tmp_path`.
- [ ] Provider fake: ok, errore, risposta malformata, risposta con injection (nessuna esecuzione, scartata/segnalata).
- [ ] Output identico su due esecuzioni (modalità a regole).
- [ ] `max_requirements` → `complete=False`.
- [ ] Nessuna chiamata al provider con `assist=False` (fake con contatore).

### Qualità dei test

- Fake deterministici; nessuna rete; asserzioni su ID, `refs`, `stats` e reason code.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Ogni requisito ha provenienza verificabile fino a riga e sezione del documento.
- [ ] La modalità a regole è completamente funzionante senza provider.
- [ ] Il fallimento o l'assenza del provider è osservabile in `stats.assist_status`.
- [ ] Nessuna proposta assistita non verificabile entra nel risultato.
- [ ] pytest e Ruff passano; nessun riferimento runtime a Sertor.

### Definition of Done

- [ ] Perimetro rispettato (nessun provider concreto, nessuna validazione).
- [ ] Test nuovi e F044 verdi; Ruff check/format senza errori.
- [ ] Contratti e decisione D1 documentati nell'esito.
- [ ] Nessun file generato o segreto nel commit; nessun commit/push senza approvazione di Hervé.

## 8. Verifiche obbligatorie

```powershell
uv run pytest -q
uv run ruff check src
uv run ruff format --check src
git status --short
git diff --check
```

Dichiarare esplicitamente ciò che non è stato verificato; riportare exit code.

## 9. Prompt operativo per GitHub Copilot Agent

```text
Implementa la feature F045 — Requirements Extractor di MonthasDevMind.

CONTESTO
- Epic: E09; modulo primario: monthasdevmind.specs.requirements (+ monthasdevmind.specs.assist)
- Dipendenze: F044 (obbligatoria), F009/F042/F043 (opzionali o iniettate)
- Python 3.13, uv, pytest, Ruff. Nessuna nuova dipendenza.
- Indipendenza da Sertor obbligatoria.

PRIMA DI MODIFICARE
1. Ispeziona il repository e verifica che F044 esista davvero; se manca, fermati e riferisci.
2. Controlla le decisioni D1 e D3 approvate nel README E09: interfaccia astratta senza provider concreto; non estenderle.
3. Presenta un piano breve.

REQUISITI
1. Estrazione a regole deterministica (it/en) con kind, priorità, ID stabili e SourceRef.
2. Quasi-duplicati segnalati, mai fusi; requisiti composti marcati.
3. Protocollo AssistProvider; modalità assistita opzionale con validazione delle proposte.
4. Fallback osservabile in stats.assist_status; nessun provider concreto.
5. Modelli frozen, JSON-compatible, schema_version.

TEST MINIMI
- Quelli della sezione 6 della specifica.

REGOLE
- Solo questa feature; standard library; nessuna rete; testo delle specifiche sempre trattato come dato non fidato.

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

**File:** `src/monthasdevmind/specs/requirements.py`, `specs/assist.py` (protocollo `AssistProvider`, decisione D1), comando `specs extract` in `cli_specs.py`. Test: `tests/test_specs_requirements.py` (57).

**Come decide le regole.** Un'unità di testo (voce di elenco, riga di tabella con una colonna di testo riconosciuta, frase di un paragrafo) è un requisito se contiene una formula normativa italiana o inglese, se dichiara un identificativo (`FR-1`, `REQ-001`) o se è una voce sotto una sezione di requisiti. Il tipo segue, nell'ordine: prefisso dell'identificativo, titolo della sezione più vicina, parole chiave del testo; altrimenti `unclassified`. Le parole chiave sono costanti in testa al modulo. La priorità è riconosciuta solo se dichiarata (`[Must]`, `priority: should`, colonna Priorità).

**Decisioni prese durante l'implementazione, da confermare:**

1. **D1.** `specs/assist.py` contiene solo il protocollo e i tipi di richiesta e risposta: nessun provider concreto, nessun SDK importato. La modalità assistita è spenta di default; la chiave `specs.assist` è fidata, quindi il file di progetto della cartella analizzata non può accenderla. La CLI non ha un provider: con `specs.assist` acceso dichiara `assist_status: unavailable` e lavora a regole.
2. **I duplicati esatti sono fusi** in un requisito solo che conserva tutte le provenienze (`refs`), anche fra documenti diversi; il conteggio è in `stats.duplicates_merged`. Per questo una collisione di ID può nascere solo da una collisione dell'hash: il suffisso `-2`, `-3` è provato forzandola.
3. **Il titolo di primo livello di un antenato non conta come sezione di requisiti.** È il titolo del documento («Estrattore di requisiti»): senza questa regola ogni elenco della scheda diventava un requisito.
4. **Un'etichetta di priorità non è una formula normativa**: «[Must]» dichiara una priorità e non rende composto il requisito.
5. **Gli identificativi che nominano standard non sono ID di requisito** (`SHA-256`, `UTF-8`, `ISO-8601`, `RFC-2119`).
6. Un insieme importato in modo incompleto dà un `RequirementSet` incompleto (`source_incomplete`).
7. Una risposta malformata del provider vale come fallimento (`assist_status: failed`), non come risultato vuoto. Il testo inviato esclude i blocchi di codice e passa dalla redazione dei segreti; le istruzioni sono una costante.
8. Per i documenti JSON la provenienza di un requisito è la chiave di primo livello che lo contiene, non la singola riga.

**Prova su dati reali:** `monthasdevmind specs extract --source docs/specifications` su questa repository estrae 880 requisiti dalle 58 schede (1166 ripetizioni fuse). Tre delle decisioni qui sopra (3, 4, 5) vengono dalla lettura a campione di quel risultato: i casi costruiti non le avevano mostrate.

**Guardie provate nei due versi:** provider mai chiamato da spento; proposta assistita accettata solo se il testo è nella sezione. Tolte dal codice, i test falliscono.

**Limiti residui:** i quasi-duplicati usano la somiglianza lessicale (Jaccard sulle parole), non gli embedding di F009. Un requisito composto è segnalato, non diviso. La divisione in frasi è a regole: una frase che continua dopo un punto con la minuscola resta unita alla precedente. Le lingue sono italiano e inglese.

**Verifiche eseguite il 2026-12-23** (contenitore `python:3.13-slim` senza rete, pytest 9 e Ruff):

| Comando | Esito |
|---|---|
| `pytest -q` (suite intera) | exit 0: 3598 passati, 193 saltati (gli stessi saltati di prima della modifica) |
| `ruff check src` | exit 0 |
| `ruff format --check src` | exit 0, 224 file già formattati |

**Approvazione umana:** in attesa. Il lavoro è in commit locali su un ramo di lavoro; nessun push.
