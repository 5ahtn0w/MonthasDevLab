# MVP-PARALLEL-02: risposta iniziale

- **Direttiva:** MVP-PARALLEL-02, sezione 11
- **Tipo:** DOC-ONLY. Nessun codice, test o workflow modificato; nessun test eseguito.
- **Repository / base:** MonthasDevLab, `main` @ `2767342349207ab62a8403dc712060b4327a7c42`
- **Data:** 2027-01-02
- **Metodo:** lettura statica di codice, schede, registro e rami; storico dei workflow letto da GitHub
- **Stato:** PROPOSTA, in attesa dell'approvazione del proprietario. Nessuna implementazione avviata.
- **Pubblicazione:** decisa dal contributore che ha ricevuto la direttiva, solo per questo documento e su ramo dedicato. Non è un'approvazione del proprietario e non autorizza nessuna delle voci della sezione 6.

## Sintesi

Il Lab contiene codice per tutte le 52 funzionalità: **48 sono `IMPLEMENTED_CANDIDATE` e 4 `PARTIAL`** (F012, F038, F040, F050). **Nessuna è `IMPLEMENTED_AND_VERIFIED`**: la suite risulta verde, ma manca una verifica indipendente contro i criteri di ogni scheda.

L'MVP non è frenato da funzioni mancanti, ma dal primo passo del flusso: l'indice persistente. Ha quattro problemi aperti (IDX-001..004) e un contratto CLI non deciso (OD-10). Proponiamo di partire da lì e dalla classificazione dei test, senza la quale nessuna correzione può essere provata secondo D1 e D2.

## 1. Inventario delle capacità MVP

### Evidenza disponibile

| Evidenza | Livello | Limite |
|---|---|---|
| Codice presente in `main` | IMPLEMENTED | Percorsi verificati uno per uno |
| Suite su Linux, Windows e macOS: run `51945502072` del 2026-12-26 su `c650788`, tre job verdi | TESTED, a livello di suite | I sorgenti, `pyproject.toml` e `uv.lock` sono identici a `main` di oggi. I log non erano disponibili alla lettura: numero di prove passate e saltate UNKNOWN |
| Run falliti `51586956163`, `51663488715`, `51815937925` | Osservato | Linux e Windows verdi, macOS annullato dopo circa 15 minuti in tutti e tre. Causa UNKNOWN: log non disponibili e nessun limite dichiarato nel workflow di allora |
| Conteggio delle prove per funzionalità | Statico | Funzioni `test_` nei file indicati, non prove eseguite; un file può servire più schede |
| `main` da `2767342` | Nessuna prova ospitata | DENY-ALL voluto, invariato |

Le schede F010 e F011 si dichiarano `VERIFIED` su Windows: è evidenza riportata, che qui non è stata riprodotta.

### Le 52 funzionalità

Qualifica, uguale per tutte le righe: **NOT QUALIFIED**. Le dipendenze sono ricavate da schede e codice (INFERRED). I moduli sono relativi a `src/monthasdevmind/`, le prove a `src/monthasdevmind/tests/`.

