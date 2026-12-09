# F046 — Requirements Validator

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.specs.validation`
> **Livello di autonomia massimo:** L0 (sola lettura)
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Valutare la qualità di un `RequirementSet` ([F045](F045-requirements-extractor.md)): individuare ambiguità, contraddizioni, lacune, requisiti non verificabili e duplicati, producendo un report con evidenze e domande per l'autore della specifica.

### Obiettivi funzionali

- Segnalare linguaggio ambiguo, requisiti non testabili e termini non definiti.
- Individuare contraddizioni candidate tra coppie di requisiti.
- Individuare lacune (es. requisito senza criterio di accettazione, attore non definito, errore non specificato).
- Produrre domande di chiarimento ordinate per gravità.

### Risultato osservabile

- Un `ValidationReport` con `findings` tipizzati, evidenze (`SourceRef`), gravità e stato complessivo `ready` | `needs_clarification` | `blocked`.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**.

### In scope

- Controlli deterministici (regole e lessici it/en configurabili).
- Rilevamento di contraddizioni **candidate** con regole: stessa entità/azione con modalità opposte (deve / non deve), valori numerici o soglie discordanti, vincoli mutuamente esclusivi dichiarati.
- Verificabilità: requisiti senza criterio misurabile ("veloce", "facile", "adeguato").
- Controllo di coerenza interna: ID espliciti duplicati, riferimenti a requisiti inesistenti.
- Ricerca di contesto opzionale via [F011](../E02-knowledge-engine/F011-hybrid-search.md) per termini non definiti.
- Analisi assistita opzionale tramite `AssistProvider`.

### Fuori scope

- Correzione automatica o riscrittura delle specifiche.
- Dimostrazione formale di coerenza: i risultati sono segnalazioni, non prove.
- Validazione dell'implementazione ([F052](F052-acceptance-validation.md)).

### Dipendenze

| Feature | Uso |
|---|---|
| [F045](F045-requirements-extractor.md) | `RequirementSet`, `Requirement`, `AssistProvider`. |
| [F011 — Hybrid Search](../E02-knowledge-engine/F011-hybrid-search.md) | Opzionale: contesto per termini non definiti nel glossario/corpus. |
| [F042](../E08-developer-experience/F042-configuration-manager.md) | Lessici, soglie e opt-in assistito. |
| [F043](../E08-developer-experience/F043-observability-logs.md) | Eventi senza testo. |

### Vincoli trasversali

Principi del [README delle specifiche](../README.md) e convenzioni del [README E09](README.md).

## 3. Requisiti funzionali

### Input

- `RequirementSet`; `ValidationOptions` (lessici, `severity_overrides`, `assist: bool=False`, `max_findings` default 1000, `glossary: tuple[str, ...] = ()`).

### Comportamenti obbligatori

1. FR-1: ogni `Finding` ha `finding_id` stabile, `category`, `severity`, `requirement_ids`, `evidence: tuple[SourceRef, ...]`, `message` (testo fisso da catalogo), `suggested_question` e `origin`.
2. FR-2: categorie: `ambiguity`, `contradiction_candidate`, `gap`, `untestable`, `undefined_term`, `duplicate`, `inconsistent_reference`.
3. FR-3: gravità: `blocker`, `major`, `minor`, `info`. Una contraddizione candidata con alta confidenza di regola è `blocker`; con bassa confidenza `major` con `confidence="low"`.
4. FR-4: stato complessivo: `blocked` se esiste un `blocker`; `needs_clarification` se esistono `major`; altrimenti `ready`. Se la validazione è incompleta (`complete=False`) lo stato non può essere `ready`: è `unknown`.
5. FR-5: ogni finding rinvia a evidenze reali; nessun finding senza `SourceRef`.
6. FR-6: i controlli sono funzioni pure registrate in un registro ordinato; ogni regola ha ID (`VAL-AMB-001`…) e può essere disabilitata da configurazione, e la disabilitazione è riportata nel report.
7. FR-7: ordinamento dei finding: gravità, categoria, ID del primo requisito, `finding_id`.
8. FR-8: un risultato assistito è marcato `origin="assisted"` e non può innalzare da solo lo stato a `blocked`; può solo aggiungere `needs_review`.
9. FR-9: input vuoto → report `unknown` con finding `gap` "nessun requisito", non `ready`.

### Invarianti

- Un'assenza di finding indica "nessun problema rilevato dalle regole attive", non correttezza provata: il report elenca le regole eseguite e quelle disabilitate.
- Determinismo in modalità a regole.

## 4. Contratti tecnici

### Modulo e componenti

- `monthasdevmind.specs.validation`: `RequirementsValidator`, `ValidationReport`, `Finding`, `FindingCategory`, `Severity`, `ValidationOptions`, `ValidationRule` (Protocol).

```python
@dataclass(frozen=True)
class Finding:
    finding_id: str
    rule_id: str
    category: FindingCategory
    severity: Severity
    requirement_ids: tuple[str, ...]
    evidence: tuple[SourceRef, ...]
    message: str
    suggested_question: str | None
    confidence: str = "high"      # "high" | "low"
    origin: str = "rule"
    needs_review: bool = False

