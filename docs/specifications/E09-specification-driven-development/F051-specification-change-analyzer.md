# F051 — Specification Change Analyzer

> **Epic:** E09 — Specification-Driven Application Development
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.specs.change`
> **Livello di autonomia massimo:** L0 (sola lettura)
> **Versione specifica:** 1.0
> **Ultimo aggiornamento:** 2026-12-09

## 1. Obiettivo e risultato atteso

Confrontare due versioni di una specifica e determinare **quali requisiti sono cambiati**, quali feature, componenti, simboli e test ne sono impattati, e quali evidenze di accettazione devono essere rieseguite.

### Obiettivi funzionali

- Individuare requisiti aggiunti, rimossi, modificati, spostati e invariati tra due versioni.
- Classificare la modifica (`editorial`, `clarification`, `behavioral`, `breaking`) con regole dichiarate.
- Propagare l'impatto lungo la matrice di tracciabilità ([F049](F049-requirements-traceability.md)).
- Produrre un `ChangeImpactReport` con azioni consigliate (non eseguite).

### Risultato osservabile

- Un `SpecDiff` per requisito e un `ChangeImpactReport` con elementi impattati, link da invalidare e verifiche da ripetere.

## 2. Stato, perimetro e dipendenze

### Stato

**Da implementare**.

### In scope

- Confronto fra due `SpecificationSet` importati con [F044](F044-specification-importer.md) e i relativi `RequirementSet` ([F045](F045-requirements-extractor.md)).
- Abbinamento dei requisiti: prima per ID esplicito o `requirement_id` identico, poi per similarità lessicale con soglia, con candidati ambigui riportati e non risolti.
- Rilevamento di rinomina/spostamento di sezioni senza cambiamento di testo.
- Impatto su feature, componenti e codice tramite tracciabilità e, se disponibile, analisi d'impatto ([F016](../E03-code-intelligence/F016-change-impact-analysis.md)).
- Integrazione opzionale con il rilevamento modifiche del repository ([F005](../E01-repository-intelligence/F005-repository-change-detection.md)) per sapere quali file di specifica sono cambiati.

### Fuori scope

- Applicazione delle modifiche al codice ([F032](../E07-autonomous-development/F032-change-proposal-generator.md)).
- Merge o risoluzione di conflitti fra specifiche.
- Aggiornamento automatico dei link di tracciabilità: sono proposti, non scritti.

### Dipendenze

| Feature | Uso |
|---|---|
| [F044](F044-specification-importer.md), [F045](F045-requirements-extractor.md) | Versioni confrontate e requisiti con ID/hash. |
| [F049](F049-requirements-traceability.md) | Propagazione dell'impatto e invalidazione proposta dei link. |
| [F005 — Repository Change Detection](../E01-repository-intelligence/F005-repository-change-detection.md) | Opzionale: file di specifica modificati. |
| [F016 — Change Impact Analysis](../E03-code-intelligence/F016-change-impact-analysis.md) | Opzionale: dal simbolo collegato all'impatto sul codice. |

### Vincoli trasversali

Principi del [README delle specifiche](../README.md) e convenzioni del [README E09](README.md).

## 3. Requisiti funzionali

### Input

- `before: RequirementSet`, `after: RequirementSet`, `TraceabilityMatrix` corrente, `ChangeOptions` (`similarity_threshold` default 0.8, `ambiguity_margin` default 0.05).

### Comportamenti obbligatori

1. FR-1: ogni requisito ha uno `change_type` tra `added`, `removed`, `modified`, `moved`, `unchanged`, `ambiguous_match`.
2. FR-2: l'abbinamento è deterministico e a tre passi: ID identico; testo normalizzato identico in altra sezione (`moved`); similarità ≥ soglia con miglior candidato unico. Se due candidati differiscono per meno di `ambiguity_margin`, il risultato è `ambiguous_match` e richiede decisione umana.
3. FR-3: la classificazione di severità usa regole: modifica di numeri/soglie, inversione di modalità (deve ↔ non deve) o rimozione di un vincolo → `breaking`; cambio di condizioni o attori → `behavioral`; sola riformulazione senza variazione di token significativi → `editorial`; aggiunta di esempi o chiarimenti → `clarification`. In caso di incertezza vale la severità più alta e il flag `low_confidence`.
4. FR-4: ogni requisito `modified`, `removed` o `ambiguous_match` impatta i link del requisito, che sono marcati `proposed_stale` nel report (non modificati in F049).
5. FR-5: l'impatto è calcolato transitivamente: requisito → feature → componenti → simboli → test; gli elementi raggiungibili solo tramite link `inferred` sono indicati come `possible`, non `confirmed`.
6. FR-6: un requisito `added` senza feature pianificata è un'`unplanned_addition`.
7. FR-7: il report elenca le verifiche di accettazione da ripetere ([F052](F052-acceptance-validation.md)) con motivazione.
8. FR-8: se manca la matrice di tracciabilità o un input, l'impatto è `unknown` e il report è `complete=False`; non si deduce "nessun impatto".
9. FR-9: ordinamento deterministico per `change_type`, severità e ID.

### Invarianti

- La somma dei requisiti per categoria coincide con l'unione dei due insiemi.
- Nessuna modifica è classificata `unchanged` se il testo normalizzato differisce.
- L'analisi non modifica specifiche, tracciabilità né repository.

## 4. Contratti tecnici

### Modulo e componenti

- `monthasdevmind.specs.change`: `SpecificationChangeAnalyzer`, `SpecDiff`, `RequirementChange`, `ChangeImpactReport`, `ImpactedItem`, `ChangeOptions`, `ChangeSeverity`, `ChangeAnalysisError`.

```python
class ChangeSeverity(StrEnum):
    EDITORIAL = "editorial"; CLARIFICATION = "clarification"
    BEHAVIORAL = "behavioral"; BREAKING = "breaking"