| ID | Funzionalità | Classe | Moduli principali | Prove (funzioni) | Dipende da | Note |
|---|---|---|---|---|---|---|
| F001 | Repository Scanner | IMPLEMENTED_CANDIDATE | `knowledge/scanner.py` | `test_scanner.py` (3) | F004 | — |
| F002 | File Metadata Extraction | IMPLEMENTED_CANDIDATE | `knowledge/scanner.py`, `knowledge/models.py` | `test_scanner.py` (3) | F001 | — |
| F003 | Content Reader | IMPLEMENTED_CANDIDATE | `knowledge/reader.py`, `knowledge/protected_io.py` | `test_reader.py`, `test_protected_io.py` (59) | F004 | — |
| F004 | File Filtering & Security | IMPLEMENTED_CANDIDATE | `knowledge/policy.py`, `knowledge/policy_fingerprint.py` | `test_policy.py`, `test_policy_fingerprint.py`, `test_policy_integration.py` (134) | — | Gap G-04 aperto |
| F005 | Repository Change Detection | IMPLEMENTED_CANDIDATE | `knowledge/changes.py`, `knowledge/change_orchestrator.py`, `knowledge/comparison.py`, `knowledge/state_store.py`, `knowledge/snapshot.py` | `test_changes.py`, `test_change_orchestrator.py`, `test_change_detection_e2e.py` (87) | F001, F003, F004 | — |
| F006 | Text Chunker | IMPLEMENTED_CANDIDATE | `knowledge/chunking/text.py` | `test_chunking_text.py` (98) | F003 | — |
| F007 | Code-Aware Chunker | IMPLEMENTED_CANDIDATE | `knowledge/chunking/code.py` | `test_code_chunking.py` (52) | F006 | — |
| F008 | Knowledge Store | IMPLEMENTED_CANDIDATE | `knowledge/store/_sqlite.py`, `knowledge/store/_storage.py` | `test_knowledge_store_models.py`, `test_knowledge_store_sqlite.py` (57) | F003 | — |
| F009 | Embedding Provider | IMPLEMENTED_CANDIDATE | `knowledge/embeddings.py`, `knowledge/embeddings_ollama.py` | `test_embeddings.py`, `test_embedding_contract.py` (53) | — | Richiede Ollama locale a runtime |
| F010 | Semantic Search | IMPLEMENTED_CANDIDATE | `knowledge/search/semantic.py` | `test_semantic_search_integration.py`, `test_semantic_search_ranking.py` (48) | F008, F009 | — |
| F011 | Hybrid Search | IMPLEMENTED_CANDIDATE | `knowledge/search/hybrid.py` | `test_hybrid_search_integration.py`, `test_hybrid_search_fusion.py` (33) | F008, F010 | OD-4 aperta (limiti di ricerca) |
| F012 | Incremental Indexing | PARTIAL | `knowledge/indexing/_alpha_pipeline.py` | `test_incremental_indexing_alpha_pipeline.py`, `test_incremental_indexing_integrated_dry_run.py` (28) | F001–F009 | Solo dry-run Alpha; Phase B e broker Windows sono BLOCKED (riga X-02) |
| F013 | Symbol Extraction | IMPLEMENTED_CANDIDATE | `intelligence/symbols.py`, `intelligence/javascript.py` | `test_intelligence_symbols.py`, `test_intelligence_javascript.py` (18) | F003 | JS/TS euristico |
| F014 | Dependency Analyzer | IMPLEMENTED_CANDIDATE | `intelligence/dependencies.py` | `test_intelligence_dependencies.py` (11) | F013 | — |
| F015 | Code Graph | IMPLEMENTED_CANDIDATE | `intelligence/graph.py` | `test_intelligence_graph.py` (8) | F013, F014 | — |
| F016 | Change Impact Analysis | IMPLEMENTED_CANDIDATE | `intelligence/impact.py` | `test_intelligence_impact.py` (10) | F015 | — |
| F017 | Code Quality Analyzer | IMPLEMENTED_CANDIDATE | `intelligence/quality.py` | `test_intelligence_quality.py` (9) | F013, F015 | — |
| F018 | Base Agent | IMPLEMENTED_CANDIDATE | `agents/base.py` | `test_agents_base.py` (17) | — | LAB-RETRO-002 |
| F019 | Agent Registry | IMPLEMENTED_CANDIDATE | `agents/registry.py` | `test_agents_registry.py` (10) | F018 | LAB-RETRO-002 |
| F020 | Agent Orchestrator | IMPLEMENTED_CANDIDATE | `agents/orchestrator.py`, `agents/specialists.py`, `agents/tools.py` | `test_agents_orchestrator.py` (19) | F018, F019, F023 | LAB-RETRO-002 |
| F021 | Agent Communication | IMPLEMENTED_CANDIDATE | `agents/messaging.py` | `test_agents_messaging.py` (11) | F018 | LAB-RETRO-002 |
| F022 | Agent Memory | IMPLEMENTED_CANDIDATE | `agents/memory.py` | `test_agents_memory.py`, `test_memory_cli_and_history_link.py` (30) | F004, F018 | LAB-RETRO-002 |
| F023 | Agent Execution Policies | IMPLEMENTED_CANDIDATE | `agents/policy.py` | `test_agents_policy.py` (24) | F018 | LAB-RETRO-002 |
| F024 | Git Change Watcher | IMPLEMENTED_CANDIDATE | `monitoring/git_watcher.py` | `test_monitoring_git_watcher.py` (17) | F004 | — |
| F025 | Scheduled Analysis | IMPLEMENTED_CANDIDATE | `monitoring/scheduler.py` | `test_monitoring_scheduler.py` (13) | F024 | OD-5 aperta (tzdata su Windows) |
| F026 | Pull Request Analyzer | IMPLEMENTED_CANDIDATE | `monitoring/pr_analysis.py` | `test_monitoring_pr_analysis.py` (12) | F016, F017 | — |
| F027 | Analysis History | IMPLEMENTED_CANDIDATE | `monitoring/history.py` | `test_monitoring_history.py` (14) | — | — |
| F028 | Recommendation Generator | IMPLEMENTED_CANDIDATE | `recommendations/generator.py` | `test_recommendations_generator.py` (20) | F016, F017, F020 | — |
| F029 | Recommendation Scoring | IMPLEMENTED_CANDIDATE | `recommendations/scoring.py` | `test_recommendations_scoring.py` (11) | F028 | — |
| F030 | Recommendation History | IMPLEMENTED_CANDIDATE | `recommendations/history.py` | `test_recommendations_history.py` (17) | F028 | — |
| F031 | Recommendation Feedback | IMPLEMENTED_CANDIDATE | `recommendations/feedback.py` | `test_recommendations_feedback.py` (9) | F030 | — |
| F032 | Change Proposal Generator | IMPLEMENTED_CANDIDATE | `autonomy/proposals.py` | `test_autonomy_proposals.py` (17) | F028 | LAB-RETRO-003 |
| F033 | Isolated Workspace | IMPLEMENTED_CANDIDATE | `autonomy/workspace.py` | `test_autonomy_workspace.py` (18) | F032 | LAB-RETRO-003 |
| F034 | Automated Test Execution | IMPLEMENTED_CANDIDATE | `autonomy/testing.py` | `test_autonomy_testing.py` (17) | F033 | LAB-RETRO-003; avvia sottoprocessi |
| F035 | Change Validation | IMPLEMENTED_CANDIDATE | `autonomy/validation.py` | `test_autonomy_validation.py` (17) | F033, F034 | LAB-RETRO-003 |
| F036 | Human Approval Workflow | IMPLEMENTED_CANDIDATE | `autonomy/approval.py` | `test_autonomy_approval.py` (17) | F035 | LAB-RETRO-003 |
| F037 | Pull Request Preparation | IMPLEMENTED_CANDIDATE | `autonomy/pr_preparation.py` | `test_autonomy_cli.py` (15) | F036 | Solo bozza locale, nessuna PR remota |
| F038 | CLI | PARTIAL | `cli.py`, `cli_local.py` | `test_cli.py`, `test_cli_status_analyze.py` (156) | F001–F007 | La scheda dichiara DEFERRED il perimetro completo; il contratto di `index` persistente è OPEN (OD-10) |
| F039 | MCP Server | IMPLEMENTED_CANDIDATE | `integrations/mcp/tools.py`, `integrations/mcp/worker.py`, `integrations/mcp/recommendations.py` | `test_mcp.py` (6) | F011, F013, F016, F028 | LAB-RETRO-004 |
| F040 | VS Code Integration | PARTIAL | `integrations/vscode.py` | `test_vscode.py` (7) | F038, F039 | LAB-RETRO-004; manca la prova dentro un editor reale |
| F041 | Developer Dashboard | IMPLEMENTED_CANDIDATE | `dashboard/service.py`, `dashboard/server.py` | `test_dashboard_service.py`, `test_dashboard_server.py`, `test_dashboard_texts.py` (38) | F027, F030, F036 | Solo lettura, 127.0.0.1 |
| F042 | Configuration Manager | IMPLEMENTED_CANDIDATE | `config.py` | `test_config.py` (12) | — | Gap G-07 aperto |
| F043 | Observability & Logs | IMPLEMENTED_CANDIDATE | `observability.py` | `test_observability.py` (10) | F042 | — |
| F044 | Specification Importer | IMPLEMENTED_CANDIDATE | `specs/importer.py`, `specs/models.py` | `test_specs_importer.py` (39) | F003, F004 | C-1 e C-2 OPEN; sottoinsieme già portato (LAB-20261225-001) |
| F045 | Requirements Extractor | IMPLEMENTED_CANDIDATE | `specs/requirements.py`, `specs/assist.py` | `test_specs_requirements.py` (33) | F044 | — |
| F046 | Requirements Validator | IMPLEMENTED_CANDIDATE | `specs/validation.py` | `test_specs_validation.py` (37) | F045 | — |
| F047 | Architecture Designer | IMPLEMENTED_CANDIDATE | `design/architecture.py` | `test_specs_design.py`, `test_specs_cli_design.py` (66) | F046 | — |
| F048 | Feature Planner | IMPLEMENTED_CANDIDATE | `planning/features.py` | `test_specs_planning.py` (31) | F047 | — |
| F049 | Requirements Traceability | IMPLEMENTED_CANDIDATE | `traceability/service.py`, `traceability/store.py` | `test_specs_traceability.py` (33) | F045, F048 | — |
| F050 | Application Bootstrapper | PARTIAL | `bootstrap/bootstrapper.py`, `bootstrap/executor.py` | `test_specs_bootstrap.py` (47) | F047, F048, F036 | In lavorazione su `conv/f3-candidate-reconcile`; aggancio a F036 mancante; G-01..G-03, G-08 |
| F051 | Specification Change Analyzer | IMPLEMENTED_CANDIDATE | `specs/change.py` | `test_specs_change.py` (28) | F044, F045, F049 | — |
| F052 | Acceptance Validation | IMPLEMENTED_CANDIDATE | `acceptance/validator.py` | `test_specs_acceptance.py` (24) | F045, F049 | — |

