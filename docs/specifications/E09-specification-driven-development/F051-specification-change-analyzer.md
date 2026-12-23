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
| 2026-12-23 | 1.0 | Implementata, in attesa di revisione | Vedi «Esito implementazione». |

### Esito implementazione

**Stato:** implementata il 2026-12-23, in attesa di revisione dell'autore.

**File:** `src/monthasdevmind/specs/change.py`, comando `specs diff --before PERCORSO` in `cli_specs.py` (testo, `--json`, `--markdown`). Test: `tests/test_specs_change.py` (31) e `tests/test_specs_cli_s3.py`.

**Come funziona.** `--before` è la versione di prima, `--source` quella nuova. Le due versioni sono importate ed estratte con F044 e F045; la matrice di F049 è costruita sui requisiti di prima e sui sorgenti così come sono, senza registrare nulla. L'abbinamento va per passi, in ordine fisso: stesso identificativo (invariato, oppure modificato se cambiano tipo o priorità); stesso identificativo dichiarato, unico nelle due versioni (spostato se il testo è uguale, modificato se no); stesso testo normalizzato in un'altra sezione (spostato); somiglianza sui token almeno pari alla soglia, con un solo candidato migliore e reciproco (modificato). Due candidati entro il margine danno `ambiguous_match` da entrambi i lati, senza scegliere. Quel che resta è rimosso o aggiunto.

**Regole di gravità** (ognuna con il suo test):

| Cosa cambia | Gravità | Sicurezza |
|---|---|---|
| Un numero o una soglia | `breaking` | certa |
| La modalità (deve, non deve, dovrebbe, può) | `breaking` | certa |
| Requisito rimosso | `breaking` | certa |
| Nessuna parola di contenuto (maiuscole, punteggiatura) | `editorial` | certa |
| Solo tipo o priorità | `behavioral` | certa |
| Solo parole di condizione o di attore | `behavioral` | certa |
| Testo di prima intatto più una formula di esempio o nota | `clarification` | certa |
| Testo di prima intatto più una coda senza formula | `behavioral` | incerta |
| Contenuto tolto o sostituito | `breaking` | incerta |

**Decisioni prese durante l'implementazione, da confermare:**

1. **Nel dubbio vale la gravità più alta**, con `low_confidence: true`. Le regole leggono parole, non significato: una sostituzione di contenuto può essere un sinonimo, e il rapporto lo dice invece di indovinare.
2. **L'ambiguità ha una voce per lato**: il requisito di prima con i suoi candidati, e ogni candidato della versione nuova con i suoi. Così la somma per categoria coincide con l'unione dei due insiemi.
3. **Un testo che continua l'altro è lo stesso requisito** anche sotto la soglia, se la coda non è più lunga del testo e il testo ha almeno cinque parole. Regola aggiunta dopo la lettura sui dati veri: un esempio aggiunto a una frase corta scendeva a 0,79 e risultava «rimosso più aggiunto».
4. **Impatto:** requisiti modificati, rimossi o ambigui. I loro collegamenti sono *proposti* come obsoleti nel rapporto, il deposito di F049 non è toccato. Funzionalità e componenti sono confermati; simboli e test sono `confirmed` da collegamento dichiarato o verificato, `possible` da collegamento dedotto.
5. **Senza matrice** l'impatto è `unknown` e il rapporto è incompleto. Con ingressi parziali il rapporto è incompleto e il comando esce con 7.
6. **Uscita del comando:** 0 solo se il rapporto è completo e non c'è nulla da decidere a mano (voci ambigue o incerte).

**Prova su dati reali** (le 58 schede di questa repository):

