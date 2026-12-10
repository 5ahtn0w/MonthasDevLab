# F009 — Embedding Provider

> **Epic:** E02 — Knowledge Engine
> **Stato atteso:** Da implementare
> **Modulo primario:** `monthasdevmind.knowledge.embeddings`
> **Versione specifica:** 1.1
> **Ultimo aggiornamento:** 2026-12-10

## 1. Obiettivo e risultato atteso

Definire un'astrazione per generare vettori e un provider locale deterministico V1. Il trasporto cloud è rinviato.

### Risultato osservabile

- Vettori unitari binary64 con identità completa dello spazio e digest dell'input esatto.
- `embed_texts(texts) -> list[EmbeddingVector]` preserva ordine e cardinalità.

## 2. Stato, perimetro e dipendenze

### Stato

**APPROVED**: P2-01–P2-08 nel [contratto condiviso E02 v1.0](E02-SHARED-CONTRACT.md), fonte normativa per F008/F009. F009 resta **da implementare**; comportamento e piattaforme **NOT VERIFIED**.

### In scope

- ABC indipendente dal vendor e registry di spazi esatti.
- Provider hash locale deterministico per test e funzionamento offline; non dichiararlo semanticamente equivalente a un modello.
- Normalizzare vettori secondo contratto documentato.
- Rifiutare NaN, infinito e dimensioni incoerenti.
- Batch sequenziali e risultato tutto-o-errore; nessuna cache persistente.
- Contratto passivo di spazio, vettore e codec riusabile da F008.
- Nessuna dipendenza da Sertor.

### Fuori scope

- Addestramento o garanzia di qualità semantica del provider hash. **DEFERRED**: trasporto cloud, SDK, discovery, segreti e integrazione di configurazione F042.

### Dipendenze

- [F006 — Text Chunker](F006-text-chunker.md)
- [F008 — Knowledge Store](F008-knowledge-store.md) è consumatore del contratto passivo, non dipendenza runtime del provider.
- [F042 — Configuration Manager](../E08-developer-experience/F042-configuration-manager.md) è un'integrazione futura, non prerequisito V1.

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

- Sequenza di testi e configurazione provider.
- Dimensione vettore, model/provider ID e batch size.

### Comportamenti obbligatori

- Applicare esattamente algoritmo, identità, codec e limiti del [contratto condiviso E02, §4 e §6](E02-SHARED-CONTRACT.md#4-f009--api-identità-e-codec-v1). La stringa vuota è un input valido, mentre una sequenza vuota non invoca il provider.
- Convalidare interamente chiamata e output; nessun successo parziale, retry o cambio di provider implicito.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Modulo e componenti

- Modulo primario: `monthasdevmind.knowledge.embeddings`
- Componenti: `EmbeddingProvider`, `DeterministicHashProvider` e `ProviderRegistry`; tipi `EmbeddingSpace` e `EmbeddingVector` nel modulo passivo `monthasdevmind.knowledge.embedding_contract`, riesportati da F009.
- I modelli immutabili espongono la serializzazione versionata del contratto condiviso.
- Le dipendenze infrastrutturali sono iniettate tramite costruttore o factory per consentire test con fake.

### Contratto di output

- `embed_texts(texts) -> list[EmbeddingVector]` preserva ordine e cardinalità e restituisce vettori validati o un errore tipizzato. L'identità completa dello spazio identifica la compatibilità; la sola dimensione non basta.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Usare la tassonomia del [contratto condiviso E02, §7](E02-SHARED-CONTRACT.md#7-sicurezza-autorizzazione-ed-errori); nessun fallback silenzioso. Conservare solo cause tecniche sicure.
- Non usare `except Exception: pass`; ogni soppressione deve essere mirata, motivata e osservabile.
- Timeout, cancellation e indisponibilità devono avere stati distinti quando applicabili.

### Sicurezza e privacy

- Il testo resta locale in V1: nessun trasporto cloud, I/O di rete o lettura di segreti. Non registrare testo, hash, vettori o credenziali.
- Il provider non legge repository e non muta lo store; autorizzazione di sorgente e mutazione appartengono al chiamante e a F008.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Determinismo e dimensione provider hash.
- [ ] Ordine e cardinalità batch.
- [ ] Input vuoto.
- [ ] NaN/dimensione errata da fake provider.
- [ ] Cache key e differenze fra modelli.
- [ ] Timeout/errore provider simulato.
- [ ] Test di regressione delle feature dipendenti direttamente interessate.
- [ ] Test con filesystem/clock/processi/provider sostituiti da fixture o fake: nessun accesso esterno non deterministico.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Il sistema funziona offline col provider locale.
- [ ] Nessun fallback cambia provider senza evidenza.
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
Implementa F009 solo dopo autorizzazione, seguendo il contratto condiviso
E02-SHARED-CONTRACT.md v1.0 come fonte normativa.

CONTESTO
- Epic: E02 — Knowledge Engine
- Modulo primario: monthasdevmind.knowledge.embeddings
- Dipendenze funzionali: nessun runtime F008/F042; preservare il confine con i chunk F006.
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
1. Implementa il modulo passivo e il provider locale con algoritmo, codec e identità esatti.
2. Applica preflight, limiti e validazione tutto-o-errore a batch sequenziali.
3. Nessun trasporto cloud, SDK opzionale, dipendenza da Sertor o fallback implicito.

TEST MINIMI
- Determinismo e dimensione provider hash.
- Ordine e cardinalità batch.
- Input vuoto.
- NaN/dimensione errata da fake provider.
- Cache key e differenze fra modelli.
- Timeout/errore provider simulato e matrice del contratto condiviso; nessun servizio esterno.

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
| 2026-12-10 | 1.1 | Contratto condiviso approvato | Allineamento a P2-01–P2-08; nessuna implementazione. |

### Esito implementazione

Da compilare dopo l’implementazione con: file modificati, decisioni, test eseguiti, risultati, limiti residui e approvazione umana. Questa sezione non deve essere precompilata con risultati presunti.