### Capacità fuori dalle schede

| ID | Capacità | Classe | Motivo |
|---|---|---|---|
| X-01 | Local Index V1, separato da F012 (CONV-OD-001) | IMPLEMENTED_CANDIDATE | IDX-001..004 aperti, vedi sotto |
| X-02 | F012 Phase B, broker Windows, N6 | BLOCKED | Gate del proprietario |
| X-03 | Grant monouso e VM di qualificazione (D3, D4) | DESIGN_ONLY | Approvati solo come architettura |
| X-04 | DM-4, motivo delle eccezioni impreviste | DESIGN_ONLY | Presente solo in `conv/f3-candidate-reconcile`, non in `main` |
| X-05 | Classificazione dei test per nodeid e sistema operativo | MISSING | Richiesta da D1, nessun manifest in `main` |
| X-06 | Gestione di più progetti (elenco, apertura, passaggio dall'uno all'altro) | MISSING | La direttiva la mette in P0, ma nessuna scheda la definisce: la configurazione è per singola repo. Serve una definizione prima di assegnarla |

### IDX-001..004: conferma statica

Letti in `knowledge/local_index.py`, non riprodotti a runtime:

- **IDX-001:** `IndexReport.complete` è falso se un file fallisce, mentre il registro viene salvato con `complete=consistent`, che diventa falso solo per le cancellazioni fallite. Un giro con embedding falliti può quindi risultare completo a chi cerca.
- **IDX-002:** la ricerca legge `claim.get("complete", True)`: se il campo manca, vale come completo.
- **IDX-003:** con il registro assente, `_load_paths` restituisce `complete: True`.
- **IDX-004:** `version` viene scritta ma non controllata in lettura.