- Versione di due unioni fa contro l'attuale: 882 requisiti prima, 884 dopo, 2 aggiunti (le righe degli esiti compilati), 882 invariati, nessun falso modificato. Con una versione più vecchia: 877 contro 884, 7 aggiunti.
- Copia delle schede con 30 righe vere ritoccate a mano in sei schede (modalità, coda, rimozione, punteggiatura, esempio): la lettura riga per riga ha mostrato il difetto della decisione 3, poi corretto.
- La stessa lettura mostra un limite che resta: i requisiti ripetuti uguali in molte schede sono fusi da F045 in uno solo. Ritoccarne una copia fa nascere un requisito nuovo (`added`) mentre l'originale resta dov'è nelle altre schede (`unchanged` o `moved`): è corretto rispetto ai dati, ma chi legge non vede «modificato».

**Guardie provate nei due versi** (tolte dal codice una alla volta, i test falliscono): ambiguità risolta a caso, soglia ignorata, cambio di modalità e di numero non `breaking`, impatto dedotto dato per confermato, matrice assente letta come nessun impatto, ingresso parziale dato per completo.

**Limiti residui, dichiarati:**

- **L'analisi d'impatto sul codice (F016) non è collegata alla riga di comando.** L'analizzatore accetta un adattatore e lo usa (provato con uno finto, compreso il caso in cui fallisce: `code_impact_status: unknown`), ma `specs diff` non glielo passa: l'impatto arriva ai simboli e ai test collegati, non a chi li chiama.
- **Il rilevamento delle modifiche (F005) non è usato**: le due versioni si indicano a mano con due percorsi.
- Su questa repository nessun requisito ha collegamenti dichiarati verso il codice, quindi l'impatto reale si ferma a funzionalità e componenti.
- La somiglianza è sui token: due requisiti scritti con parole diverse ma dello stesso significato risultano rimosso più aggiunto.

**Verifiche eseguite il 2026-12-23** (contenitore `python:3.13-slim` senza rete, pytest 9 e Ruff):

| Comando | Esito |
|---|---|
| `pytest -q` (suite intera) | exit 0: 3981 passati, 193 saltati (gli stessi saltati di prima della modifica) |
| `ruff check src` | exit 0 |
| `ruff format --check src` | exit 0, 252 file già formattati |

**Revisione indipendente del 2026-12-23.** Una revisione ostile, fatta da chi non ha scritto il codice, ha riprodotto 11 difetti su questa funzionalità (5 gravi, 6 medi). Corretti 10, ciascuno con un test nei due versi:

- «editoriale certo» è ora solo ciò che lascia le parole uguali e nello stesso ordine; un cambio di preposizione o congiunzione, uno scambio di ordine, una maiuscola dentro un'unità di misura danno `behavioral` incerto, cioè da decidere a mano;
- un simbolo di confronto, un segno o un'unità cambiati danno `breaking` incerto; una negazione aggiunta o tolta dà `breaking` certo;
- una coda introdotta da parentesi, «cioè» o «nota» che contiene una condizione, un'eccezione o una negazione dà `behavioral` incerto; resta `clarification` certa solo l'esempio annunciato come tale;
- un requisito spostato che cambia tipo (per esempio diventa un'assunzione) va deciso a mano; uno spostato che cambia identificativo entra nell'impatto con i suoi collegamenti;
- due identificativi dichiarati scambiati fra loro risultano modificati, e i criteri che li nominano tornano fra le verifiche da ripetere;
- un sorgente non leggibile rende l'analisi incompleta con l'avviso `sources_incomplete`.

Resta aperto un difetto medio: credenziali in forme che il riconoscitore comune di segreti non conosce (`DB_PASSWORD=`, `client_secret=`, URL con password) compaiono nell'estratto. La correzione appartiene al riconoscitore comune. Limite osservato sulle specifiche vere: una frase ripetuta identica in più schede e ritoccata in una sola risulta «aggiunta», perché il testo di prima esiste ancora altrove.

Verifica dopo le correzioni: suite intera 4040 passati e 193 saltati, `ruff check` e `ruff format --check` puliti; gli script della revisione rilanciati uno per uno sul codice corretto.

**Approvazione umana:** in attesa. Il lavoro è in commit locali su un ramo di lavoro; nessun push.
