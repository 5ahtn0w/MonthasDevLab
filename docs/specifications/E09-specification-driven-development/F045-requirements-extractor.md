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

### Esito implementazione

Da compilare dopo l'implementazione con file modificati, decisioni, test, risultati, limiti residui e approvazione umana.