### Riuso e incoerenze

- Da riusare così come sono: lettore protetto (F003), policy (F004), `private_fs.py`, `process_tree.py`, registro delle approvazioni (F036). Un nuovo componente equivalente sarebbe un duplicato.
- 41 schede su 52 dichiarano ancora «Da implementare», mentre `PIANO.md` le dà per fatte o parziali. È una deriva documentale: 38 schede sono in WP-07, F040, F044 e F050 nei pacchetti che ne possiedono la scheda.

## 2. Matrice di proprietà proposta

Gli assegnatari sono segnaposto: **nessuna assegnazione è attiva finché il proprietario non la approva.** «Nuovo» indica un file da creare.

| Pacchetto | Priorità | Funzionalità | Assegnatario | File di proprietà | Ramo proposto |
|---|---|---|---|---|---|
| WP-01 | P0 | F012, F034, F050 (trasversale) | Agente A | `tools/classify_tests.py` (nuovo), `docs/convergence/TEST-CLASSIFICATION.json` (nuovo), `docs/convergence/TEST-CLASSIFICATION.md` (nuovo) | `feature/wp01-test-classification` |
| WP-02 | P0 | Local Index V1 (X-01) | Agente B | `src/monthasdevmind/knowledge/local_index.py`, `src/monthasdevmind/tests/test_local_index.py`, `docs/convergence/LOCAL-INDEX-V1-CONTRACT.md` (nuovo) | `feature/wp02-local-index-registry` |
| WP-03 | P0 | F038 | Agente B | `src/monthasdevmind/cli.py`, `src/monthasdevmind/cli_local.py`, `src/monthasdevmind/tests/test_cli.py`, `docs/specifications/E08-developer-experience/F038-cli.md` | `feature/wp03-cli-index-contract` |
| WP-04 | P0 | F001, F011, F013, F016, F028, F038 | Agente C | `docs/mvp/MVP-WORKFLOW.md` (nuovo), `src/monthasdevmind/tests/test_mvp_workflow.py` (nuovo) | `feature/wp04-mvp-workflow` |
| WP-05 | P1 | F018–F023, F032–F037, F039 | Agente C | `docs/convergence/handoffs/LAB-RETRO-002-agents.md` (nuovo), `docs/convergence/handoffs/LAB-RETRO-003-autonomy.md` (nuovo), `docs/convergence/handoffs/LAB-RETRO-004-mcp.md` (nuovo) | `docs/wp05-retro-handoffs` |
| WP-06 | P1 | F044 | Agente D | `src/monthasdevmind/specs/importer.py`, `src/monthasdevmind/tests/test_specs_importer.py`, `docs/specifications/E09-specification-driven-development/F044-specification-importer.md` | `feature/wp06-f044-importer-contract` |
| WP-07 | P1 | F008, F009, F013–F037, F039, F041–F043, F045–F049, F051, F052 | Agente D | le intestazioni delle 38 schede elencate a sinistra | `docs/wp07-spec-status` |
| WP-08 | P1 | F040 | Agente A | `src/monthasdevmind/integrations/vscode.py`, `src/monthasdevmind/tests/test_vscode.py`, `docs/specifications/E08-developer-experience/F040-vscode-integration.md`, `tools/vscode-proof/` (nuovo) | `feature/wp08-vscode` |
| WP-09 | P1 | F043 | Agente D | `src/monthasdevmind/observability.py`, `src/monthasdevmind/tests/test_observability.py`, `src/monthasdevmind/tests/test_observability_redact_forms.py` (nuovo) | `feature/wp09-log-redaction` |
| WP-10 | P2 | F050 | Proprietario (ramo esistente) | `src/monthasdevmind/bootstrap/bootstrapper.py`, `src/monthasdevmind/tests/test_specs_bootstrap.py`, `docs/specifications/E09-specification-driven-development/F050-application-bootstrapper.md`, `src/monthasdevmind/bootstrap/adapters.py` (nuovo) | `conv/f3-candidate-reconcile` |