@dataclass(frozen=True)
class RequirementChange:
    change_type: str
    before_id: str | None
    after_id: str | None
    severity: ChangeSeverity | None
    low_confidence: bool
    candidates: tuple[str, ...] = ()
    refs: tuple[SourceRef, ...] = ()

@dataclass(frozen=True)
class ImpactedItem:
    target_kind: str          # "feature" | "component" | "symbol" | "test"
    target_ref: str
    confidence: str           # "confirmed" | "possible"
    via_requirement_ids: tuple[str, ...]

@dataclass(frozen=True)
class ChangeImpactReport:
    changes: tuple[RequirementChange, ...]
    impacted: tuple[ImpactedItem, ...]
    proposed_stale_link_ids: tuple[str, ...]
    acceptance_to_rerun: tuple[str, ...]
    unplanned_additions: tuple[str, ...]
    complete: bool
    schema_version: int = 1

class SpecificationChangeAnalyzer:
    def __init__(self, options: ChangeOptions | None = None, *, impact=None) -> None: ...
    def analyze(self, before: RequirementSet, after: RequirementSet,
                matrix: TraceabilityMatrix | None) -> ChangeImpactReport: ...
```

- `impact` è un adapter opzionale iniettato per F016.

### Contratto di output

- JSON-compatible; Markdown di sintesi derivato dal modello.

### Compatibilità

- Non modifica `RequirementSet` né `TraceabilityMatrix` (immutabili).

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- `ambiguous_match` e `low_confidence` richiedono revisione umana e sono sempre visibili.
- Input con `schema_version` incompatibile → `ChangeAnalysisError(reason_code="schema_mismatch")`.
- Adapter F016 non disponibile → impatto sul codice `unknown`, non assente.

### Sicurezza e privacy

- Solo lettura su modelli già importati in modo sicuro; nessun accesso diretto al filesystem.
- Le citazioni nel report sono troncate e redatte; nessun contenuto integrale nei log.
- Il report non innesca azioni: qualsiasi aggiornamento di codice o link passa da F032/F036.

## 6. Piano di test

### Test unitari

- [ ] Abbinamento per ID, per spostamento e per similarità; soglia e margine di ambiguità.
- [ ] Classificazione: soglia numerica cambiata → `breaking`; riformulazione → `editorial`; inversione deve/non deve → `breaking`.
- [ ] Incertezza → severità più alta con `low_confidence`.
- [ ] Invarianti di partizione (nessun requisito perso o duplicato).
- [ ] Determinismo e ordinamento.

### Test di integrazione

- [ ] F044 → F045 su due versioni di una specifica in `tmp_path`: report atteso.
- [ ] Con matrice di tracciabilità fake: propagazione a feature/simboli/test e `possible` per link `inferred`.
- [ ] Matrice assente → `complete=False`, impatto `unknown`.
- [ ] Adapter F016 fake indisponibile.
- [ ] Nessuna mutazione degli input (confronto di serializzazione prima/dopo).

### Qualità dei test

- Casi coppia-prima/dopo espliciti; asserzioni su `change_type`, severità e insiemi impattati.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Ogni modifica semantica è classificata o marcata ambigua; nessun silenzio.
- [ ] Impatto `confirmed` solo da link dichiarati o verificati.
- [ ] Input mancanti producono `unknown`/`complete=False`, non "nessun impatto".
- [ ] Nessuna mutazione di input o repository.
- [ ] pytest e Ruff passano; nessun riferimento a Sertor.

### Definition of Done

- [ ] Perimetro rispettato (analisi, non applicazione).
- [ ] Test nuovi e di regressione verdi; Ruff senza errori.
- [ ] Regole di classificazione documentate e testate.
- [ ] Nessun file generato nel commit; nessun commit/push senza approvazione.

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
Implementa la feature F051 — Specification Change Analyzer di MonthasDevMind.

CONTESTO
- Epic: E09; modulo primario: monthasdevmind.specs.change
- Dipendenze: F044, F045, F049 (obbligatorie); F005/F016 tramite adapter iniettati
- Python 3.13, uv, pytest, Ruff. Nessuna nuova dipendenza. Indipendenza da Sertor.

PRIMA DI MODIFICARE
1. Ispeziona il repository; verifica F044, F045, F049. Se mancano, fermati.
2. Presenta un piano breve.

REQUISITI
1. Abbinamento deterministico a tre passi con ambiguous_match.
2. Classificazione editorial/clarification/behavioral/breaking con regole dichiarate e low_confidence.
3. Propagazione dell'impatto via tracciabilità; confirmed vs possible.
4. Input mancanti → unknown/complete=False.
5. Nessuna modifica di input, tracciabilità o repository.

TEST MINIMI
- Quelli della sezione 6.

REGOLE
- Solo questa feature; standard library; nessuna rete; non applicare modifiche.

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