@dataclass(frozen=True)
class ValidationReport:
    status: str                    # "ready" | "needs_clarification" | "blocked" | "unknown"
    findings: tuple[Finding, ...]
    rules_run: tuple[str, ...]
    rules_disabled: tuple[str, ...]
    complete: bool
    schema_version: int = 1

class RequirementsValidator:
    def __init__(self, options: ValidationOptions | None = None, *,
                 rules: Sequence[ValidationRule] | None = None,
                 search=None, assist: AssistProvider | None = None) -> None: ...
    def validate(self, requirements: RequirementSet) -> ValidationReport: ...
```

- `finding_id = "FND-" + sha256(rule_id + sorted(requirement_ids))[:10]`.
- `search` è un oggetto iniettato compatibile con F011; se assente, `undefined_term` è valutato solo contro `glossary`.

### Contratto di output

- `ValidationReport` JSON-compatible, con elenco di domande aggregato per gravità.

### Compatibilità

- Aggiungere nuove regole non cambia gli ID delle esistenti.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Una regola che solleva eccezione non interrompe le altre: produce un finding `info` `rule_failed` e `complete=False`.
- Provider assistito non disponibile → fallback a regole, stato riportato.
- `max_findings` superato → report troncato con `complete=False` e conteggio dei finding omessi.

### Sicurezza e privacy

- Nessun accesso a filesystem o rete diretto; la ricerca F011 passa per l'oggetto iniettato e la sua policy.
- I messaggi dei finding provengono da un catalogo fisso; le citazioni di testo sono limitate (≤ 200 caratteri) e passano per redazione di segreti.
- Contenuto assistito trattato come dato non fidato (vedi F045).

## 6. Piano di test

### Test unitari

- [ ] Ogni regola con casi positivo, negativo e limite (it/en).
- [ ] Contraddizione deve/non deve, soglie numeriche discordanti, falsi positivi noti.
- [ ] Stato complessivo in tutti i rami, incluso `unknown`.
- [ ] Stabilità di `finding_id`; ordinamento.
- [ ] Regola disabilitata riportata; regola con eccezione isolata.

### Test di integrazione

- [ ] Pipeline F044 → F045 → F046 su specifica con ambiguità e contraddizioni note: attesi finding precisi con `SourceRef` corretti.
- [ ] Specifica pulita → `ready` con elenco delle regole eseguite.
- [ ] Provider assistito fake: non può produrre `blocked` da solo.
- [ ] `max_findings` e `complete=False`.
- [ ] Idempotenza (JSON identico).

### Qualità dei test

- Verificare `rule_id`, severità, evidenze e stato; nessuna rete.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Ogni finding è tracciabile a requisiti e righe sorgente.
- [ ] Stato `ready` mai emesso con validazione incompleta o input vuoto.
- [ ] Le contraddizioni sono presentate come *candidate*, con confidenza.
- [ ] Il report dichiara regole eseguite e disabilitate.
- [ ] pytest e Ruff passano; nessun riferimento a Sertor.

### Definition of Done

- [ ] Perimetro rispettato; nessuna riscrittura automatica.
- [ ] Test nuovi e F044/F045 verdi; Ruff senza errori.
- [ ] Catalogo regole documentato.
- [ ] Nessun file generato o segreto nel commit; nessun commit/push senza approvazione.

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
Implementa la feature F046 — Requirements Validator di MonthasDevMind.

CONTESTO
- Epic: E09; modulo primario: monthasdevmind.specs.validation
- Dipendenze: F045 (obbligatoria); F011/F042/F043 opzionali o iniettate
- Python 3.13, uv, pytest, Ruff. Nessuna nuova dipendenza. Indipendenza da Sertor.

PRIMA DI MODIFICARE
1. Ispeziona il repository; verifica che F044 e F045 esistano. Se mancano, fermati.
2. Presenta un piano breve.

REQUISITI
1. Registro di regole pure con ID stabili; categorie e gravità della specifica.
2. Contraddizioni solo come "candidate" con confidenza.
3. Stato complessivo ready/needs_clarification/blocked/unknown; mai ready se incompleto o vuoto.
4. Isolamento degli errori di regola; troncamento osservabile.
5. Analisi assistita opzionale che non può produrre blocked da sola.

TEST MINIMI
- Quelli della sezione 6.

REGOLE
- Solo questa feature; nessuna riscrittura delle specifiche; standard library; nessuna rete.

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