**File condivisi, un solo integratore** (proposto: il proprietario o chi delega): `PIANO.md`, `README.md`, `AGENTS.md`, `docs/convergence/CHANGE-REGISTER.md`, `docs/specifications/SPECIFICATION-MANIFEST.md`, `src/monthasdevmind/config.py`, `src/monthasdevmind/cli_specs.py`, `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml`. Gli altri agenti propongono il testo nell'handoff e non li modificano. Il workflow CI resta comunque escluso senza autorizzazione separata.

## 3. Pacchetti di lavoro paralleli

### WP-01 (P0): Classificazione statica dei test (D1/D2)

- **Criteri di accettazione:** Ogni nodeid raccoglibile staticamente ha una classe per sistema operativo; `UNKNOWN` resta `UNKNOWN`; nessun test importato o eseguito.
- **Consegne:** Script AST, manifest proposto, elenco dei nodi `UNKNOWN`.
- **Dipendenze:** nessuna.

### WP-02 (P0): Registro di Local Index V1 (IDX-001..004)

- **Criteri di accettazione:** Un giro con file falliti non risulta completo al lettore; `complete` assente, registro mancante e versione ignota hanno un esito definito e fail-closed.
- **Consegne:** Contratto scritto, correzione minima, una prova per ciascun IDX.
- **Dipendenze:** Contratto approvato per primo; WP-01 per eseguire le prove.

### WP-03 (P0): Contratto CLI di `index` persistente (OD-10)

- **Criteri di accettazione:** Il dry-run Alpha resta identico; il ramo persistente ha un contratto suo ed è dichiarato non qualificato.
- **Consegne:** Specifica F038 aggiornata, parser allineato, prove dei due rami.
- **Dipendenze:** Decisione OD-10; WP-02.

### WP-04 (P0): Flusso minimo dall’inizio alla fine

- **Criteri di accettazione:** Su una repo di prova: scan, index lessicale, search, symbols, impact, recommendations, con un caso negativo per passo; nessuna scrittura nella repo analizzata.
- **Consegne:** Guida al flusso e una prova che riusa i comandi esistenti.
- **Dipendenze:** WP-02, WP-03; WP-01 per eseguire.

### WP-05 (P1): Handoff retrospettivi per l’integrazione (OD-8)

- **Criteri di accettazione:** Una scheda dal modello per ogni unità, con chiusura degli import, rischi e proposta ADOPT/ADAPT/DEFER/EXCLUDE; nessuna evidenza promossa.
- **Consegne:** Tre schede di handoff.
- **Dipendenze:** nessuna.

### WP-06 (P1): Contratto dell’importatore (C-1, C-2)

- **Criteri di accettazione:** ID del documento e scansione conformi alla scelta del proprietario; l’effetto sugli ID già emessi è dichiarato.
- **Consegne:** Correzione minima oppure deroga scritta nella specifica.
- **Dipendenze:** Decisione su C-1 e C-2.

### WP-07 (P1): Stato delle schede rispetto al codice

- **Criteri di accettazione:** L’intestazione «Da implementare» diventa «implementata, candidata, non qualificata» dove il codice esiste; nessun requisito modificato.
- **Consegne:** Solo intestazioni.
- **Dipendenze:** nessuna; manifest da rigenerare solo dopo OD-7.

### WP-08 (P1): Integrazione VS Code

- **Criteri di accettazione:** Configurazione generata senza sovrascrivere file; prova in un editor reale su Linux, Windows dichiarato a parte.
- **Consegne:** Esiste un candidato non pubblicato: da rivedere, non da riscrivere.
- **Dipendenze:** WP-03 per il sottocomando in `cli.py`.

### WP-09 (P1): Redazione dei segreti nei log

- **Criteri di accettazione:** Le forme di segreto elencate nelle prove non compaiono nei log; i testi innocui restano leggibili.
- **Consegne:** Esiste un candidato non pubblicato: da rivedere, non da riscrivere.
- **Dipendenze:** WP-01 per eseguire.

### WP-10 (P2): Bootstrap di applicazioni

- **Criteri di accettazione:** Definiti dal proprietario nel suo ramo.
- **Consegne:** Nessuna modifica da altri agenti finché il ramo è aperto.
- **Dipendenze:** Esito di `conv/f3-candidate-reconcile`; WP-01.

**Possono partire insieme dopo l'approvazione:** WP-01, WP-05, WP-07 e la parte di contratto di WP-02. Non condividono file.

## 4. Dipendenze e conflitti

| Tema | Fatto osservato | Proposta |
|---|---|---|
| F050 già in lavorazione | `conv/f3-candidate-reconcile` (`4d16aab`) modifica scheda, codice, prove e registro | Nessun altro agente tocca quei file |
| Candidato non pubblicato del contributore | Un commit sopra `39ecc94` con F040, redazione dei log e aggancio di F050 a F036. Si sovrappone al ramo F3 su scheda F050 e `test_specs_bootstrap.py` | Non pubblicarlo in blocco: F040 in WP-08, redazione in WP-09, la parte F050 ferma fino all'esito del ramo F3 |
| Registro delle modifiche | `CHANGE-REGISTER.md` cambia anche nel ramo F3 | Voce proposta in fondo a questo documento, da inserire a cura dell'integratore |
| Prove non eseguibili | D1 richiede un manifest approvato; DENY-ALL sulla CI ospitata | WP-01 per primo; fino ad allora ogni consegna resta NOT TESTED |
| `cli.py` | Serve a WP-03 e a WP-08 | Proprietà a WP-03; WP-08 consegna il frammento del sottocomando |
| MonthasDevMind | Non accessibile a chi scrive | Nessuna affermazione sul suo stato attuale |

## 5. Ordine di implementazione candidato

1. WP-01, WP-05, WP-07 in parallelo, insieme al contratto di WP-02.
2. Decisioni del proprietario su IDX-001..004, OD-10, C-1 e C-2.
3. WP-02, poi WP-03.
4. WP-04, che dimostra il flusso minimo.
5. WP-06, WP-08 e WP-09 in parallelo.
6. WP-10, dopo l'esito del ramo F3.

## 6. Autorizzazioni esplicite richieste

Ogni riga è separata: approvarne una non approva le altre.

| # | Autorizzazione | Serve a |
|---|---|---|
| A1 | Approvare pacchetti, assegnatari e file della sezione 2 | Tutti |
| A2 | Modificare la documentazione | WP-05, WP-07, contratto di WP-02 |
| A3 | Modificare codice e prove, per singolo pacchetto | WP-01, WP-02, WP-03, WP-04, WP-06, WP-08, WP-09 |
| A4 | Eseguire prove locali, solo i nodi `ORDINARY_SUBPROCESS` o senza sottoprocessi di un manifest approvato | Dopo WP-01 |
| A5 | Commit, per pacchetto | Tutti |
| A6 | Push non forzato sul ramo dedicato, per pacchetto | Tutti |
| A7 | Aprire una pull request | Tutti |
| A8 | Decidere IDX-001..004 e OD-10 | WP-02, WP-03 |
| A9 | Decidere C-1 e C-2 | WP-06 |
| A10 | Definire la gestione dei progetti (X-06) oppure toglierla dall'MVP | Nuovo pacchetto |

**Non richieste e quindi escluse:** prove native, R10 o `UNKNOWN`; prove ospitate; modifiche a workflow o ruleset; implementazione di DM-4, D3 e D4; merge; qualsiasi azione su MonthasDevMind.

**Effetto sui workflow:** la CI parte con un push su `main`, con una pull request verso `main` o a mano. Un push su un ramo dedicato non la avvia; aprire la pull request sì, e il job `hosted-test-safety` fallirà come previsto dal DENY-ALL.

## 7. Handoff attesi

- Una scheda da `docs/convergence/HANDOFF-TEMPLATE.md` per pacchetto, con ID `LAB-YYYYMMDD-NNN`.
- Base e HEAD, file esatti, comportamento prima e dopo, prove aggiunte e loro stato reale. Senza esecuzione autorizzata: NOT TESTED.
- Chiusura degli import verso gli altri moduli, così il proprietario sa che cosa portare insieme in MonthasDevMind.
- Proposta ADOPT, ADAPT, DEFER o EXCLUDE, con rischi residui e lavoro rimasto.
- **Posizione del rapporto finale (sezione 9 della direttiva): UNKNOWN.** Le istruzioni della repository non la stabiliscono. Proposta: `docs/convergence/reports/<pacchetto>.md`, un file per agente.

## Voce proposta per il registro delle modifiche

| ID | Data UTC | Feature | Etichette | Baseline Mind | Base Lab -> HEAD Lab | File e diff | Contratti/API | Test/evidenze | Documenti aggiornati | Rischi/blocchi | Dipendenze | Decisione / approvatore |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| LAB-20270102-001 | 2027-01-02 | MVP-PARALLEL-02, risposta iniziale | DOC-ONLY | UNKNOWN (non accessibile) | `2767342` -> da assegnare al commit | questo documento | nessuno | Nessun test eseguito | questo documento | Pacchetti non approvati | nessuna | PENDING |

**STOP.** Nessun pacchetto viene avviato prima dell'approvazione del proprietario.
