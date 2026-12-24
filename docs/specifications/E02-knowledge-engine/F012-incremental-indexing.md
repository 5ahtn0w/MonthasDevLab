# F012 — Incremental Indexing

> **Epic:** E02 — Knowledge Engine
> **Stato:** APPROVED — architettura V1 e requisiti del lifecycle fidato P2-L01–P2-L08 (v1.13, fase 2B-P2C). Evidenze private e dry-run iniziale presenti; lifecycle, pianificazione incrementale, pubblicazione ed emissione readiness non implementati. Qualificazione nativa del lifecycle NOT VERIFIED; autorizzazione produttiva DEFERRED.
> **Modulo primario:** `monthasdevmind.knowledge.indexing`
> **Versione specifica:** 1.50 — allineamento documentale di D1 (JSON con `label` = `ALPHA_DRY_RUN_NON_AUTHORITATIVE`; testo umano con avvertenza esplicita non autoritativa, senza letterale richiesto), registrazione di EC3 ed EC5 come criteri candidati USER-APPROVED e NOT SATISFIED, registrazione dell'opzione T2 A (una funzione parametrizzata, quattro casi T1/T2 complessivi); ALPHA STABLE LIMITED NOT DECLARED; G9 BLOCKED globalmente; nessuna qualificazione nativa; nessuna abilitazione di produzione; nessuna modifica di codice, test o evidenze; 1.49 — registrazione delle decisioni Alpha Stable Limited approvate D1, D2, D3, D4, D7, D9, D11 (candidato contrattuale; ALPHA STABLE LIMITED NOT DECLARED; G9 BLOCKED globalmente; nessuna qualificazione nativa; nessuna abilitazione di produzione); 1.48 — documentazione dei conteggi Alpha E6 (27 nodi / 6 invocazioni documentate fino a E4, da evidenza riportata dall'utente; E6-R7 ed E6-R10 aggiungono 2 nodi e 2 invocazioni osservate; 29 / 8 PROVVISORIO; E5-R1 UNRESOLVED; tentativo del launcher delle 13:31 UTC con avvio di pytest UNRESOLVED; nessuna qualificazione globale F012; nessuna abilitazione di produzione); 1.47 — accettazione documentale della decisione di applicabilità CI della CLI Alpha `index` (2B-ALPHA-D9, Option A: B4 non vincola automaticamente l'indice sperimentale; nessun gate CI obbligatorio per `index` nel contratto corrente; nessuna esecuzione CI; nessuna modifica di codice, test o evidenze); 1.46 — accettazione documentale di OUT-D6 (Option A) e OUT-D7 (Option B) della CLI Alpha `index` (OUT-D6 e OUT-D7 ACCEPTED; OUT-D1–D5 e OUT-D8–D9 invariati; nessuna implementazione, nessun codice di uscita 12 introdotto); 1.45 — contratto di sicurezza del trasporto di output della CLI Alpha `index` (OUT-D1–D9; OUT-D1–D5 PROPOSED SECURITY CONSTRAINT o PROPOSED; OUT-D6 e OUT-D7 poi accettate in 1.46; nessun secondo documento JSON dopo EMITTING; nessuna implementazione, nessuna modifica a F038 §15.2 né alla riachiabilità di 12); 1.44 — contratto condizionato di containment Job Object per la Phase A (JOB-D1–D10; JOB-D1 PROPOSED FOR CONDITIONAL APPROVAL; JOB-D2 PROPOSED SECURITY REQUIREMENT; JOB-D4 PROPOSED, NOT QUALIFIED; JOB-D7 PROPOSED TEST CONSTRAINT; JOB-D3, D5, D6, D8, D10 SECURITY CONSTRAINT; JOB-D9 OPEN; G4, G5, G6 OPEN; G9 BLOCKED; nessun Job Object creato, nessun processo avviato, nessuna API nativa invocata, nessuna autorizzazione di produzione); 1.43 — decisioni di gate per l'esecuzione nativa della Phase A (EXEC-D1–D8; EXEC-D1 PROPOSED FOR CONDITIONAL APPROVAL, solo test, 17 s + 3 s dentro i 20 s di PHASEA-D8; EXEC-D2 PROPOSED SECURITY DIRECTION; EXEC-D3 e EXEC-D7 SECURITY CONSTRAINT; EXEC-D4 e EXEC-D5 OPEN; EXEC-D6 NOT VERIFIED; EXEC-D8 con G9 BLOCKED; nessuna esecuzione, pipe, ACL o autorizzazione di produzione); 1.42 — contratto condizionato della Phase A dell'endpoint disposable N6 (PHASEA-D1–D10; PHASEA-D1 PROPOSED FOR CONDITIONAL APPROVAL e PHASEA-D8 CONDITIONALLY APPROVED FOR TEST, solo test di 20 s; descrittore PHASEA-D3 PROPOSED, NOT APPROVED; N6P-D3 OPEN; owner PHASEA-D4 OPEN/TO BE OBSERVED; nessuna impersonation, nessuna Phase B, nessuna esecuzione, nessuna pipe o ACL creata; N6 NOT NATIVE QUALIFIED; nessuna autorizzazione di produzione); 1.41 — maschere di accesso minime proposte per la probe disposable N6 (ACE server `0x00100007` e richiesta client `0x00100003` PROPOSED FOR DISPOSABLE TEST ONLY; test di collisione della prima istanza PROPOSED TEST CONTRACT; descrittore completo, owner, SYSTEM, `SYNCHRONIZE` nativo e qualificazione della prima istanza OPEN; N6P-D3 OPEN; nessuna esecuzione, nessuna ACL o pipe creata, nessuna impersonation; N6 NOT NATIVE QUALIFIED; nessuna autorizzazione di produzione); 1.40 — decisioni DACL e timeout della probe disposable N6 (N6P-D3: trustee e SID vincolati come SECURITY CONSTRAINT, maschera di accesso esatta OPEN; N6P-D7: timeout di test di 20 s CONDITIONALLY APPROVED DIRECTION, solo test; nessuna esecuzione, nessuna ACL o pipe creata, nessuna impersonation; N6 NOT NATIVE QUALIFIED; nessuna autorizzazione di produzione); 1.39 — contratto di sicurezza della probe disposable N6 (N6P-D1–D9; contratto non eseguibile: N6P-D3 DACL e N6P-D7 timeout OPEN; N6 NOT NATIVE QUALIFIED; nessuna implementazione, esecuzione o autorizzazione di produzione); 1.38 — verifica dell'identità del peer IPC Windows V1 PROPOSED FOR CONDITIONAL APPROVAL (PEER-D1–D3 e PEER-D4–D8 come requisiti di sicurezza; PEER-D9 OPEN; N6 NOT NATIVE QUALIFIED; nessuna implementazione o autorizzazione di produzione); 1.37 — decisione di trasporto IPC Windows V1 PROPOSED FOR CONDITIONAL APPROVAL (IPC-T1 named pipe locale come direzione proposta; IPC-T2 `ncalrpc` storico, sostituito per Windows V1 solo se IPC-T1 è approvata; IPC-T3–T7 vincoli di sicurezza; IPC-T8 e IPC-D8/IPC-D9 OPEN; nessuna implementazione IPC, pipe, endpoint, DACL o autorizzazione di produzione); 1.36 — vincoli di sicurezza del ciclo di vita e della disinstallazione Windows V1 CONDITIONALLY APPROVED (W6-S1–S6, W7-S1–S2; contratti eseguibili W6/W7 OPEN; nessuna implementazione o autorizzazione di produzione); 1.35 — modello Windows V1 di installazione e identità del broker CONDITIONALLY APPROVED (installazione per macchina, principal dedicato, identità client legata tramite meccanismo verificato, boundary IPC, installer; ciclo di vita e disinstallazione REQUIRES CONTRACT DECISION; nessuna implementazione o autorizzazione di produzione); 1.34 — contratto finale Alpha CLI CONDITIONALLY APPROVED FOR ALPHA (CLI-D4, CLI-D6 con codici 8–14, CLI-D7, piattaforma, successo; nessuna implementazione); 1.33 — profilo operativo Alpha CLI PROPOSED (CLI-D4) e codici 8–13 PROPOSED (CLI-D6); 1.32 — contratto CLI Alpha sperimentale CLI-D1–D10 (CLI-D4 e CLI-D6 OPEN; produzione BLOCKED); 1.31 — schemi operativi minimi IPC V1 (`health`, `capabilities`) PROPOSED; IPC-D1, IPC-D3, IPC-D5 CONDITIONALLY APPROVED DIRECTION; IPC-D2, IPC-D4 APPROVED STRUCTURAL DIRECTION; IPC-D6, IPC-D7 APPROVED SECURITY CONSTRAINT; IPC-D8, IPC-D9 OPEN; broker B1–B6 CONDITIONALLY APPROVED DIRECTION; B7 APPROVED CONTRACT DIRECTION; B8 P4-D5 OPEN; B9 P4-D3 OPEN; decisione E7-D1 create-only; C3 globale NON soddisfatta; O1–O2 CONDITIONALLY APPROVED DIRECTION; O3 integrità strutturale; O4 e O5 OPEN; O6 parzialmente approvato; O7 temporaneo; F012 non è pronta per la produzione.
> **Ultimo aggiornamento:** 2026-12-19
> **Approvazione:** Hervé, 2026-12-11, fase 1.3. Registrazione documentale; nessuna autorizzazione a commit o mutazioni di produzione.
> **Approvazione dei chiarimenti v1.4:** Hervé, 2026-12-11, fase 2A-C2. Solo registrazione documentale; nessuna autorizzazione a implementazione o commit.
> **Approvazione dei requisiti v1.6:** Hervé, 2026-12-11, fase 2B-C2. Solo registrazione documentale; nessuna autorizzazione a implementazione o commit.
> **Approvazione piattaforme V1:** Hervé, 2026-12-11, fase 2B-H1B. Opzione C approvata; nessuna autorizzazione a implementazione o commit.
> **Approvazione del contratto privato v1.9:** Hervé, 2026-12-12, fase 2B-E1A. Registrazione documentale; nessuna autorizzazione a implementare o a eseguire il commit.
> **Approvazione del lifecycle v1.13:** Hervé, 2026-12-12, fase 2B-P2C. Registrazione documentale di requisiti e budget; nessuna autorizzazione a implementare, a operare in produzione o a eseguire il commit.
> **Approvazione del formato UUID privato v1.14:** Hervé, 2026-12-12, fase 2B-L1-C1. Solo registrazione documentale; L1 non implementata.
> **Approvazione del contratto storage v1.16:** Hervé, 2026-12-12, fase 2B-L2-C2. Handoff e invarianti approvati; protocollo NTFS candidato ammesso alla qualificazione isolata, non qualificato per la produzione. L2 non implementata.
> **Proposta v1.17:** nessuna approvazione nuova. Broker, gate, provisioning e persistenza produttiva non implementati; i requisiti approvati fino a v1.16 restano invariati.
> **Approvazione del contratto broker/gate v1.18:** Hervé, 2026-12-12, fase 2B-L3-B. Requisiti architetturali approvati; implementazione, qualificazione e autorizzazione produttiva non concesse.
> **Proposta v1.19:** custodia dei sidecar SQLite, identità del broker, confine hot-journal e integrazione F008 PROPOSED (2B-L3-F). Nessuna approvazione nuova; le contraddizioni con v1.18 sono REQUIRES APPROVAL.
> **Proposta v1.20:** risoluzione proposta di C1–C3 (2B-L3-F2): DACL di directory, identità e TokenOwner del broker, confine pre-open dei journal e integrazione F008 minima. PROPOSED; nessuna decisione approvata; REQUIRES APPROVAL dove indicato.
> **Registrazione condizionata v1.21:** Hervé approva in forma condizionata C1 e C3 (parziale), registra C2 come direzione approvata, e lascia OPEN la race del journal e le integrazioni F008. Il requisito di file protetto di v1.18 resta in vigore; nessuna produzione è abilitata.
> **Registrazione decisioni P3 v1.22:** approvazione utente, 2026-12-12, fase 2B-P3-R4. Formalizza P3-D1 e P3-D2 e i confini P3-M1–M4 senza modificare firme, implementazione, test, F005 o E02. Nessuna autorizzazione a commit, esecuzione o produzione.
> **Registrazione chiarimento identità v1.26:** fase 2B-P4-L5-D2. Approva il mapping dei fallimenti di osservazione dell'identità F005 nel solo confine di raccolta delle evidenze: condizioni provate mantengono `configuration`, `source_denied` o `source_changed`; il fallimento non classificabile diventa `incomplete` in modo terminale e fail-closed. Non è implementazione, qualificazione nativa o autorizzazione di produzione.
> **Registrazione contratto enrollment v1.27:** fase 2B-P4-L6-D1. Registra come direzioni condizionate O1 (autorità di enrollment) e O2 (registro durevole); come contratto approvato O3 (integrità strutturale); OPEN O4 (rollback) e O5 (continuità della root fisica); parzialmente approvato O6 (semantica dei fallimenti); temporaneo O7 (auto-coerenza del manifest). Non è implementazione, qualificazione nativa o autorizzazione di produzione.
> **Registrazione decisione di applicabilità CI della CLI Alpha `index` v1.47:** fase 2B-ALPHA-D10 (decisione 2B-ALPHA-D9, Option A ACCEPTED dall'utente). B4 (CI Linux e macOS, fase A6 di F038 Alpha 0.1) riguarda solo il deliverable F038 Alpha 0.1 (`scan`, `changes`, `chunk`) e non vincola automaticamente la CLI sperimentale `index --dry-run` di questa specifica. Per `index` non esiste un gate CI obbligatorio nel contratto corrente; l'evidenza è basata su test mirati selezionati: 26 node ID pytest distinti da 5 esecuzioni riportate dall'utente (E1 8, E2 6, E3 12; reruns non contati come nuovi test), Ruff `check` e `format --check` su `src`, incluso `src/monthasdevmind/tests`, riportati PASSED (`docs/evidence/F012-2B-ALPHA-EVIDENCE-01.md` e `-02.md`). Classificazione: USER-PROVIDED WINDOWS HOST EVIDENCE; non CI VERIFIED, non FULL SUITE VERIFIED, non NATIVE QUALIFIED. Qualsiasi gate CI specifico di F012 richiede una decisione separata. La suite Windows completa non è approvata per l'esecuzione nella configurazione attuale (R10: giunzioni, mutazione del token default-owner, impersonation, processi figli, duplicazione di handle nativi, link simbolici e hard link); hosted CI non risolve automaticamente questi rischi. Nessuna esecuzione CI è autorizzata. Alpha Stable NOT DECLARED; N6P-D3, G4–G6, G9, IPC-D8/D9, P4-D3/P4-D5, C3 globale, N1–N15 e produzione invariati.
>
> **Registrazione contratto condizionato della Phase A dell'endpoint disposable N6 v1.42:** fase 2B-P6-L4-D9. PHASEA-D1 (ambito di test locale, senza servizio, endpoint, identità o autorità di produzione) PROPOSED FOR CONDITIONAL APPROVAL; PHASEA-D8 (timeout di 20 s misurato dal padre, processi spawn, cleanup fail-closed) CONDITIONALLY APPROVED FOR TEST; PHASEA-D2, D4–D7 PROPOSED o TEST REQUIREMENT; PHASEA-D3 (`D:P(A;;0x100007;;;<SID_TEST_USER>)`) PROPOSED, NOT APPROVED; PHASEA-D9 (nessuna impersonation né autenticazione del peer) SECURITY CONSTRAINT; PHASEA-D10 (HOST TESTED non equivale a N6 NATIVE QUALIFIED) SECURITY CONSTRAINT. N6P-D3 resta OPEN; owner effettivo OPEN/TO BE OBSERVED; Phase B NON AUTORIZZATA. Nessuna esecuzione, nessuna pipe o ACL creata, nessuna impersonation nativa, nessuna autorizzazione di produzione. N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; P4-D3 e P4-D5 OPEN; C3 globale incompleta; produzione BLOCKED.
>
> **Registrazione contratto di sicurezza del trasporto di output della CLI Alpha v1.45:** fase 2B-ALPHA-D3. OUT-D1 (stati NOT_STARTED, EMITTING, COMPLETED) e OUT-D2 (un solo documento JSON dopo EMITTING) PROPOSED SECURITY CONSTRAINT; OUT-D3 (errore di trasporto: exit 1, nessun secondo JSON, diagnostica fissa) e OUT-D4 (flush esplicito dentro il boundary di emissione) PROPOSED; OUT-D5 (limite di atomicità: nessuna garanzia di consegna completa né di exactly-once) SECURITY LIMITATION; OUT-D6 (proposta `KeyboardInterrupt` → `CANCELLED` 12, NON APPROVATA in v1.45) poi ACCEPTED in v1.46 come Option A (propagazione nativa; nessun mapping a 12; 12 riservato e non raggiungibile); OUT-D7 (successo dopo flush e interruzione prima del return) poi ACCEPTED in v1.46 come Option B (successo solo con exit 0 e documento valido); OUT-D8 (test puri con stream finti) PROPOSED; OUT-D9 (confine di sicurezza) SECURITY CONSTRAINT. Nessuna implementazione; nessuna modifica a F038 §15.2, alla raggiungibilità di 12, alle mappature 0–14 o allo schema JSON versione 1. JOB-D3 invariato; G4, G5, G6 OPEN; G9 BLOCKED; produzione BLOCKED.
>
> **Registrazione contratto condizionato di containment Job Object v1.44:** fase 2B-P6-L4-I1-B-D2. JOB-D1 (perimetro test-only) PROPOSED FOR CONDITIONAL APPROVAL; JOB-D2 (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) PROPOSED SECURITY REQUIREMENT; JOB-D3, JOB-D5, JOB-D6, JOB-D8 e JOB-D10 SECURITY CONSTRAINT; JOB-D4 (`PROC_THREAD_ATTRIBUTE_JOB_LIST`) PROPOSED, NOT QUALIFIED; JOB-D7 PROPOSED TEST CONSTRAINT; JOB-D9 OPEN. G4, G5 e G6 restano OPEN; G9 resta BLOCKED. Nessun Job Object creato, nessun processo avviato, nessuna API nativa invocata; nessuna esecuzione né autorizzazione di produzione. IMPLEMENTED NO; HOST TESTED NO; NATIVE QUALIFIED NO; PRODUCTION ENABLED NO. N6P-D3, PHASEA-D4, IPC-D8, IPC-D9, P4-D3 e P4-D5 OPEN; C3 globale incompleta; N1–N15 NOT NATIVE QUALIFIED.
>
> **Registrazione decisioni di gate per l'esecuzione nativa Phase A v1.43:** fase 2B-P6-L4-I1-B-D1. EXEC-D1 (timeout 17 s + 3 s dentro i 20 s di PHASEA-D8, solo test) PROPOSED FOR CONDITIONAL APPROVAL; EXEC-D2 (terminazione senza `kill()` e senza PID, solo handle posseduti) PROPOSED SECURITY DIRECTION; EXEC-D3 (pulizia fail-closed, interruzioni preservate) e EXEC-D7 (confine Phase B) SECURITY CONSTRAINT; EXEC-D4 (orfani) e EXEC-D5 (descrittore) OPEN; EXEC-D6 (prima istanza) NOT VERIFIED. EXEC-D8: G1, G7, G8 SATISFIED (statico); G2–G6 OPEN; G9 BLOCKED. Questa registrazione non è esecuzione, non è qualificazione nativa e non autorizza produzione. IMPLEMENTED solo come harness statico non eseguito; HOST TESTED NO; NATIVE QUALIFIED NO; PRODUCTION ENABLED NO. N6P-D3, PHASEA-D4, IPC-D8, IPC-D9, P4-D3 e P4-D5 OPEN; C3 globale incompleta; N1–N15 NOT NATIVE QUALIFIED.
>
> **Registrazione maschere di accesso minime della probe disposable N6 v1.41:** fase 2B-P6-L4-D7. PROPOSED FOR DISPOSABLE TEST ONLY: ACE del SID di test `0x00100007` (FILE_READ_DATA, FILE_WRITE_DATA, FILE_CREATE_PIPE_INSTANCE, SYNCHRONIZE); richiesta client `0x00100003` (FILE_READ_DATA, FILE_WRITE_DATA, SYNCHRONIZE), senza GENERIC_* e senza FILE_CREATE_PIPE_INSTANCE. Test di collisione della prima istanza PROPOSED TEST CONTRACT, con controlli a singolo fattore. N6P-D3 resta OPEN: il descrittore esatto, owner, TokenOwner/TokenUser, protezione DACL, SYSTEM, necessità nativa di SYNCHRONIZE e squatting restano aperti. La maschera non è un DACL verificato, un peer autenticato, un'istanza qualificata o una sessione IPC autorizzata. N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; produzione BLOCKED. Nessuna pipe, ACL, token impersonato, privilegio, account, gruppo o servizio creato o modificato.
>
> **Registrazione decisioni DACL e timeout della probe disposable N6 v1.40:** fase 2B-P6-L4-D5. N6P-D3: il trustee deve essere il SID dell'utente del processo di test letto dal token del processo stesso, mai fornito dal chiamante, e il DACL deve essere protetto e contenere solo ACE per quel SID (SECURITY CONSTRAINT). La maschera esatta (candidato `GA`, più ampia del necessario) resta OPEN. N6P-D7: timeout di 20 s di parete, misurato dal padre, solo per processi di test disposable (CONDITIONALLY APPROVED DIRECTION). Cleanup fail-closed e nessun worker orfano sono SECURITY CONSTRAINT. Il contratto resta non eseguibile finché N6P-D3 non è chiusa. N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; produzione BLOCKED. Nessuna ACL creata o applicata, nessuna pipe, nessun token impersonato, nessun privilegio modificato.
>
> **Registrazione contratto di sicurezza della probe disposable N6 v1.39:** fase 2B-P6-L4-D4. PROPOSED per N6P-D1 (un processo server e un client disposable, stesso utente di test, entrambi non elevati, host Windows locale, nessun servizio, account o gruppo; nessun accesso a F008, SQLite, registro durevole, manifest di produzione, enrollment, recovery o pubblicazione; nessuna autorità), N6P-D2 (nome pipe di test generato a runtime, senza nome di produzione né endpoint di ricaduta), N6P-D4 (requisito di prima istanza, con l'avvertenza che non impedisce una pre-creazione da parte di un attaccante), N6P-D5 (sequenza di ispezione del token), N6P-D6 (pulizia e riversione verificate, incertezza terminale), N6P-D8 (matrice dei casi) e N6P-D9 (confine di qualificazione). N6P-D3 (DACL disposable) resta OPEN: REQUIRES SECURITY CONTRACT VALIDATION, con un modello candidato non approvato. N6P-D7 (timeout) resta OPEN: nessun valore approvato. Contratto non eseguibile fino alla chiusura di N6P-D3 e N6P-D7. Nessuna probe implementata o eseguita, nessuna pipe creata, nessun token impersonato, nessuna ACL o privilegio modificato; N6 NOT NATIVE QUALIFIED; produzione BLOCKED.
>
> **Registrazione verifica dell'identità del peer IPC Windows V1 v1.38:** fase 2B-P6-L4-D3. PROPOSED FOR CONDITIONAL APPROVAL per PEER-D1 (verifica per richiesta), PEER-D2 (nessuna cache dell'identità come evidenza di autorizzazione in V1), PEER-D3 (rifiuto dei client elevati in V1), PEER-D4 (SecurityImpersonation come minimo candidato, soggetto a N6), PEER-D5–D6 (riversione verificata, thread non riutilizzabili, pulizia incerta terminale) e PEER-D7–D8 (nessun fallback di identità; nessuna autorità di mutazione dalla sola verifica del peer). PEER-D9 e i parametri OPEN restano aperti; N6 NOT NATIVE QUALIFIED. Non è implementazione, qualificazione nativa, creazione di pipe, endpoint, account, gruppi, ACL o servizi, né readiness o autorizzazione di produzione.
>
> **Registrazione decisione di trasporto IPC Windows V1 v1.37:** fase 2B-P6-L4-D1. PROPOSED FOR CONDITIONAL APPROVAL per IPC-T1 (named pipe Windows locale, solo V1, un broker per macchina, un utente interattivo autorizzato, nessuna ammissione remota, nessuna autorità di produzione). IPC-T2 registra `ncalrpc` (v1.17) come candidato storico non approvato, sostituito per V1 solo se IPC-T1 è approvata. IPC-T3–T7 sono vincoli di sicurezza. IPC-T8, IPC-D8, IPC-D9, la DACL esatta, il nome e il namespace della pipe, il gruppo client, la verifica del SID del peer e il meccanismo native di first-instance restano OPEN; N1–N15 NOT NATIVE QUALIFIED. Non è implementazione, creazione di pipe, endpoint, account, gruppi, ACL o servizi, né readiness o autorizzazione di produzione.
>
> **Registrazione vincoli di sicurezza del ciclo di vita v1.36:** fase 2B-P6-L2-D2A. CONDITIONALLY APPROVED come vincoli di sicurezza W6-S1–S6 (avvio fail-closed, nessuna readiness prima della verifica completa, invalidazione al riavvio, nessuna adozione automatica, nessun rollback implicito, rilascio controllato del gate) e W7-S1–S2 (preservazione dello stato protetto per default, rimozione solo con verifica e autorizzazione esplicita), con la classificazione di disinstallazione. Contratti eseguibili di installazione, avvio SCM, disinstallazione, aggiornamento, rollback e sostituzione dell'utente restano OPEN. Non è implementazione, provisioning, creazione di servizi, account, gruppi, pipe o ACL, né readiness o autorizzazione di produzione.
> **Registrazione modello Windows V1 v1.35:** fase 2B-P6-L2-D1. CONDITIONALLY APPROVED per installazione per macchina, un servizio broker dedicato, un utente interattivo autorizzato per installazione, identità client legata tramite meccanismo Windows verificato, boundary IPC con DACL esplicita e nessuna mutazione prima della qualificazione, installer guidato. Ciclo di vita e disinstallazione REQUIRES CONTRACT DECISION. Nomi, SID, gruppi, pipe, tecnologia installer e configurazione SCM restano OPEN. Non è implementazione, provisioning, creazione di account, gruppi, servizi o pipe, modifica di ACL, qualificazione nativa o autorizzazione di produzione.
> **Registrazione decisioni finali Alpha CLI v1.34:** fase 2B-P5-L2-D3A. CONDITIONALLY APPROVED FOR ALPHA: profilo di 15 limiti privato (CLI-D4) senza modifiche a `_MAXIMA`, `IndexingLimits` o override CLI; budget iniziale di 24 target eleggibili con `LIMIT`; codici 8–14 (CLI-D6, non ancora in `ExitCode`); categorie inattese del percorso iniziale come contenimento a exit 1; successo exit 0 solo per il dry-run Alpha non autoritativo; import privato solo di `_run_alpha_dry_run()` (CLI-D7); piattaforma Windows NTFS con exit 4 `platform_unsupported`. Non è implementazione, qualificazione nativa, readiness o autorizzazione di produzione.
> **Registrazione contratto operativo Alpha CLI v1.33:** fase 2B-P5-L2-D2. PROPOSED per approvazione condizionata: profilo di limiti Alpha (CLI-D4), codici di uscita 8–13 e fallback per categorie non mappate (CLI-D6), confine privato CLI-D7 ristretto a `_run_alpha_dry_run()`, piattaforma Windows NTFS con exit 4 (CLI-D8). Nessuna implementazione CLI, modifica a `ExitCode`, `IndexingLimits`, `_MAXIMA` o codice; nessuna qualificazione nativa, readiness o autorizzazione di produzione.
> **Registrazione contratto CLI Alpha v1.32:** fase 2B-P5-L2-D1. Direzioni condizionate per un comando sperimentale `index` dry-run iniziale (CLI-D1, D2, D3, D5, D7, D8), vincolo di sicurezza CLI-D9 e blocco di produzione CLI-D10. CLI-D4 (limiti) e CLI-D6 (codici di uscita oltre quelli già approvati) restano OPEN. Non è implementazione CLI, qualificazione nativa, readiness o autorizzazione di produzione.
> **Registrazione schemi IPC V1 v1.31:** fase 2B-P4-L11-D2. Schemi strutturali minimi PROPOSED per `health` (campo `handler_status` = `responding`, non `service_status`) e `capabilities` (lista chiusa), sotto IPC-D1–D9. Non è implementazione, handler, sessione, autorità, qualificazione nativa o autorizzazione di produzione; le risposte d'errore restano OPEN.
> **Registrazione condizionata IPC V1 v1.30:** fase 2B-P4-L11-D1. Direzione IPC strutturale minima di sola lettura: versione 1, codifica canonica riusata, limite messaggio candidato 65536 byte, `request_id` strutturale, operazioni informative `health` e `capabilities`. Non è implementazione, sessione fidata, autorità, qualificazione nativa o autorizzazione di produzione.
> **Registrazione condizionata broker v1.29:** fase 2B-P4-L10-D1. Direzioni architetturali condizionate per il futuro broker Windows (B1–B6), contratto approvato per il recovery (B7), e OPEN per rollback (P4-D5) e continuità della radice (P4-D3). Non è implementazione, servizio, account, ACL, qualificazione nativa o autorizzazione di produzione.
> **Registrazione condizionata E7-D1 v1.28:** fase 2B-P4-L9-E7-D1. Approvazione condizionata di una mitigazione parziale create-only: rifiuto pre-connessione di `-journal` preesistente nel solo percorso `create()` di F008, con sottosezione dedicata sotto C1–C3. C3 globale resta non soddisfatta. Non è implementazione, qualificazione nativa, readiness o autorizzazione di produzione; F008, codice e test invariati.
> **Registrazione decisioni identità v1.25:** fase 2B-P4-L5-D1. Registra la semantica contestuale dei fallimenti di identità, il manifest come claim strutturale, F005 come autorità canonica e il binding delle evidenze come direzione futura. Non è implementazione, qualificazione nativa o autorizzazione di produzione; le categorie D5 restano OPEN.
> **Registrazione condizionata P4 v1.24:** fase 2B-P4-L4A. Approvazione condizionata di direzioni contrattuali (P4-D1, P4-D2, P4-D4, P4-D6) e OPEN per P4-D3 e P4-D5. Non è implementazione, qualificazione nativa o autorizzazione di produzione; nessuna modifica a F005, F008 o al codice.
> **Registrazione correzioni P3 v1.23:** fase 2B-P3-R6. Chiarisce la citazione di M3, diniego vs incompletezza (P3-D2), ambito degli alias (P3-D3), esclusione di fonte pubblicata (P3-D4) e classificazione `replaced` (M3). Nessuna modifica a firme, decisioni approvate o implementazione; nessuna autorizzazione a commit o produzione.

> **Nota non normativa (CONV-OD-001, 2026-12-24).** Local Index V1 (Lab 96b8e11, local_index.py e cli_local.py) è un candidato separato da F012, non qualificato. Il percorso persistente index senza --dry-run non è il dry-run Alpha F038 §15 e non è autorizzato per MonthasDevMind. Il ramo dry-run risulta preservato staticamente, ma l'equivalenza a runtime non è dimostrata. Restano aperti il conflitto del parser Lab con F038 §15.1, la discrepanza documentale D-03 e IDX-001..004. Questa nota non modifica lo Stato, i contratti o i gate: Alpha Stable NOT DECLARED; N6 NOT NATIVE QUALIFIED; Phase B NOT AUTHORIZED; Windows broker HOLD; Production BLOCKED; G9 BLOCKED.

## 1. Obiettivo e risultato atteso

Aggiornare l’indice elaborando soltanto aggiunte, modifiche ed eliminazioni confermate.

### Risultato osservabile

- Report tipizzato con esito, conteggi e motivi per item; piano separato dall'esecuzione.
- Pubblicazione atomica del singolo batch F008; readiness emessa separatamente, solo dopo verifica.

## 2. Stato, perimetro e dipendenze

### Stato

| Stato | Perimetro |
|---|---|
| **APPROVED** | Hervé ha approvato F012-D01–D07, i massimi numerici V1, il freeze delle firme e dei campi v1.2 (invariati in §4) e l'opzione C per il supporto piattaforme (§5). Ownership, isolamento, recovery e readiness sono requisiti, non verifiche di implementazione. |
| **IMPLEMENTED** | A `e9f73f0`: modelli passivi e primitive private rigorose con gate. A `bff4bf4`: produzione privata delle evidenze. A `26f64ca`: piano iniziale privato e dry-run terminale, senza osservazione dello store. Nessuna esecuzione o abilitazione produttiva; API F004–F011 invariate. |
| **APPROVED (2B-E1A)** | Contratto privato di osservazione/evidenza e passaggio dell'inventario precedente (§5). Nessuna nuova API pubblica o autorizzazione a implementare; emissione dell'inventario fidato **DEFERRED**. |
| **VERIFIED** | Firme e vincoli upstream riscontrati nei sorgenti a `caba04e`; P2-01–P2-08 E02 e le decisioni F010/F011 restano normativi nei rispettivi perimetri. |
| **PROPOSED (2B-P2A)** | P2-L01–P2-L08 formalizzano il lifecycle; non modificano le decisioni approvate, i gate o le firme pubbliche. |
| **APPROVED (2B-P2C)** | Requisiti P2-L01–P2-L08, budget lifecycle, manifest e recovery v1.12, confine rigoroso privato F008 e policy rollback, nei limiti del §5 v1.13. Lo stato PROPOSED delle sezioni v1.11–v1.12 è storico. |
| **NOT VERIFIED** | Provenienza e isolamento del writer, gate nativo e rilascio dopo crash, durabilità del registro, riconciliazione, integrazione rigorosa F008 e portabilità del lifecycle. La qualificazione Linux e macOS rimane quella di §5, senza estensioni. |
| **DEFERRED** | Autorizzazione e abilitazione produttiva F023/F036; ulteriori esclusioni sotto «Fuori scope». |

### In scope

- Aggiunti/modificati: policy, read, chunk, embed, store.
- Eliminazioni verificate: rimuovere il documento e i suoi figli tramite F008; esclusione e incertezza restano distinte.
- Skip solo se fonte e pubblicazione corrente sono compatibili e complete; un cambio di solo mtime non richiede rechunking.
- Dry-run rigoroso, al massimo un batch atomico per job, riconciliazione esplicita e readiness separata.

### Fuori scope

- Scheduling e file watching; responsabilità E05.
- **DEFERRED:** avanzamento/replace del baseline F005, best-effort, checkpoint multi-batch, retry automatici, persistenza/trasporto delle attestazioni, cache durevole, CLI e cloud. Nessuna integrazione F013+. Le mutazioni di produzione restano subordinate ai contratti approvati F023/F036.

### Dipendenze

- [F005 — Repository Change Detection](../E01-repository-intelligence/F005-repository-change-detection.md)
- [F007 — Code-Aware Chunker](F007-code-aware-chunker.md)
- [F008 — Knowledge Store](F008-knowledge-store.md)
- [F009 — Embedding Provider](F009-embedding-provider.md)
- [F006 — Text Chunker](F006-text-chunker.md), [F010 — Semantic Search](F010-semantic-search.md), [F011 — Hybrid Search](F011-hybrid-search.md)
- [Contratto condiviso E02](E02-SHARED-CONTRACT.md); accesso protetto F004.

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

- Vista corrente verificata, inventario pubblicato fidato quando presente, policy F004, pipeline versionata e spazio F009 esatto. Un `ChangeSet` isolato non prova provenienza, copertura o assenza.
- Budget espliciti, modalità dry-run e autorizzazione F008 obbligatoria all'esecuzione mutante.

### Comportamenti obbligatori

- Pianificare e validare prima di pubblicare. Riconciliare replay o crash contro lo stato osservato; mai riutilizzare alla cieca piano, token o autorizzazione.
- Nessun avanzamento F005 e nessuna readiness implicita, neppure dopo commit o con zero risultati.

### Invarianti

- Nessun risultato parziale deve essere presentato come completo.
- Errori, fallback e dati non disponibili devono essere distinguibili da un risultato negativo valido.
- Le collezioni restituite devono avere ordine deterministico quando l’ordine non è semanticamente significativo.
- Percorsi e identificatori devono usare una rappresentazione normalizzata e documentata.
- La feature deve essere idempotente quando ripete la stessa operazione sullo stesso snapshot, salvo esplicita eccezione documentata.

## 4. Contratti tecnici

### Decisioni architetturali

| ID | Requisito V1 | Alternativa non scelta | Sicurezza / compatibilità | Test discriminante | Implementazione da verificare | Stato |
|---|---|---|---|---|---|---|
| F012-D01 | Piano protetto, dry-run terminale; inventario con discovery limitata fuori da F005. | `detect_changes()` o limite soltanto a scansione conclusa. | Nessun DB/baseline mutato; F005 invariato. | Bootstrap, dry-run su DB assente, traversal oltre cap. | Adapter limitato da convalidare contro F005. | **APPROVED** |
| F012-D02 | Baseline indipendente; un intento privato per batch e riconciliazione esplicita pre/post. | Replay automatico o transazione distribuita. | Nessun avanzamento F005 né fiducia in un record mancante. | Crash a ogni confine, diff pre/post e recovery negato. | Backend durevole e autorità recovery. | **APPROVED** |
| F012-D03 | Reuse protetto esatto; provider fidato configurato a 32 elementi per batch. | Cache cross-repository o lettura privata di generazioni obsolete. | F006–F009 invariati; nessun egress/fallback. | Digest, spazio, pipeline, copertura e conteggio dispatch. | Validazione della composizione locale di produzione. | **APPROVED** |
| F012-D04 | Store dedicato, unico writer isolato, gate non bloccante del sistema operativo e un batch con CAS per target F008. | Writer indipendenti coordinati solo via lock SQLite/token. | Nessuna CAS globale inventata; caller non può bypassare il gate. | Contesa, owner crash, writer estraneo, invalidazione, rollback. | Prova multipiattaforma dell'isolamento e del gate. | **APPROVED** |
| F012-D05 | Inventario indipendente; `observed_snapshot` monouso, emissione esplicita per scope esatto. | Conteggio righe o descrittori cached/rinnovati automaticamente. | Nessuna autorità dai descrittori; F010/F011 invariati. | Zero-chunk mancante, extra, scope e token stale, apertura/scrittura concorrente. | Evidenza operativa di ownership; nessuna garanzia live. | **APPROVED** |
| F012-D06 | Autorità distinta per lettura, mutazioni, recovery ed emissione; fail-closed e diagnostica redatta. | Authorizer permissivo, adozione automatica o purge su esclusione. | F004/F008 invariati; abilitazione produttiva condizionata a F023/F036. | Diniego, revoca, esclusioni, cause/context e nessun egress. | Integrazione produttiva e operazioni amministrative separate. | **APPROVED** |
| F012-D07 | Cap numerici cumulativi, serializzazione F008 autorevole, cancellazione cooperativa. | Derivare RSS/tempo dal payload o spezzare il job. | Nessun prefisso mutante; limiti F008/F009 preservati. | Esatto/oltre cap e guasti/timeout durante verifica e commit. | Convalida dei contatori, del preflight e dei punti di cancellazione. | **APPROVED** |

### D01 — Pianificazione e dry-run

- **Iniziale:** usare tutti i file dell'inventario osservato a budget (§D07), anche quando `compare_snapshots(None, current)` restituisce un delta vuoto. `collect_snapshot(policy, ...)` è il riferimento F005 per la semantica, non prova un traversal a budget. Un bootstrap mutante richiede uno store preesistente con provenienza nota, inizializzato separatamente e con autorità esplicita. F012 non apre né crea database.
- **Incrementale:** confrontare l'ultimo inventario pubblicato fidato con la vista corrente via `collect_change_evidence(previous, current, policy)` e `compare_snapshots(previous, current, *, exclusions=…, verified_absent=…)`. F005 `VERIFY_ALL` legge e hasha i candidati; il risparmio riguarda chunking, embedding e scritture, non la discovery. Legare piano, snapshot, policy e repository; una lista di path o un delta non autenticato non basta.
- **No-op:** verificare la pubblicazione corrente, non solo il digest F005. Con zero mutazioni ammissibili non chiamare `apply_batch()`, non cambiare revisione o timestamp e non emettere readiness automaticamente. Un inventario mancante o non verificabile non è un no-op.
- **Dry-run:** piano terminale non eseguibile; nessuna creazione/apertura DB da parte di F012, chiamata provider, pubblicazione, scrittura del baseline, checkpoint o readiness. Sono ammessi discovery protetta, snapshot fidato fornito dal chiamante ed eventuali letture da un handle F008 già aperto in sola lettura. Senza handle o inventario non dichiarare completo il piano di mutazione: lo stato store resta non verificato. `RepositoryStateStore.load_baseline(*, policy_fingerprint=…)` è una lettura logica ma la prima connessione può creare il database e inizializzare lo schema; non usarla nel dry-run rigoroso. `detect_changes()` avanza il baseline anche senza modifiche e non va invocato.

Il piano lega internamente snapshot precedente/corrente, inventario, prove di assenza/esclusione, policy, pipeline, spazio, token e revisioni dei target osservabili. Classifica in ordine deterministico aggiunte, modifiche, sostituzioni a digest invariato, rimozioni e skip; le prove non verificabili non producono una voce classificata ma bloccano l'intero piano con `incomplete` (P3-D2). Il dry-run non attesta fattibilità del provider o dimensione esatta della pubblicazione. Il valore `undetermined` non diventa un piano mutante mediante conversione o riutilizzo.

### Confini della pianificazione pura P3 (v1.22, fase 2B-P3-R4)

Formalizza le decisioni approvate per il planner privato `_plan_incremental`. Non modifica firme, campi, motivi di fallimento, budget, F005, E02 o il comportamento runtime. Il planner è un lavoro non committato e non è accettato come implementazione completa di F012.

**P3-D1 — rename solo case.** La regola generale di E02-SHARED-CONTRACT (chiave documento, rename case-only come `Delete` + `Upsert` nello stesso batch con unicità sullo stato finale) resta invariata. F012 V1 impone nel proprio perimetro di pianificazione incrementale una restrizione più stretta: il rename solo case è rifiutato e non genera target eseguibili, né `Delete` né `Upsert`. Il rifiuto è fail-closed con categoria `conflict`, perché il vecchio e il nuovo spelling collidono sulla chiave `NFC(casefold(NFC(path)))`; non si introduce un motivo nuovo. Nessuna identità filesystem o autorità di rename è dedotta dall'uguaglianza di contenuto, e non si fondono coppie di spelling. Un supporto futuro richiede approvazione di specifica separata e qualificazione nativa per piattaforma.

**P3-D3 — ambito degli alias.** P3 verifica i gruppi di alias sull'unione degli snapshot precedente e corrente, includendo le collisioni non case (ad esempio `ß` e `ss`) sotto la chiave `NFC(casefold(NFC(path)))`. È una restrizione conservativa di F012 V1: E02 §2 consente di rifiutare coppie distinte senza fonderle silenziosamente, e questa regola non altera la semantica E02. Un gruppo di alias presente solo nel precedente è rifiutato come `conflict` con la stessa regola.

**P3-D2 — `undetermined` e fallimento dell'intero piano.** `undetermined` resta una classificazione significativa, ma P3 non emette un target per-path eseguibile. Ogni percorso security-relevant non risolvibile (assenza non verificabile, prova contraddittoria o esclusione con motivo di fallimento diverso dal diniego) blocca l'intero piano con motivo terminale `incomplete`; non esiste un piano parziale e nessun sottoinsieme di target è autorizzato. Il risultato è terminale e non eseguibile. Una composizione futura può conservare diagnostica per-path, che non implica autorizzazione né completezza. Il `mode="undetermined"` della firma di `IndexingPlan` (firme v1.2, congelate) non è prodotto da P3. Il fallimento per item di §5 si applica all'esecuzione di un piano completo e autorizzato, non alla pianificazione. **Diniego e incertezza sono distinti:** una sorgente negata produce il motivo terminale `source_denied` e non `incomplete`; un'evidenza di sicurezza non determinata produce `incomplete`. Entrambi bloccano l'intero risultato di pianificazione e nessuno dei due produce target.

**P3-D4 — esclusione di una fonte pubblicata.** Se una fonte già pubblicata diventa esclusa, P3 blocca il job con motivo terminale `policy_changed`. Il motivo identifica uno stato di esclusione che richiede riconciliazione con la policy; non implica necessariamente che il fingerprint della policy sia cambiato. L'esclusione non autorizza cancellazione, lettura o pubblicazione alternativa: P3 non emette target `excluded` né `deleted` per questo caso.

**P3-M1 — provenienza del precedente.** Il confronto strutturale accetta `RepositorySnapshot` validi solo come confronto puro e privato. Non stabilisce ownership, provenienza, autorità di pubblicazione, identità del repository o autorizzazione alla cancellazione. La composizione produttiva deve richiedere una `PublicationReceipt` valida secondo il contratto esistente (§5, Confine di fiducia; §5, Inventario precedente fidato) e verificarla prima che un'operazione di produzione dipenda dallo stato precedente. Questa revisione non definisce emissione né verifica della ricevuta.

**P3-M2 — policy e repository.** Il `policy_fingerprint` fornito dal chiamante è confrontato solo con i due snapshot; non è una policy live verificata. L'identità del repository non è legata, perché `RepositorySnapshot` non la contiene (§5, Proiezione F005 senza I/O aggiuntivo). Prerequisiti per l'esecuzione futura, da stabilire nella composizione: identità del repository, precedente pubblicato fidato, policy corrente verificata, identità dello snapshot e contesto di pubblicazione richiesto.

**P3-M3 — `unchanged` e skip.** P3 non emette `unchanged` come target eseguibile. L'uguaglianza di contenuto F005 non prova equivalenza di pubblicazione. Uno skip di pubblicazione richiede digest raw, policy, fingerprint della pipeline, spazio a cinque campi e copertura completa della pubblicazione (§4, D03, Ingestione e riuso). P3 non esegue questi controlli e non dichiara skip. Per la stessa ragione P3 non determina `no_op` (mode `incremental` con zero target): la determinazione richiede la verifica della pubblicazione corrente (§4, D01 No-op), ed è rinviata alla composizione. La classificazione `replaced` non è prodotta da P3: richiede contesto di pipeline e pubblicazione non presente negli input del planner e resta rinviata alla composizione di produzione. P3 non introduce target `replaced`.

**P3-M4 — dry-run e completezza.** Il piano P3 è preliminare, non autorevole e non eseguibile. `dry_run=True` è fisso e non è un meccanismo di autorizzazione: non prova provenienza, ownership, completezza della pubblicazione o readiness, e non autorizza cancellazioni o pubblicazioni. P3 non esegue verifica dello store e non può produrre da solo un piano di mutazione completo; senza handle e inventario fidato il piano non è dichiarato completo (§4, D01 Dry-run). La composizione produttiva deve applicare i prerequisiti di esecuzione di F012, incluso il rifiuto di `run()` per dry-run e provenienza estranea (§4, Firme V1 approvate). `run()` e l'attivazione del broker restano non implementati.

### D02 — Baseline, crash e riconciliazione

Il baseline F005 non costituisce un registro dei commit F008. V1 non chiama `commit_baseline(snapshot, *, expected_baseline_id=…)` né `replace_baseline`; un avanzamento esplicito CAS richiede approvazione futura, dopo verifica F008, senza atomicità fra DB. Non riscrivere un baseline più recente.

**Intento locale durevole obbligatorio (APPROVED):** sotto il gate del writer (§D04), prima dell'unica chiamata mutante la composizione registra e conferma durevolmente un intento pendente con ID job, ownership, token pre-atteso, inventari pre e post attesi, target/azioni/CAS, evidenza di snapshot e impronte delle pubblicazioni attese (incluse proiezioni chunk/simboli/vettori e a zero chunk). Custodire fuori dalla root, con accesso privato come per lo store; nessun testo, vettore, credenziale, grant riutilizzabile o export diagnostico. Mantenere un solo intento pendente e l'ultimo inventario confermato; non è un checkpoint di lavoro né un'attestazione durevole. Non invocare `apply_batch()` se l'intento non è confermabile. Backend, aggiornamento durevole, recovery e gestione crash del registro sono **NOT VERIFIED**; senza questi prerequisiti, niente esecuzione mutante nella composizione produttiva.

| Interruzione | Comportamento |
|---|---|
| Prima o durante il provider | Nessun `apply_batch()` ammesso; scartare candidati/output volatili. Al restart verificare ownership e inventario confermato prima di un nuovo piano. |
| Dopo il provider, prima della transazione | Senza intento confermato non si è potuto mutare; con intento pendente assumere esito ignoto al restart anche se l'operatore ritiene che la chiamata non sia partita. |
| Durante la transazione | F008 e SQLite determinano commit o rollback del singolo batch. Processo interrotto o `CommitOutcomeUnknownError` non prova rollback. Non rilanciare il batch. |
| Dopo commit, prima dell'inventario confermato/ricevuta | Nessuna readiness. Riconciliare con l'intento; non dichiarare rollback né ripetere le mutazioni. |
| Dopo conferma, prima/durante emissione readiness | Le attestazioni non sono persistite: un crash azzera la capacità di usarle. Con inventario confermato, serve una nuova emissione esplicita dopo verifica; non ripubblicare i dati. |

**Recovery autorizzato separatamente:** acquisire il gate locale, verificare epoca/ownership/autorità e la catena dell'intento e confrontare lo stato sotto token stabile con `observe_store()`, `observe(path)`, `get_document(path)`, pagine e lookup protetti. Controllare generazioni, digest/dimensione, pipeline/spazio, identità/ordine dei chunk, simboli e vettori, documenti vuoti attesi e assenze, e verificare nuovamente la vista sorgenti. Per `not_applied` occorre il token pre e la corrispondenza integrale dello stato pre; per `applied` occorre la stessa epoca, il passaggio di revisione atteso per quel batch e la corrispondenza integrale dello stato post. Non creare intenti mutanti per un no-op noto; un caso non distinguibile o non verificabile rimane ignoto. Se protezioni F008 negano fonte, digest o slice, non bypassarle per completare la prova. Una conferma riconciliata aggiorna soltanto il registro di ownership; non invoca altre mutazioni né emette readiness. Intento assente, manomesso o ambiguo con stato non comprovabile, writer estraneo o token divergente: quarantena logica `not_ready`. Solo una nuova operazione esplicitamente autorizzata può uscire dalla quarantena, mediante prova o nuovo bootstrap; mai un replay automatico. Nessuna atomicità tra registro, filesystem, provider, baseline e SQLite.

### D03 — Ingestione e riuso

`KnowledgeStore.admit_source(path)` restituisce testo UTF-8 originale, digest raw, dimensione e legame repository/policy. Confrontare con la vista pianificata e usare lo stesso buffer in `TextChunker.chunk_text(text, source_file)` o `CodeAwareChunker.chunk_text(text, source_file, *, language=None)`. Conservare BOM, CRLF, coordinate in code point, ID `c1:`, metadati/simboli F007 e fallback tipizzato. Non riscrivere il testo e non chiamare `chunk_file()` su un buffer già ammesso. La discovery F005 e la rilettura di ammissione F008 prima della pubblicazione restano letture distinte.

Saltare una pubblicazione solo se digest raw, policy, fingerprint canonico della pipeline, spazio a cinque campi e copertura completa concordano. Riutilizzare un vettore solo se una lettura pubblica protetta prova autorizzazione corrente, generazione attiva, corrispondenza del digest UTF-8 esatto del chunk, pipeline e spazio identici, vettore valido e copertura completa della pubblicazione di origine. Non riutilizzare da altri repository, spazi ignoti, fonti vecchie non autorizzate, cache nascoste o SQL privato. F008 può negare la rilettura della vecchia generazione quando la sorgente corrente non coincide: non aggirarlo. Rigenerare i mancanti con `ProviderRegistry.resolve(space)` e `embed_texts(texts)`, in sequenza e senza retry/fallback. Comporre un `EmbeddingSet` completo in ordine di ordinale, anche vuoto con spazio esplicito. Un errore provider tardivo impedisce l'intero batch; il provider hash non attesta qualità semantica.

### D04 — Pubblicazione e CAS

Preparare e validare tutte le `Publication` tipizzate, le prove di cancellazione e i target prima di mutare. Chiamare al massimo una volta `apply_batch(changes, *, authorization=…)`, solo con target distinti e autorizzazione esplicita. `Upsert` copre sorgente nuova/digest cambiato, `Replace` pubblicazione diversa con digest raw invariato, `Delete` rimozione verificata. Un rename consuma due target. F012 applica i propri cap prima di invocare F008 e delega il conteggio canonico finale al preflight di `apply_batch()`, che rifiuta l'eccedenza prima della transazione. Non esiste uno stimatore pubblico F008 del payload: non importare helper privati né promettere una stima canonica esatta in dry-run.

Il CAS F008 usa la generazione dei documenti presenti o la revisione store per le assenze, contro un unico stato pre-scrittura. `apply_batch()` non accetta un `StoreToken` globale atteso; una scrittura estranea può lasciare validi i token dei documenti presenti. Occorrono proprietà documentata dello store e coordinamento dei writer per poter emettere ricevute fidate; osservazioni esterne non sostituiscono un CAS globale. Una mutazione materiale avanza la revisione e le generazioni cambiate; un replay identico con token corrente non scrive, ma un token stale fallisce. Non ritentare il CAS. L'atomicità copre solo la transazione SQLite F008; filesystem, provider, baseline e readiness restano indipendenti. Nessun checkpoint multi-batch o best-effort V1.

**Unico writer mediato, non writer volontariamente cooperanti.** Una composizione locale fidata controlla tutti gli handle e i grant mutanti per lo store dedicato, comprese le operazioni amministrative `invalidate`; esegue le letture di search con handle F008 in sola lettura. I client/agent non ricevono accesso scrivibile, credenziali o evidenza di mutazione e non condividono l'identità di servizio. Imporre il confine con identità/processo isolati e ACL/mode dello storage, senza ampliare la DACL F008 per dare accesso diretto ai client. La sola modalità `READ_ONLY` di un handle, il `StoreToken`, SQLite e il possesso di un file di lock non escludono un processo con accesso diretto in scrittura. F008 non applica questo mandato da solo; se l'esclusività non è verificabile o si osserva un writer estraneo, bloccare mutazioni F012, ricevute e readiness. Un writer privilegiato con accesso fuori dal confine resta fuori garanzia.

**Gate locale obbligatorio (APPROVED):** lock esclusivo non bloccante del sistema operativo su oggetto stabile e privato provisionato fuori dalla root, identificato dalla risorsa fisica e dal record di ownership (non da path alias, PID o UUID che ruota a invalidazione). Il processo fidato detiene l'handle per l'intera sezione critica: rilettura di piano/inventario/token, provider se non ancora eseguito, intento, transazione, verifica e conferma. Usare lo stesso gate per amministrazione, recovery e coppia emissione/consumo readiness. Contesa: fallire esplicitamente, senza attesa F012, steal o retry. Rilasciare in `finally`; la chiusura dell'handle/processo deve rilasciare il lock kernel, non l'intento pendente. Non rimuovere o sostituire il file di lock per sbloccare. Un solo gate per operazione, mai bloccare più store o attendere il gate dentro una transazione SQLite; acquisire prima il gate e poi accedere allo store, senza callback rientranti. L'attesa lock interna F008 rimane distinta. Primitive, isolamento e rilascio dopo crash su Windows/POSIX sono **NOT VERIFIED**; nessuna garanzia di fencing verso writer non mediati.

### D05 — Readiness fidata e freschezza

Distinguere presenza di vettori, consistenza interna, copertura del corpus dichiarato e autorizzazione corrente. L'inventario atteso proviene dall'enumerazione protetta delle fonti ammissibili e da una pipeline nota, non dalle righe SQLite. Vincolare identità repository, fingerprint policy e pipeline, spazio F009 esatto, generazioni attive e `StoreToken` a quattro campi (`store_id`, `repository_id`, `policy_fingerprint`, `store_revision`). L'inventario include i documenti a zero chunk. Verificare tramite API pubbliche i documenti nominati (digest, generazione, spazio, conteggi), gli ID/ordinali dei chunk e le proiezioni vettoriali compatibili; una parità di conteggi con identità diverse non vale. Rifiutare record mancanti o extra, inconsistenze e drift durante le pagine; osservare il token prima e dopo la verifica.

**Ownership V1 (APPROVED, NOT VERIFIED):** uno store dedicato all'intero corpus ammissibile di una singola root canonica risolta, non a un sottoinsieme scelto dopo aver visto i risultati. La composizione registra al bootstrap autorizzato uno store F008 appena creato, con inventario vuoto noto e `StoreToken` osservato. Il registro privato lega root canonica, identità F005 (la root non è esposta da `StoreToken`), policy, risorsa fisica, UUID/epoca F008, perimetro di discovery, pipeline e spazio a cinque campi. L'inventario versionato conserva l'identità delle fonti esatte (anche vuote), digest/dimensioni, snapshot F005 osservato, generazioni e identità/proiezioni pubblicate. L'identità interna dell'inventario è il digest di un manifest canonico e versionato in ordine POSIX esatto, relativo a ownership, fonti e pubblicazioni; il record lega separatamente l'identificatore F005 e il token osservati. Né il digest né la presenza di un record di configurazione sono prova di provenienza da soli: il registro è custodito dal proprietario isolato con catena di transizioni da verificare. Dopo un restart occorre ristabilire questa prova e risolvere eventuali intenti pendenti prima di ogni nuova mutazione o attestazione.

Riutilizzare lo store solo con la stessa ownership, epoca, configurazione esatta e inventario confermato o riconciliato. Non adottare righe arbitrarie, svuotare store estranei o trasferire ownership implicitamente. Cambi di root, policy, pipeline, spazio, epoca o proprietario richiedono disabilitazione del vecchio binding e provisioning autorizzato di uno store nuovo per V1; migrazione/trasferimento in-place e inventario importato sono fuori perimetro. Una `invalidate` autorizzata resta operazione amministrativa distinta; non autorizza il riuso automatico dell'epoca nuova. F008 non enumera tutti i documenti: le pagine chunk non rivelano record extra a zero chunk. Per quelli, la completezza dipende dall'epoca vuota attestata, dalla catena del writer esclusivo e dalla verifica puntuale di **ogni** documento atteso, non da una pretesa scansione completa delle chiavi. Un record extra osservato, una catena non verificabile o store sconosciuto impediscono readiness.

Dopo verifica, emettere solo per la coppia esatta `(source_file, file_suffix)`; `None` significa filtro assente, entrambi `None` l'intero corpus, e il suffisso è esatto e case-sensitive. Derivare gli attesi per l'intersezione dall'inventario verificato, non da un descrittore più ampio o da conteggi DB. F010 usa `ReadinessDescriptor`; F011 usa `LexicalReadinessDescriptor` e `HybridReadinessDescriptor`, con lo stesso conteggio attestato per i due canali, la stessa coppia e lo stesso token. La composizione passa i descrittori esistenti ai costruttori, esegue la query con gli stessi filtri/spazio su handle F008 in sola lettura e non cambia i modelli, gli errori o i codec upstream. Readiness non è autorizzazione: F004/F008 e i controlli query restano attivi.

| Esito | Significato V1 |
|---|---|
| `ready_empty` | Inventario indipendentemente verificato con zero chunk nello scope, anche con documenti vuoti verificati. |
| `ready_populated` | Identità e vettori verificati per un conteggio comune positivo; nessuna garanzia di match, latenza o successo entro i budget di search. |
| `not_ready` | Nessuna provenienza fidata, stato ignoto o verifica non completata. |
| `incomplete` | Fonte attesa, documento, chunk, vettore o scope non coperto. |
| `stale` | Token, policy, sorgenti, generazioni o criterio di freschezza non più correnti. |
| `incompatible` | Pipeline o spazio diverso, anche a parità di dimensione. |
| `corrupt` | Record extra, identità divergenti, duplicati o proiezioni invalide rispetto alla pubblicazione dichiarata. |

**Freschezza V1 approvata: `observed_snapshot`, monouso.** A richiesta esplicita, sotto lo stesso gate della query, rieseguire la verifica protetta dell'inventario, della membership e dei digest prima dell'emissione. Legare l'attestazione all'inventario, allo snapshot F005 effettivamente osservato in quella verifica, a policy/pipeline/spazio, all'istante finale e al token corrente. Un cambio di solo mtime può dare un nuovo ID snapshot senza cambiare digest o pubblicazione; non considerarlo prova di copertura diversa né aggiornare F005. La composizione consuma l'attestazione per **una sola query immediata**, nello stesso processo e prima di rilasciare il gate; scartarla al primo uso, all'abbandono, alla scadenza del budget, al restart o a drift noto. Non conservare oggetti search con attestazioni da riutilizzare; non emettere né rinnovare automaticamente in risposta a un errore o a un token stale. Un commit, un cambio di policy o un'invalidazione revocano le evidenze precedenti e richiedono una richiesta esplicita di nuova emissione. Nessuna emissione dopo job fallito, parziale, incompleto o ignoto senza riconciliazione verificata, né mentre il recovery è pendente.

Il filesystem non partecipa al gate: un'aggiunta o modifica dopo l'osservazione può non cambiare il token DB, e scansioni uguali non provano uno snapshot atomico. F008/F010/F011 continuano a rivalidare sorgenti e token, ma non promettono intercettare un file nuovo non indicizzato. Nessun TTL convertito in garanzia live o permanente; una garanzia live richiederebbe un confine snapshot/quiescenza non incluso in V1.

### Firme V1 approvate — `monthasdevmind.knowledge.indexing`

Il blocco v1.2 è congelato senza modifiche a firme, campi, default o tipi di ritorno; descrive interfacce approvate, non codice esistente. `Path`, `datetime`, `Callable` e `Literal` sono standard; `RepositorySnapshot`, `FileAccessPolicy`, `KnowledgeStore`, `MutationAuthorization`, `StoreToken`, `EmbeddingSpace`, `ProviderRegistry` e i descrittori di search sono tipi upstream. Il chiamante fidato della composizione possiede gli handle e il loro lifecycle. I valori sono immutabili, keyword-only ove costruibili e con `repr` redatto. Il commento storico sui massimi «proposti» nel blocco congelato rinvia ai massimi ora approvati in D07.

```python
class IndexingLimits:  # valori espliciti entro i massimi proposti in D07
    def __init__(
        self, *, max_eligible_files: int, max_visited_entries: int,
        max_changed_files: int, max_deleted_files: int, max_mutation_targets: int,
        max_source_bytes: int, max_chunks: int, max_symbols: int,
        max_chunk_utf8_bytes: int, max_embedding_inputs: int,
        max_provider_batches: int,
        max_embedding_input_bytes: int, max_embedding_coordinates: int,
        max_verification_pages: int,
        max_elapsed_seconds: float,
    ) -> None: ...

class IndexingJob:
    def __init__(
        self, *, space: EmbeddingSpace, limits: IndexingLimits,
        dry_run: bool = False,
    ) -> None: ...

class IndexingItemResult:  # prodotto da F012; reason è un codice fisso
    item_number: int
    outcome: Literal["processed", "skipped", "deleted", "failed", "not_applied"]
    reason: str
    def to_dict(self) -> dict[str, object]: ...

class IndexingPlan:  # opaco, emesso da plan(), non deserializzabile
    mode: Literal["initial", "incremental", "no_op", "undetermined"]
    dry_run: bool
    snapshot_id: str
    def to_dict(self) -> dict[str, object]: ...

class IndexingReport:  # prodotto da F012
    outcome: Literal["applied", "no_op", "not_applied", "commit_unknown",
                     "committed_unverified"]
    processed: int
    skipped: int
    deleted: int
    failed: int
    duration: float  # secondi monotoni
    snapshot_id: str
    items: tuple[IndexingItemResult, ...]
    def to_dict(self) -> dict[str, object]: ...

class PublicationReceipt:  # opaca, in-process, non esportabile
    """Provenienza, snapshot, inventario, pipeline, spazio e token verificati."""

class ReadinessPublication:  # solo composizione fidata; nessun export wire
    state: Literal["ready_empty", "ready_populated"]
    freshness: Literal["observed_snapshot"]
    observed_at: datetime  # UTC, istante del controllo finale
    hybrid: HybridReadinessDescriptor  # espone lexical e semantic per F011/F010

class IndexingError(Exception):
    category: str  # codice fisso e redatto
    report: IndexingReport | None

class IncrementalIndexer:
    def __init__(
        self, *, policy: FileAccessPolicy, store: KnowledgeStore | None,
        providers: ProviderRegistry | None, chunker: TextChunker | CodeAwareChunker,
        pipeline_fingerprint: str,
    ) -> None: ...

    def plan(
        self, job: IndexingJob, /, *,
        previous: PublicationReceipt | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> IndexingPlan: ...

    def run(
        self, plan: IndexingPlan, /, *, authorization: MutationAuthorization,
        cancelled: Callable[[], bool] | None = None,
    ) -> tuple[IndexingReport, PublicationReceipt]: ...

    def issue_readiness(
        self, receipt: PublicationReceipt, /, *,
        source_file: Path | None = None, file_suffix: str | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> ReadinessPublication: ...
```

Il chunker/configurazione e il fingerprint (SHA-256 del manifest canonico di versione, parametri e revisione della pipeline) sono legati dalla composizione fidata; né il fingerprint né il tipo del token conferiscono fiducia da soli. La costruzione non esegue I/O. Le firme non autorizzano composizioni arbitrarie: discovery a budget, registro, gate e controlli di autorità sono prerequisiti della composizione, non nuove API pubbliche F005/F008. `plan()` non chiama il provider; `store=None` ammette solo dry-run senza verifica dello store. `run()` rifiuta piani dry-run, di provenienza estranea o senza le dipendenze richieste; il no-op non chiama il provider né scrive. Un job mutante richiede handle F008 scrivibile già aperto e autorità applicabile. Una ricevuta è rilasciata solo dopo successo e verifica; resta interna alla composizione che la emette. `issue_readiness()` non muta lo store e non usa il provider: usa i massimi D07 per la verifica, non riapre il job mutante e rivalida scope, corpus e token. Per esiti non pronti solleva `IndexingError` redatto con categoria corrispondente; niente descrittori parziali.

Ordinare gli item per percorso POSIX esatto nel piano e usare numeri locali al piano nell'export; nessun percorso nell'output diagnostico. `to_dict()` usa allowlist JSON `schema_version: 1`: piano (`mode`, `dry_run`), item (`item_number`, `outcome`, `reason`), report (`outcome`, `processed`, `skipped`, `deleted`, `failed`, `duration`, `items`). `snapshot_id` è disponibile solo nella composizione fidata, non esportato; escludere token, hash, testo, vettori, metadati arbitrari e cause raw. I guasti sono errori, non un report di successo; eventuale report allegato distingue rollback certo, esito ignoto e commit certo non verificato, senza spacciare candidati per pubblicati. `not_applied` non è uno skip. Interruzioni cooperative prima del commit non avviano nuove operazioni; dopo l'inizio della transazione non promettere preemption, determinare e comunicare lo stato accertabile.

### Chiarimenti dei modelli v1.4 (APPROVED in Fase 2A-C2)

Le firme e i campi v1.3 restano invariati. `IndexingLimits` richiede tutti gli argomenti espliciti; i massimi approvati non cambiano e non sono default. Rifiutare i valori fuori limite, senza ridurli silenziosamente; i limiti non conferiscono autorità sulle risorse. Il limite di 32 input per batch provider e il tetto di 128 MiB del payload canonico non sono nuovi argomenti. `IndexingJob` espone soltanto `space`, `limits` e `dry_run`, senza campi pubblici per identità del job, identità repository o modalità del lifecycle. Identità, root e scope vengono legati dalla composizione fidata, non dal chiamante. Il piano opaco custodisce internamente le evidenze D01: l'export non permette di ricostruire un piano, un grant o una prova di assenza.

**Motivi per item.** La coppia `(outcome, reason)` è un'unione chiusa di coppie di letterali con i soli valori seguenti. La tipizzazione interna può usare `Literal`; l'annotazione pubblica `reason: str` e il valore JSON stringa restano invariati. Rifiutare ogni altra coppia, senza normalizzazione o inoltro di messaggi upstream.

| `outcome` | `reason` ammessi | Condizione |
|---|---|---|
| `processed` | `added`, `modified`, `replaced` | Aggiunta, aggiornamento per digest diverso o sostituzione a digest invariato, rispettivamente; solo a commit e verifica completati. |
| `skipped` | `unchanged`, `excluded` | Pubblicazione invariata e verificata, oppure esclusione di una fonte che il registro fidato prova non essere mai stata pubblicata nell'epoca corrente. Un'esclusione di una fonte pubblicata, un diniego o un'assenza incerta non sono skip. |
| `deleted` | `verified_absence` | Rimozione effettiva, autorizzata, commessa e verificata; non una semplice osservazione di assenza o un candidato `Delete`. |
| `failed` | `invalid_plan`, `configuration`, `limit`, `source_denied`, `mutation_denied`, `source_changed`, `policy_changed`, `conflict`, `provider_failure`, `store_unavailable`, `timeout`, `cancelled`, `not_ready`, `incomplete`, `stale`, `incompatible`, `corrupt` | Solo guasto attribuibile con evidenza a quell'item. Un guasto globale o un commit ambiguo non identifica un item fallito. |
| `not_applied` | `batch_not_applied`, `outcome_unknown`, `verification_pending` | Candidato senza pubblicazione verificata. Il motivo distingue rispettivamente mancato commit certo, commit ignoto e commit certo non verificato. Il solo outcome dell'item non prova assenza di scritture. |

**Invarianti dei report.** `items` è una tupla di `IndexingItemResult` immutabili. Gli item sono numerati da 1 nel piano completo, nell'ordine POSIX esatto dei target. Il report conserva quei numeri in ordine strettamente crescente, anche se omette item non classificabili; non rinumera gli item. Ciascun contatore è un intero non negativo (non `bool`) ed è uguale al numero di item del proprio outcome. La somma dei quattro contatori più il numero di `not_applied` è `len(items)`. `duration` è finita, non negativa e misurata in secondi monotoni dall'inizio della pianificazione alla conclusione osservata; non è una garanzia di latenza. `snapshot_id` è l'identificatore F005 della vista corrente legata al piano, non un identificatore inventato per un errore senza snapshot. Non allegare un report se manca un piano attendibile, uno snapshot valido o una classificazione supportata da evidenza.

| Outcome del report | Condizioni e item consentiti |
|---|---|
| `applied` | Unico batch commesso e stato post-pubblicazione verificato integralmente. Almeno un `processed` o `deleted`; gli altri item sono `skipped`. Nessun `failed` o `not_applied`. Non basta il commit. |
| `no_op` | Nessuna pubblicazione materiale e stato corrente verificato per l'intero piano. Solo `skipped`, anche nessun item. Nessun provider, batch o avanzamento F005; non è un dry-run né lo stato di uno store ignoto. |
| `not_applied` | Nessuna chiamata mutante iniziata oppure mancato commit accertato. Solo `skipped`, `failed` e `not_applied` con `batch_not_applied`. |
| `commit_unknown` | Una chiamata mutante potrebbe aver commesso, senza evidenza conclusiva. Solo `skipped`, `failed` per guasti indipendentemente accertati e `not_applied` con `outcome_unknown`. Categoria `commit_unknown` prioritaria rispetto al sintomo (anche cancellazione o timeout). |
| `committed_unverified` | Commit materiale certo ma verifica integrale non conclusa o negativa. Solo `skipped`, `failed` per guasti accertati e `not_applied` con `verification_pending`. La categoria dell'errore identifica il blocco della verifica, non un rollback. |

Gli ultimi tre outcome possono comparire solo in un report allegato a `IndexingError`, non come esito normale di `run()`. I tre impongono contatori `processed = deleted = 0`; `failed` può essere zero se il guasto riguarda il job. Un `skipped` in un report di errore descrive solo una classificazione già verificata, non prova completezza. Il dry-run restituisce solo un piano; tentare `run()` con quel piano è `invalid_plan`, senza report di esecuzione. Una cancellazione riconosciuta prima del commit con mancata applicazione certa è `cancelled` (`not_applied` se c'è un report); con commit ignoto o certo non verificato vale la matrice. Non trasformare in cancellazione retroattiva un esito già verificato. Il recovery pendente blocca nuovi job mutanti e readiness con `not_ready`, senza emettere un nuovo report di esecuzione né riscrivere il report originario. Solo riconciliazione esplicitamente autorizzata secondo D02; nessun replay o avanzamento del baseline.

**Confine di fiducia (APPROVED).** L'emissione di `PublicationReceipt` e l'emissione fidata di `ReadinessPublication` restano **DEFERRED** oltre la Fase 2A. La ricevuta non ha costruttore pubblico, codec o persistenza automatica. Un valore strutturalmente valido, un token F008 o descrittori F010/F011 non provano proprietà, copertura, commit o autorizzazione. `IndexingJob` non conferisce autorità di mutazione o readiness, e nessuno di questi valori autorizza l'avanzamento del baseline F005. Le evidenze di pubblicazione, inventario (incluse le fonti a zero chunk), scope e token restano private alla composizione; nessuna factory permissiva.

**NOT VERIFIED.** Restano da verificare la validazione delle coppie outcome/motivo e dei contatori, la precedenza dell'esito di commit in presenza di cancellazione, la redazione delle eccezioni con un `except` attivo e l'isolamento delle evidenze private. La registrazione non verifica discovery, ownership, coordinamento o recovery e non abilita la produzione.

### D07 — Risorse e cancellazione

I limiti upstream sono simultanei e inclusivi; un job F012 non può alzarli. MiB/GiB indicano potenze di 1024.

| Confine | Limite upstream verificato |
|---|---|
| F006/F007 | 10.000 chunk, 16.777.216 code point cumulativi nei chunk; AST Python: 262.144 code point di input, 32.768 nodi, profondità 128. |
| F008 sorgente/documento | Minore tra cap F004 e 1 MiB raw, al massimo 1.048.576 code point; 10.000 chunk, 32.768 simboli, 64 MiB di testo chunk UTF-8 e 64 MiB di BLOB vettoriali per documento. |
| F008 batch e storage | 32 target distinti e 128 MiB di payload canonico (envelope, testo escapato e vettori Base64 inclusi). Pagine fino a 100 righe/8 MiB; SQLite `SQLITE_LIMIT_LENGTH` 4 MiB; DB principale fino a 1 GiB; attesa lock 1 ms–5 s, default 2 s. Journal e temporanei non compresi nel cap DB. |
| F009 | Dimensione 1–2.048; batch interno 1–64; fino a 256 input per `embed_texts()`, 4 MiB UTF-8 per item, 8 MiB complessivi, 262.144 coordinate per chiamata. Nessun hard timeout nel provider locale integrato. |

### Massimi job V1 approvati da Hervé

Questi massimi sono requisiti applicativi **APPROVED**, inclusivi e cumulativi nei rispettivi ambiti, da applicare congiuntamente ai limiti upstream più restrittivi. È ammesso al massimo un batch F008 per job e nessun batch in dry-run o no-op. L'applicazione effettiva dei limiti F012 è **NOT VERIFIED**.

| Contatore | Massimo | Classe e motivazione |
|---|---:|---|
| File ammissibili per inventario | 1.024 | **HARD APPLICATION LIMIT**; limita i riferimenti di ownership e i lookup puntuali, inclusi i documenti vuoti. |
| Voci visitate dalla discovery, incluse escluse e directory | 8.192 | **HARD APPLICATION LIMIT** sul totale delle visite del job, anche ripetute; impedisce che poche fonti ammissibili nascondano un traversal senza limite. |
| File nuovi/modificati o da ripubblicare | 24 | **HARD APPLICATION LIMIT**; lascia spazio a rimozioni nello stesso batch. Include bootstrap, anche su store nuovo per cambio pipeline, non gli skip. |
| Rimozioni verificate da pubblicare | 8 | **HARD APPLICATION LIMIT**; limita l'impatto di una cancellazione estesa. Un rename conta in entrambe le categorie. |
| Target distinti complessivi | 32 | **HARD APPLICATION LIMIT** F008 e F012 V1: 24 + 8, senza sostituire i limiti separati. |
| Byte raw sorgenti | 64 MiB | **HARD APPLICATION LIMIT** sui byte di discovery/ammissione ammessi al job, inclusi passaggi ripetuti; limita il volume elaborato senza promettere un tetto alle riletture interne F008. Resta il cap F004/F008 per fonte. |
| Chunk e loro UTF-8 per pubblicazione | 4.096 e 8 MiB | **HARD APPLICATION LIMIT** cumulativi; limitano record e amplificazione da overlap indipendentemente da quanti input siano riusati. |
| Simboli da pubblicare | 8.192 | **HARD APPLICATION LIMIT** cumulativo; due simboli per chunk come ordine di grandezza di budget, non rapporto imposto ai documenti. |
| Input embedding e loro UTF-8 | 2.048 e 8 MiB | **HARD APPLICATION LIMIT** sui mancanti/rigenerati, contando ogni input effettivo e duplicati; 2.048 consente al massimo 64 gruppi pieni da 32. |
| Coordinate vettoriali | 2.097.152 | **HARD APPLICATION LIMIT**, massimo separato sia per coordinate di tutti i vettori candidati (anche riusati) sia per coordinate richieste a F009; equivale a 16 MiB binary64 raw per contatore. Vincola job ad alta dimensione prima del limite input. |
| Dispatch provider | 64 batch, fino a 32 input per batch | **HARD APPLICATION LIMIT**; allinea granularità di annullamento al batch configurato ed evita passaggi non contabilizzati. |
| Payload canonico F008 | 128 MiB | **HARD APPLICATION LIMIT** upstream, mantenuto V1 perché F008 è l'unico misuratore canonico pubblico al confine di mutazione; include escaping, metadati e Base64. |
| Chiamate di pagina per verifica | 256 | **HARD APPLICATION LIMIT** totale per operazione, anche pagine vuote/terminali e proiezioni separate; limita round trip quando F008 accorcia le pagine. |
| Tempo job | 60 s monotoni | **CONFIGURABLE LIMIT** cooperativo, massimo approvato, non deadline forzata; impedisce di avviare nuovo lavoro dopo spesa/attesa eccessiva. |

`IndexingLimits` richiede valori positivi espliciti: una composizione può configurare solo valori uguali o più bassi dei massimi F012 esposti, senza superare i limiti F008/F009. L'approvazione riguarda i massimi, non introduce default nella firma congelata. Payload canonico e granularità provider restano fissi in V1. Il writer fidato crea direttamente il provider locale con `batch_size=32` e lo registra; chiama `embed_texts()` con al più 32 elementi e verifica prima di ogni chiamata i tetti F009 (anche byte e coordinate). Ogni chiamata non vuota corrisponde a un singolo hook per questa configurazione; `ProviderRegistry.resolve()` da solo non prova la granulometria. Una configurazione non verificabile è rifiutata, non aggira il wrapper né chiama l'hook privato. Non riempire il job fino a un limite ignorando gli altri.

Applicare i contatori durante raccolta/preparazione, prima di trattenere nuovo payload o invocare altro lavoro. Le cardinalità dei chunk e simboli possono essere note solo dopo una chiamata bounded al chunker upstream per un documento; scartare l'eccedenza prima di accumulare candidati o mutare. Il conteggio dei byte di ammissione via `admit_source()` può essere confermato solo a ritorno: pre-caricare il budget con la dimensione osservata, verificare digest/dimensione e respingere l'eccedenza; una singola rilettura interna F008 non è preemptibile. I cap byte misurano il lavoro ammesso da F012, non tutte le letture effettive dal filesystem. Contare le visite durante un'enumerazione streaming protetta iniettata dalla composizione, con regole di eleggibilità compatibili con F005/F004 e prove pubbliche F005 per assenza; non proporre una nuova API upstream. È **OPEN** la verifica dell'adapter (incluse equivalenza e contabilizzazione): `collect_snapshot()` materializza la scansione, un cap post-raccolta non soddisfa il traversal a budget. Senza capacità dimostrata, non ammettere il job mutante o attestare readiness per quella composizione.

**ESTIMATED RESOURCE USE:** 16 MiB di coordinate raw producono circa 21,3 MiB di solo Base64 se interamente serializzate; testo escapato, metadata, strutture Python, indici, journal, proiezioni e riletture aggiungono costi. Non accumulare corpo completo del corpus, serializzazioni duplicate o tutte le pagine; conservare evidenze/minimi riferimenti e il solo batch limitato. **NOT GUARANTEED:** limite rigido a RSS, CPU, latenza/tempo effettivo, spazio totale su disco, righe SQLite visitate o byte letti internamente. Il conteggio canonico autorevole è nel preflight F008 prima della transazione SQLite: l'intento del coordinatore può già esistere, ma nessun dato indice viene pubblicato se il cap è superato. Non riprodurre il codec privato per anticipare quel controllo.

La finestra del job parte con la pianificazione e comprende attesa fra piano ed esecuzione, lavoro e verifica post-commit. Un'emissione esplicita separata ha propri contatori e finestra entro gli stessi massimi applicabili; non può rendere valido un job mutante fallito. Controllare tempo/cancellazione a confini di fase, file, chiamata provider e pagina, e immediatamente prima di chiamare `apply_batch()`. Nessuna garanzia di preemption della lettura, del provider o del commit, né nuovo blocco F012 dentro SQLite. Esaurimento prima della transazione: niente pubblicazione. Esaurimento dopo un commit già avvenuto: `committed_unverified` se il commit è noto, altrimenti `commit_unknown`, nessun successo o readiness; riconciliazione esplicita, nessun replay o rollback implicito.

### Compatibilità

- Non rinominare o rimuovere API esistenti senza un piano di migrazione e test di compatibilità.
- Non importare moduli opzionali all’avvio se la relativa integrazione non è abilitata.
- Nessun side effect all’import del modulo.

## 5. Regole, errori e sicurezza

### Errori e casi degradati

- Categorie pubbliche V1 di `IndexingError`: `invalid_plan`, `configuration`, `limit`, `source_denied`, `mutation_denied`, `source_changed`, `policy_changed`, `conflict`, `provider_failure`, `store_unavailable`, `timeout`, `cancelled`, `commit_unknown`, più gli esiti di readiness non riusciti in §D05 (incluso `corrupt`). Un fallimento di un item impedisce il batch, non autorizza il salto silenzioso. Nella pianificazione, invece, una prova non verificabile blocca l'intero piano con `incomplete` e non esiste un batch parziale (P3-D2).
- Il rollback F008 accertato e l'esito di commit ignoto sono distinti; l'assenza già verificata con CAS corrente può essere un no-op idempotente.
- Sostituire il chaining obbligatorio v1.0 con diagnostica fissa senza `__cause__`/`__context__` sensibili, anche dentro un `except` attivo del chiamante. Nessun traceback con locali, nessun `except Exception: pass`, nessun retry/fallback silenzioso.

#### Mapping errori v1.4 (APPROVED in Fase 2A-C2)

| Scenario verificato al confine F012 | Categoria pubblica esistente |
|---|---|
| Argomento o configurazione non validi, incluso uno spazio malformato | `configuration` |
| Piano dry-run, estraneo, non ammesso, incoerente o con target duplicati | `invalid_plan` |
| Superamento di un limite numerico non temporale (F012 o upstream) | `limit` |
| Accesso alla fonte negato / variazione accertata di sorgente | `source_denied` / `source_changed` |
| Prova di assenza non verificabile, senza diniego o variazione accertata | `incomplete` |
| Grant F008 assente o rifiutato / policy cambiata durante piano o job | `mutation_denied` / `policy_changed` |
| CAS F008 fallito oppure collisione di alias nel batch | `conflict` |
| Provider non disponibile, errore di esecuzione o output non valido | `provider_failure` |
| Store non utilizzabile (I/O, busy F008, schema non supportato) | `store_unavailable` |
| Tempo esaurito / cancellazione cooperativa riconosciuta | `timeout` / `cancelled`, soggetti alla precedenza dell'esito di commit |
| Commit ambiguo della chiamata mutante | `commit_unknown` |
| Recovery pendente, gate indisponibile per contesa o ownership/esclusività non dimostrabili | `not_ready` |
| Identità di ownership osservata incompatibile con il registro fidato, record estranei o corruzione accertata | `corrupt` |
| Verifica readiness: copertura non completa / token, policy, sorgenti o generazioni non correnti / pipeline o spazio differente | `incomplete` / `stale` / `incompatible` |

Classificare per evidenza e fase, non per stringa upstream. Un input malformato non equivale a uno spazio valido ma incompatibile con l'attestazione; una provenienza non dimostrabile non equivale a una divergenza accertata. Fuori da una chiamata mutante ambigua, usare la categoria specifica riscontrata, senza ridurla a `not_ready`; nessun nuovo codice per recovery o ownership e nessuna nuova sottoclasse pubblica di `IndexingError`. Errori previsti: messaggio fisso, nessun testo sorgente/query, path, digest, vettore, payload o eccezione raw di provider o SQLite, nemmeno attraverso `__cause__`, `__context__` o traceback formattato. Provare il caso con `except` attivo del chiamante. Non convertire errori di programmazione inattesi in report di successo.

### D06 — Sicurezza e privacy

- Mai bypassare F004, verificare root/policy e sorgente aperta; non dedurre sicurezza universale per hard link di sorgente e reparse point Windows dai controlli dei link del DB. TOCTOU e revoca tra controlli restano possibili.
- Separare accesso, ammissione e autorità di mutazione; nessun authorizer permissivo in produzione, permessi impliciti per agenti o mutazione baseline. F023/F036 restano la condizione per abilitare mutazioni di produzione. Test solo con authorizer controllati.
- Nessun SQL privato, esecuzione sorgenti o egress di default. Selezionare provider locali fidati; il registry non è un sandbox. Rispettare storage F008 privato locale, modalità POSIX, DACL Windows, sidecar e regole sui link; non creare una seconda persistenza informale.
- Nessun testo, percorsi, hash, vettori o payload provider in log/errori/report serializzati. Non registrare argomenti, buffer, simboli, segreti o dati di autorizzazione.

| Autorità | Confine V1 approvato |
|---|---|
| Discovery, dry-run e ammissione | Caller fidato con scope di lettura F004, inclusi controlli su root e oggetto aperto; per letture DB un handle F008 in sola lettura già aperto. Non richiedere grant mutante per dry-run, non concederne uno come effetto collaterale. Un diniego blocca la parte non verificabile, senza provider o scrittura. |
| Mutazione | `MutationAuthorization` F008 è evidenza opaca; il `MutationAuthorizer` iniettato deve accettarla per azione, repository, target e fingerprint policy. Non è un booleano di fiducia e non deriva da piano, accesso F004 o agent. Non aggirare i controlli F008, anche per create/migrate/invalidate, che rimangono esterni. |
| Recovery | Autorità operativa esplicita e distinta dal grant originale: consente ispezione protetta e aggiornamento del registro privato per l'epoca indicata, non scrittura F008/baseline. Un eventuale nuovo job richiede grant nuovo. |
| Readiness | Solo emissore fidato della composizione che possiede il registro e il gate, con accesso protetto allo scope. Autorità di emissione distinta da grant mutante e dal chiamante della query. Nessuna autorizzazione è trasmessa dal descrittore. |

L'authorizer F008 controlla prima della transazione e non offre a F012 una revoca atomica rispetto al commit. Serializzare le invalidazioni mediate sotto il gate e controllare policy/autorità ai confini; se si scopre drift dopo il commit, non dichiarare rollback né readiness. Solo authorizer controllati nelle fixture. **Autorizzazione produttiva DEFERRED:** dipende da futuri contratti F023/F036 approvati e dalla verifica del confine di deployment. F012 non è implementata e la revisione non autorizza l'indicizzazione di produzione. Nessuna configurazione di produzione permissiva in loro assenza.

### Accesso protetto alla sorgente v1.6 (APPROVED in Fase 2B-C2)

**APPROVED** indica il requisito per il percorso rigoroso F012; **NOT IMPLEMENTED / NOT VERIFIED** indica che tale percorso e le sue garanzie di piattaforma non sono presenti o provati. La verifica del blocco esistente non è una verifica dell'hardening. La fase 2B rimane bloccata fino a implementazione e verifica separate della capacità rigorosa.

**Blocco verificato a `4d2efaa`.** In `protected_io.py:216–257`, `open_protected_binary(path, policy)` apre in sola lettura, rivalida il percorso effettivo tramite F004 e usa `fstat` per tipo e dimensione. Non verifica `st_nlink` o l'assenza di tutti i tipi di reparse point sull'oggetto aperto prima del probe `handle.read(...)` (riga 243). Il chiamante ottiene il contesto solo alla riga 257; `OpenedFileInfo` non espone il conteggio dei link, e `is_unchanged()` non lo confronta. Una fixture Windows con due hard link interni e contenuto sintetico è stata ammessa; questo non dimostra copertura di reparse point diversi dalle junction. `FileAccessPolicy.evaluate_opened()` riceve percorsi, non l'handle. Un `stat` per nome prima o dopo l'apertura non dimostra che l'oggetto verificato sia quello letto. `KnowledgeStore.admit_source()` usa lo stesso lettore e richiede uno store già aperto: non risolve il blocco.

`collect_snapshot()` usa `scan_with_metadata()` materializzato; un limite applicato dopo la raccolta non soddisfa D07. `collect_change_evidence()` riconosce symlink e junction nella verifica per componenti, ma non stabilisce un confinamento ancorato agli oggetti directory contro le sostituzioni né prova la copertura di ogni reparse point Windows. `compare_snapshots()` resta il confronto puro e non autentica le prove che riceve.

**Confine di compatibilità approvato.** In F004/F005, preservare i percorsi legacy e preferire una capacità condivisa additiva e opt-in per l'apertura rigorosa e la visita/verifica per componenti ancorata alla radice. Riutilizzare policy, parsing e snapshot/comparazione esistenti. La scelta delle primitive e di eventuali firme additive è **DEFERRED**: non cambiare firme o comportamento per i chiamanti esistenti di `ContentReader`, `open_protected_binary`, `collect_snapshot`, `collect_change_evidence` o `compare_snapshots`; non alterare la semantica del confronto F005. L'adapter privato F012 deve usare solo capacità esplicitamente verificate, non `_fd`, aperture raw parallele, SQL privato o fallback permissivi. La successiva ammissione F008 dovrà applicare lo stesso controllo rigoroso prima di leggere nuovamente una sorgente F012, senza cambiare l'API di ammissione. Se una soluzione non preserva la compatibilità, fermarsi e sottoporre il conflitto a revisione separata.

**Guardia pre-read approvata.** Legare apertura e verifiche alla stessa radice autorizzata, allo spelling esatto richiesto e allo stesso oggetto aperto; un precontrollo per nome non basta. Per ogni apertura, **prima della prima lettura di contenuto**, incluso il probe binario, verificare F004 sulla richiesta e sull'oggetto effettivo, tipo regolare, identità verificabile, assenza di symlink, junction e reparse point non ammessi, numero di hard link esattamente uno e cap applicabili. Non reinterpretare un conteggio zero, ignoto o non affidabile come uno; rifiutare i file con più link. Solo dopo esito positivo leggere dallo stesso handle; non esporre un handle grezzo al chiamante. Mantenere il legame con la stessa identità durante la lettura; ricontrollare identità, attributi rilevanti e stabilità prima di accettare digest ed evidenza. In caso di sostituzione, drift rilevato o verifica incerta, scartare tutto senza retry. Nessun byte di un oggetto rifiutato dalla guardia iniziale deve raggiungere il probe.

| Piattaforma / caso | Requisito approvato |
|---|---|
| Linux | Aprire o verificare ciascun componente senza seguire link, relativamente a una directory già verificata. Verificare sul descrittore del file regolare identità e `st_nlink == 1` prima del probe. Preservare i permessi POSIX; il criterio sui link non si applica alle directory. Negare attraversamenti non confinabili; provare sostituzioni di file e directory e race durante la lettura. |
| macOS | Discovery rigorosa disabilitata per default in V1 (opzione C, sotto). In caso di futura qualificazione restano necessari i controlli su descrittori, link e permessi POSIX, più verifiche native sullo spelling e sulla normalizzazione Unicode del volume. La convalida Linux non vale come evidenza macOS. |
| Windows | Verificare su handle identità del file/volume, conteggio dei link e attributi di reparse. Non seguire symlink, junction o altri reparse point, inclusi tag sconosciuti e punti di mount; non usare un controllo sulla sola foglia come prova per gli antenati. Preservare le DACL protette, senza allentare o aggirare i permessi in caso di diniego. Provare il controllo con token elevati e non elevati dove applicabile. Se il backend non può ispezionare ogni componente senza risoluzione indiretta, negare l'operazione. |
| Alias di nome | Conservare il percorso POSIX realmente osservato senza conversioni di case o Unicode. Verificare lo spelling esatto anche su volumi insensibili al case; usare la chiave di collisione E02 P2-01 solo per rilevare ambiguità, non per identificare o fondere percorsi. Rename case-only o NFC/NFD-only restano rifiutati; un percorso non NFC preservato nello snapshot non produce una rimozione se F005 non può verificarla. |

**Visita confinata approvata.** Ancorare l'enumerazione a un oggetto root verificato e attraversare ogni directory solo dopo ammissione F004 e verifica della stessa identità; non entrare nelle sottodirectory escluse. Accertare appartenenza e spelling esatto per ogni componente; non seguire link o redirezioni, non riusare una verifica per un percorso o oggetto sostituito e non ricorrere ad accessi raw alternativi. Contare le voci incontrate, anche escluse, e i passaggi ripetuti nella visita a streaming entro il massimo D07 di 8.192 voci visitate e 1.024 file ammissibili per inventario, applicando eventuali limiti configurati inferiori. Limitare anche le risorse di attraversamento e rispettare la cancellazione cooperativa. Verificare identità root e fingerprint policy ai confini. Non restituire un inventario parziale in caso di esaurimento, errore o cambio rilevato.

**Assenza verificata approvata.** Per una rimozione partire da un target esatto dell'inventario fidato. Serve una prova positiva e recente dal genitore confinato e verificato: nome esatto mancante, oppure antenato non-directory la cui identità e natura sono accertate senza attraversare link. Un `not found` non contestualizzato, omissione dallo snapshot o dai risultati di ricerca, esclusione, permesso negato, alias, reparse non supportato o non verificabile ed errore I/O non sono assenza. Una sostituzione rilevata invalida la prova precedente; non autorizzare cancellazioni da una visita incompleta. Solo l'assenza verificata alimenta `verified_absent`; solo l'esclusione dimostrata alimenta `exclusions`. Se la fonte esclusa era pubblicata o l'esito è incerto, bloccare il piano mutante secondo D01 e la tabella di cancellazione. Mantenere separati prova e autorizzazione alla futura mutazione; nessuna cancellazione automatica, chiamata mutante F008, apertura DB o avanzamento F005 durante dry-run.

**Limiti approvati.** Il controllo si riferisce all'oggetto e all'istante osservati, non a una storia di link, uno snapshot atomico universale o un lease del filesystem. Una sostituzione del percorso di accesso non autorizza letture da un nuovo oggetto; letture già legate a un handle non provano che il percorso conservi identità e contenuto. Controlli ripetuti non eliminano ogni TOCTOU, ad esempio in presenza di modifiche transitorie o metadati ripristinati. Non dichiarare copertura completa dei reparse point senza verifica nativa, né equivalenza fra piattaforme senza test specifici. Se concorrenza o filesystem impediscono di stabilire una garanzia richiesta, negare l'operazione rigorosa. Discovery e ammissione non concedono autorizzazione né readiness; nessuna autorità implicita di mutazione e nessun avanzamento F005. Messaggi fissi: diniego `source_denied`, drift sorgente accertato `source_changed`, assenza non verificabile `incomplete`, cambio policy `policy_changed`, esaurimento budget `limit` o `timeout`. Nessuna eccezione tecnica o dato sorgente esportato.

**Regressioni obbligatorie (APPROVED; esecuzione NOT VERIFIED).** Conservare discovery, filtro e comportamento legacy F001–F005 e Alpha CLI; il percorso rigoroso non cambia i default legacy. F006/F007 ricevono lo stesso buffer ammesso (BOM, CRLF e digest raw invariati); coprire ammissione e rilettura F008; F009–F011, schemi e API F012 restano invariati. Eseguire la suite di regressione F001–F011, i modelli F012 e Alpha CLI su Windows, Linux e macOS. Per la capacità rigorosa su Windows e Linux, verificare nativamente anche:

- File regolare a un solo link; link multipli interni ed esterni; link count ignoto o non affidabile; symlink interno, esterno e rotto. Verificare **zero byte di contenuto letti**, probe incluso, per ogni rifiuto pre-read.
- Sostituzione della sorgente prima e durante la lettura; sostituzione di directory durante la visita. Verificare che non si legga da un oggetto sostitutivo non validato, né si accettino digest, inventario o prova di assenza dopo un cambio rilevato.
- Percorsi Unicode esatti, alias case-only e NFC/NFD, permesso negato, esclusione, assenza incerta e assenza verificata. Solo quest'ultima può produrre un candidato di rimozione; non eseguire una cancellazione come effetto della prova.
- Visita limitata ai confini esatti e appena oltre D07, dry-run senza mutazioni ed errori redatti anche in un `except` attivo, incluse le catene di eccezioni.
- Su Windows: identità dell'handle, junction interne/esterne, reparse non-junction non supportati, verifica delle DACL e token elevati e non elevati dove applicabile; distinguere prove native da fault injection per metadati o tag ignoti. Su Linux: identità e conteggio link dal descrittore, visita ancorata e permessi POSIX.

Non aggiungere skip o xfail per nascondere difetti. Dichiarare filesystem non supportati, limiti delle fixture e piattaforme non eseguite: un test sintetico o saltato non soddisfa una verifica nativa mancante.

### Supporto piattaforme V1 — Opzione C (APPROVED in Fase 2B-H1B)

**macOS.** La discovery rigorosa F012 è disabilitata per default in V1; non è previsto un opt-in V1 che aggiri il rifiuto. Rifiutare esplicitamente e in modo fail-closed la discovery e le operazioni F012 che ne dipendono, incluso il dry-run, prima di iniziare lookup o visita della sorgente e prima di leggere qualsiasi byte del suo contenuto. Nessun fallback ai percorsi legacy F004/F005, nessun inventario parziale o prova di assenza verificata, nessuna emissione di readiness, apertura o creazione di un database F008, pubblicazione F008, esecuzione di provider o avanzamento del baseline F005. Usare un messaggio fisso e redatto, senza path, dati sorgente, eccezioni raw o `__cause__`/`__context__` sensibili, anche con un `except` attivo nel chiamante.

La restrizione riguarda solo F012 e non disabilita il supporto macOS di F001–F011 o di Alpha CLI. Restano invariati firme pubbliche F004/F005, ammissione F008, contratti F010/F011 e firme F012. A `e9f73f0` erano presenti primitive private Windows nel perimetro NTFS testato e un backend Linux disabilitato in attesa di qualificazione nativa; evidenze e dry-run iniziale sono stati aggiunti successivamente (§2). Nessuna readiness, neppure dopo aver qualificato la discovery, senza ownership fidata e verifica indipendente secondo D05.

**Evidenza e limiti.** H1/H1A hanno riscontrato nei sorgenti Darwin che anche un lookup relativo a un descrittore può attraversare un mount o invocare un trigger prima che sia disponibile il descrittore figlio. I normali controlli sui percorsi non provano l'assenza universale di egress; i controlli post-apertura non annullano effetti già avvenuti. È una conclusione da revisione dei sorgenti, non una verifica nativa macOS. Valgono i limiti della guardia rigorosa: nessuno snapshot atomico universale, nessuna eliminazione di ogni race TOCTOU. Se non è possibile stabilire una garanzia richiesta, negare l'operazione.

**Opzione B (DEFERRED).** Un eventuale supporto futuro richiede un confine locale imposto dal sistema operativo e verificato in modo indipendente. Un guest macOS gestito e offline con repository predisposto su storage locale, senza interfacce di rete, cartelle condivise, trigger di automount raggiungibili o mount remoti, e con amministrazione fidata dei mount, è soltanto un ambiente candidato. Queste condizioni non sono dimostrate sufficienti; non autorizzano l'abilitazione.

**Test obbligatori macOS V1 (NOT VERIFIED).** Eseguire nativamente i casi di rifiuto, non saltarli né marcarli xfail perché la funzionalità è disabilitata. Verificare che il diniego esplicito preceda ogni lookup o lettura di contenuto sorgente e che non avvengano fallback legacy, apertura o creazione di DB F008, pubblicazione, mutazione del baseline F005, chiamate provider o emissione di readiness. Nessuna prova di assenza verificata o risultato parziale; messaggio e catena sanitizzati, anche con eccezione attiva del chiamante. Eseguire separatamente la regressione legacy, senza dedurre il funzionamento della discovery rigorosa dal successo di quei test.

### Cancellazione, esclusione e rename

| Scenario | Comportamento V1 approvato |
|---|---|
| Cancellazione verificata | Solo con prova positiva F005 di assenza, target appartenente all'inventario noto, nuova verifica prima della pubblicazione, CAS e autorità `Delete`. F008 valida autorità e CAS ma non prova l'assenza del file. |
| Esclusione policy | `newly_excluded` non equivale a `deleted`: non leggere né cancellare per inferenza. Se la fonte esclusa era pubblicata, bloccare job e readiness; solo decommission/provisioning separatamente autorizzati, nessuna pulizia implicita nel job. Una fonte esclusa che non ha mai fatto parte dell'inventario non diventa un target. |
| Permesso negato | Un diniego OS, F004 o F008 non è assenza. Bloccare job/readiness senza `Delete`, senza allentare la policy o tentare una lettura alternativa. |
| Assenza incerta | Errore I/O, identità ambigua o sola omissione: fallire senza `Delete`, commit del batch o readiness. |
| Rename ordinario | F005 non ha evento rename: con assenza confermata e nuovo path ammesso, `Delete` + `Upsert` nello stesso batch. ID F006 e fingerprint della pipeline non si ricavano dai vecchi offset/path; preservare il nuovo spelling. |
| Rename solo case | Non supportato in V1: F008 può fare `Delete` + `Upsert` atomico, ma F005 può vedere il vecchio spelling come ancora presente su filesystem insensibile al case. Rifiutare l'intero job, anche se la piattaforma corrente sembra consentirlo; supporto futuro condizionato a una prova portabile della chiave esatta. Il rifiuto è `conflict` e la restrizione è specifica di F012 V1, non una modifica di E02 (P3-D1). |
| Differenze NFC/NFD | Conservare spelling esatto per path Unicode rappresentabili e senza conflitto. NFC/casefold F008 rileva collisioni, non identifica la sorgente. Cambio solo normalizzazione o rimozione non-NFC senza prova F005 supportata: non supportati in V1, rifiutare il job senza correggere lo spelling o cancellare. |
| Sorgente mutata | Se ammissione, digest o rilettura divergono dal piano, fallire prima del commit quando rilevato; se rilevato a commit avvenuto, nessuna readiness, riconciliare senza dichiarare rollback. |
| Policy mutata | Negare piano/esecuzione/readiness obsoleti. Eventuale `invalidate(new_policy, *, expected, authorization)` F008 è separato e autorizzato; ruota l'epoca e purga lo store, non è un rebuild implicito né un avanzamento F005. |

**Rischi di implementazione (NOT VERIFIED):** verificare equivalenza, protezione e contatori della discovery streaming; scegliere e validare il backend durevole per ownership/intento e le primitive del gate su Windows/Linux/macOS, incluse identità isolate e rilascio dopo crash; dimostrare la composizione fidata del provider e la riconciliazione post-crash; definire provisioning/decommission e i confini operativi per recovery e readiness. Il codice attuale non fornisce tali confini. Senza prova di ownership, isolamento e recovery, negare mutazioni e readiness. L'integrazione autorizzativa produttiva F023/F036 è **DEFERRED**. Restano fuori V1 trasferimento/adozione, rename case-only o di sola normalizzazione, ripresa automatica, attestazione live e multi-batch.

### Contratto privato delle evidenze v1.9 (APPROVED in v1.10, fase 2B-E1A)

**Motivo e perimetro.** A `e9f73f0` le primitive rigorose forniscono l'elenco dei percorsi, il conteggio delle visite, byte ammessi e prove puntuali di assenza; a quella revisione non consegnavano al pianificatore `mtime_ns` verificato né un motivo di esclusione distinto dall'incertezza. Il confronto F005 può ricevere prove dal chiamante ma non ne autentica la provenienza. Il contratto approva solo un confine privato tra osservazione rigorosa e confronto puro; non modifica D01–D07, P2-01, le firme pubbliche, i limiti o il comportamento legacy. La produzione privata delle evidenze e il dry-run iniziale sono ora presenti (§2); una singola osservazione riguarda comunque una fonte ammessa e non prova la copertura del corpus.

**Osservazione presente.** Il produttore rigoroso emette un valore privato immutabile solo dopo una lettura ammessa e verificata. Il valore contiene o eredita da un legame immutabile di raccolta: identità canonica F005 del repository, scope esatto e fingerprint della policy; percorso POSIX relativo con spelling realmente osservato; identità opaca dell'oggetto aperto, dimensione in byte, `mtime_ns` effettivo, SHA-256 dei byte raw ammessi, stato puntuale di freschezza e ammissione rigorosa. L'identità logica F005 usa la root canonica verificata e la formula P2-01; non sostituisce la prova dell'ancoraggio fisico e non giustifica un nuovo lookup non protetto. L'ammissione attesta soltanto accesso e lettura rigorosi F004/F012: non è `AdmittedSource` F008 né un grant. Nessun handle nativo, buffer sorgente o path assoluto nel valore destinato al pianificatore; nessun digest, identificatore privato o metadato sorgente in export e diagnostica pubblici. La validità strutturale o l'immutabilità da sole non conferiscono fiducia: il consumatore deve riconoscere il produttore fidato della raccolta corrente.

**Provenienza e freschezza.**

1. Applicare il gate prima di accessi al repository. Ancorare il percorso e la policy; sull'handle aperto verificare tipo regolare, identità, confinamento, spelling, assenza di reindirizzamenti vietati, link count esattamente uno, dimensione e `mtime_ns`. Riservare il budget di byte residuo D07 usando la dimensione verificata prima della prima lettura, incluso il probe. Nessun `stat` per nome costituisce la prova.
2. Calcolare SHA-256 dai byte effettivamente ammessi sullo stesso handle, senza seconda lettura di contenuto o conversioni di testo: BOM e CRLF restano nel digest. La dimensione ammessa coincide con il numero di byte letti e verificati. `mtime_ns` deriva dal timestamp di ultima scrittura dello stesso oggetto, con conversione intera esatta nella stessa unità ed epoca usate da F005 (su NTFS i tick nativi non sono nanosecondi Unix). Non usare ChangeTime, l'ora di raccolta, valori inventati o conversioni via float. Se il valore o la sua equivalenza F005 non sono verificabili, negare l'osservazione.
3. Prima di accettare prova e digest, rivalidare handle, attributi rilevanti, identità, link count, dimensione, mtime e legame del nome con la root, lo scope e la policy. Su sostituzione, drift, eccedenza o verifica incompleta, scartare tutto senza retry. La freschezza significa osservazione puntuale nella raccolta corrente, non lease, snapshot atomico, TTL o attestazione di readiness. Una divergenza rilevata invalida la prova; ogni uso successivo che richiede freschezza deve riverificare entro lo stesso confine rigoroso, inclusa la nuova prova di assenza prima di un'eventuale pubblicazione.

**Esiti distinti.** Legare ogni prova al target esatto, al repository, alla policy e allo scope della stessa raccolta; per l'assenza è obbligatoria una visita completa. Nessun esito si deduce dalla sola omissione.

| Esito privato | Prova minima e proiezione F005 |
|---|---|
| Presente verificato | Osservazione ammessa con metadati e digest dal medesimo handle; può produrre `FileFingerprint`. |
| Assente verificato | Target esatto dell'inventario fidato, prova positiva e fresca dal genitore confinato (nome mancante o antenato verificato non-directory) senza alias o componenti incerti; solo questo esito alimenta `verified_absent`. |
| Esclusione dimostrata | Regola F004 applicabile al target o a un antenato confinato e verificato nello stesso scope, con motivo fisso ammesso da F005; solo questo esito alimenta `exclusions`. Non attraversare un sottoalbero escluso per leggerne le fonti. Una fonte prima pubblicata e ora esclusa blocca il piano mutante, non diventa `Delete`. |
| Diniego | Diniego di permesso, accesso o guardia; non è esclusione né assenza. Nessuna prova per F005; bloccare il piano mutante. |
| Stato incerto | Alias, errore I/O, incoerenza o prova obsoleta; nessuna prova di esclusione o assenza. Fallire chiusi. |
| Visita incompleta | Interruzione, limite, errore o copertura non dimostrata; non emettere un inventario riuscito né prove di assenza, neppure per il prefisso visitato. |

**Inventario precedente fidato (handoff APPROVED; emissione DEFERRED).** Solo il lifecycle fidato di D02/D04/D05 può consegnare un inventario completo confermato o riconciliato, con provenienza verificabile nell'epoca di ownership corretta. Legare identità logica e root verificata, fingerprint policy, scope esatto dell'intero corpus, epoca di ownership, `StoreToken` confermato e snapshot F005 osservato. Includere tutte le fonti ammissibili confermate, anche i documenti a zero chunk. Il valore descrive l'ultimo stato confermato, non l'attualità del filesystem; il consumatore deve respingere scope o provenienza incompatibili, stato revocato, epoca divergente o recovery pendente. Uno snapshot arbitrario, una lista di path, la presenza di righe o pagine F008, uno store senza righe o un baseline F005 vuoto/assente non sono inventari fidati. Il bootstrap usa le fonti effettivamente osservate e, se serve una base precedente vuota, richiede un vuoto noto dalla composizione autorizzata. Nessun costruttore pubblico, import/adozione o factory permissiva. Emissione dell'inventario fidato, dell'ownership, di `PublicationReceipt` e della readiness rimangono differite.

**Proiezione F005 senza I/O aggiuntivo.** Per ciascun presente ammesso, costruire `FileFingerprint(relative_path, content_hash, size_bytes, mtime_ns)` con valori verificati; usare `RepositorySnapshot.build(files=…, policy_fingerprint=…, verification=VerificationMode.VERIFY_ALL, collected_at=…)`. Il builder conserva ordinamento, unicità e algoritmo `snapshot_id` F005 (include `mtime_ns`, non `collected_at`); non ricostruire il digest dello snapshot in F012. `RepositorySnapshot` non contiene l'identità repository: mantenerla nel legame privato e verificare identità, policy e scope prima del confronto. Chiamare `compare_snapshots(previous, current, *, exclusions=…, verified_absent=…)` solo con prove non contraddittorie e provenienza verificata. Un bootstrap F005 senza `previous` ha un delta vuoto: D01 usa comunque le fonti realmente osservate. Nessuna nuova logica di confronto; case-only e sola normalizzazione restano rifiutati, come ogni prova di assenza che non rispetta il formato F005. Non usare il traversal di `collect_snapshot()` o `collect_change_evidence()`, `detect_changes()`, `load_baseline()` durante il dry-run rigoroso, SQL privato o avanzamento del baseline.

**Confini invariati e rischi residui.** Il gate H5 mantiene Linux non abilitato e macOS fail-closed prima del lookup; su Windows usare soltanto il percorso rigoroso nativo nel perimetro verificato e rifiutare condizioni non supportate. Nessun fallback legacy, accesso non autorizzato, egress di default, esecuzione sorgenti o provider, apertura/creazione DB durante dry-run, pubblicazione F008, intenti durevoli, readiness o autorità di mutazione. Errori fissi e redatti secondo §5, senza testo, path, digest, handle, dettagli nativi, locali nel traceback o `__cause__`/`__context__` sensibili, anche con eccezione attiva del chiamante. Restano da verificare equivalenza del timestamp e dei motivi, confine reale di ownership e comportamento nativo; nessuna garanzia universale su TOCTOU, filtri o egress dello storage.

**Test obbligatori (APPROVED; i casi di lifecycle e la qualificazione nativa non eseguita restano NOT VERIFIED).**

- Con fixture isolate, provare che identità, dimensione, `mtime_ns` e SHA-256 appartengano all'handle letto; includere BOM/CRLF, timestamp sub-secondo, sostituzione prima e durante la lettura, drift e metadati non verificabili. Misurare zero byte prima della guardia o con prenotazione del budget negata, nessun byte ammesso oltre budget e nessuna seconda lettura.
- Verificare spelling Unicode, collisioni case-only/NFC-NFD, esclusione dimostrata distinta da assenza e diniego, visita incompleta e prova stantia. Nessun risultato parziale e nessuna cancellazione da alias, esclusione o incertezza.
- Accettare solo inventario precedente completo del lifecycle fidato, inclusi documenti a zero chunk; rifiutare snapshot fabbricato, prova estranea e identità, policy, scope o epoca divergenti. Verificare bootstrap noto e rifiuto di inferire il vuoto da un baseline o da righe F008.
- Verificare `snapshot_id` F005 con `mtime_ns` effettivo (un touch cambia l'ID senza cambiare l'esito per contenuto uguale), percorsi esatti, confronto puro con prove tipizzate e nessuna nuova semantica. Dry-run senza accesso o creazione DB, provider, mutazione, baseline o readiness.
- Provare messaggi e traceback redatti sotto un `except` attivo. Verificare guardia Windows e rifiuto Linux/macOS prima di lookup e lettura; distinguere prova nativa, simulazione e casi non eseguiti. Nessun bypass o skip per qualificare una piattaforma disabilitata.

### Freeze proposto del lifecycle fidato v1.11 (fase 2B-P2A)

**PROPOSED.** Questo blocco precisa D01, D02, D04–D07 e l'handoff privato v1.9; non riscrive il contratto condiviso E02, le API, i gate di piattaforma o i massimi approvati. Nessuna autorizzazione a implementare, aprire uno store produttivo, emettere attestazioni o fare commit. Osservazione puntuale, inventario completo delle fonti, ownership dello store, pubblicazione confermata e readiness sono cinque garanzie distinte: nessuna prova automaticamente la successiva.

| ID | Decisione proposta | Alternativa non scelta e condizione discriminante | Stato |
|---|---|---|---|
| P2-L01 | Uno store dedicato all'intero corpus ammissibile di una root canonica verificata, con binding esatto di repository, policy, scope, pipeline, spazio e risorsa fisica. | Store condiviso, scope scelto a posteriori o adozione implicita: rifiutare i binding divergenti, anche con conteggi uguali. | **PROPOSED** |
| P2-L02 | Handoff opaco e immutabile, in-process, dal solo lifecycle fidato e dall'ultimo record confermato o riconciliato. | Snapshot del chiamante, token o righe F008 come prova di provenienza: rifiutarli, inclusi record a zero chunk non dimostrabili. | **PROPOSED** |
| P2-L03 | Opzione B: manifest locale privato, durevole, canonico e versionato; conferma e intento nello stesso envelope. | A, sola memoria: perde l'intento a crash. C, secondo database: più schema/sidecar senza atomicità con F008. Provare durabilità, integrità e rollback. | **PROPOSED** |
| P2-L04 | Un solo broker isolato con identità OS dedicata e gate esclusivo non bloccante, rilasciato dal kernel a crash. | Writer meramente cooperanti, CAS per target o handle read-only come prova di esclusività: non bastano. Negare accesso in scrittura ai client. | **PROPOSED** |
| P2-L05 | Creazione esclusiva e autorizzata di un nuovo store noto vuoto, seguita da enrollment durevole prima di mutare. | `open()`, revisione zero o pagina vuota come bootstrap: non provano l'origine. Un'interruzione prima dell'enrollment non ammette adozione. | **PROPOSED** |
| P2-L06 | Intento durevole, riconciliazione esplicita con API pubbliche e quarantena negli esiti non dimostrabili. | Replay, rollback dedotto dal solo token o bypass delle letture protette: vietati. Provare tutti i confini di crash. | **PROPOSED** |
| P2-L07 | Readiness esplicita, monouso, legata allo scope esatto, al token e alla copertura verificata; consumo immediato sotto lo stesso gate. | Descrittori riusabili, conteggi aggregati o attestazione live: non bastano. Provare invalidazione, filtri e zero chunk. | **PROPOSED** |
| P2-L08 | Riutilizzare i massimi D07; aggiungere i cap del registro e della riconciliazione qui proposti. | Verifica illimitata, troncamento o splitting del bootstrap: vietati. Provare il limite esatto e un'unità oltre. | **PROPOSED** |

#### Manifest privato, custodia e rollback (P2-L01–P2-L03)

- **Formato proposto:** envelope JSON privato con `schema_version: 1`, corpo e `body_sha256` esadecimale minuscolo calcolato sui byte canonici del solo corpo. UTF-8 strict senza BOM, LF o spazi aggiunti dal serializer, chiavi ordinate lessicograficamente per code point, niente whitespace tra token, interi decimali nella forma minima, niente float, chiavi duplicate o campi sconosciuti. Caratteri non ASCII non escapati, escape JSON minimi per controlli, virgolette e backslash; rifiutare surrogate e codifiche non canoniche confrontando il re-encoding. Liste di fonti e target ordinate per percorso POSIX esatto, proiezioni per ordinale/indice; nessuna normalizzazione di case o Unicode. Validare dimensione prima del decode, schema e invarianti prima di usare dati; una versione sconosciuta non si migra implicitamente. Questo formato non è un codec pubblico F005/F008.
- **Binding immutabile di enrollment:** root canonica risolta e relativa identità fisica verificata, identità logica F005, fingerprint F004/F005 della policy, scope dichiarato dell'intero corpus, SHA-256 del manifest canonico della pipeline, cinque campi esatti `provider`, `model`, `version`, `dimension`, `normalization`, identità fisiche di store e gate, ID di enrollment e UUID/epoca F008. `StoreToken` lega `store_id`, `repository_id`, `policy_fingerprint`, `store_revision`; non espone root, spazio, pipeline o identità fisica. Persistono soltanto identificatori necessari e non handle nativi. La rappresentazione nativa dell'identità fisica va qualificata prima dell'uso.
- **Conferma:** sequenza locale crescente, stato dell'enrollment, conferma più recente con token esatto, ID dello snapshot F005 osservato e inventario completo. Per ogni fonte: path esatto, SHA-256 raw, `size_bytes`, `mtime_ns`, generazione documento, conteggi e impegni di proiezione. Includere il documento a zero chunk con generazione verificata, spazio atteso e impegni delle sequenze vuote; non omettere il record. Usare commitment SHA-256 separati per dominio e versione su proiezioni ordinate: identità/ordinali/offset e digest chunk, metadati F007 e simboli, e identità del vettore con digest dei byte del codec pubblico binary64 F009. Legare i conteggi e la generazione al documento; confronto a parità di conteggio non basta. I valori esatti e i test golden dell'encoding di proiezione sono **OPEN** prima dell'implementazione; nessun codec privato F008.
- **Intento e stati:** al massimo un intento pendente con ID job, binding di enrollment, token e inventario pre, snapshot ed inventario post atteso, target/azioni/CAS, impegni di pubblicazione e conteggio dei tentativi di recovery. Il pre-inventario può essere riferito alla conferma già inclusa nell'envelope. Lo stato distinguibile è noto-vuoto di provisioning, confermato, recovery richiesto o quarantena. Il vuoto di provisioning non afferma che esista uno snapshot delle fonti già pubblicato: non sintetizzare uno `snapshot_id` F005; associarlo solo a un'osservazione effettiva nella successiva conferma. Nessuna autorizzazione deriva dallo stato.
- **Custodia e durabilità:** manifest, store, sidecar, temporanei e gate in storage locale privato fuori dalla root. Sostituzione dell'envelope come singola unità tramite temporaneo nello stesso storage privato, flush del contenuto e sostituzione atomica con prova nativa della durabilità della directory/metadati dove richiesta. Un temporaneo non è una conferma. Fallire chiusi se atomicità, durabilità o permessi non sono dimostrabili. Nessuna atomicità tra manifest, F008, filesystem sorgente, provider e F005. Non persistere testo sorgente/chunk, vettori, credenziali, grant o payload. Path e digest necessari restano privati: non esportarli in log, messaggi, `repr` o traceback; errori fissi e sanificati anche in un `except` attivo.
- **Integrità non è autenticità.** SHA-256 e validazione strutturale rilevano corruzione accidentale, non creano una prova crittografica di provenienza. L'autenticità operativa dipende da provisioning autorizzato, custodia esclusiva e transizioni verificate; un MAC richiederebbe una chiave custodita separatamente e non risolverebbe il replay. Rifiutare modifica non autorizzata rilevata, sequenza/identità divergente e prova di custodia mancante. Il rollback del solo manifest o del solo store può essere rilevato da token, epoca, identità fisica, sequenza o proiezioni divergenti; non garantire rilevazione di sostituzioni che conservano tali prove apparenti. Un restore accoppiato di manifest e store può apparire coerente nell'envelope. **V1 proposto:** ogni restore rilevato/dichiarato o di provenienza non dimostrabile invalida l'enrollment; solo nuovo provisioning o riconciliazione con autorità esplicita e prova indipendente possono ristabilire fiducia. Policy di restore mediata obbligatoria; un rollback invisibile di entrambi non è rilevabile senza un'ancora monotona esterna, la cui adozione è **OPEN**. Se il deployment non può escludere restore non mediati o rilevarli indipendentemente, non ammetterlo.

#### Broker, provisioning e recovery (P2-L04–P2-L06)

**Isolamento.** Identità OS dedicata e distinta dai client, permessi privati verificati (mode POSIX o DACL Windows, sidecar inclusi); nessun accesso in scrittura diretto agli agenti, nemmeno tramite credenziali condivise. Il broker media tutti i grant e gli handle mutanti, compreso `invalidate`; esegue le query tramite handle F008 in sola lettura. Detiene il gate OS su una risorsa stabile e privata legata all'identità fisica e all'enrollment; mai usare path alias, PID, UUID rotabile o cancellazione del lock. Acquisizione prima di operazioni sullo store, nessuna attesa nel gate F012, nessuno steal o retry; rilascio in `finally` e a chiusura del processo, non cancellazione dell'intento. Controllare il token ai confini; divergenza non spiegata o scrittura estranea implica quarantena. Per target presente `apply_batch()` verifica generazione, per assente revisione store; una scrittura estranea può lasciare valido il primo. `apply_batch()` non offre CAS globale sullo `StoreToken`; quello di `invalidate()` non lo sostituisce. Un lock cooperativo non impedisce scritture SQLite esterne. Primitiva esatta e qualificazione nativa del gate: **NOT VERIFIED**.

**Provisioning.** Sotto autorità separata, verificare root, policy, scope, pipeline, spazio, isolamento, storage privato e gate; usare `SQLiteKnowledgeStore.create()` su un nuovo backing file, non `open()` su uno store esistente. Osservare e vincolare il token iniziale, l'UUID e la risorsa fisica, poi confermare durevolmente il record noto-vuoto prima di abilitare il primo job mutante. Nessuna adozione se creazione o enrollment è ambiguo, interrotto o non verificabile: risorsa non enrolled, quarantena e disposizione autorizzata separatamente. Una pagina vuota, un token di revisione zero o un baseline F005 mancante non dimostrano l'origine. Un corpus con più di 24 candidati iniziali non ammette bootstrap parziale o suddivisione in batch. F023/F036 rimangono prerequisiti; nessun authorizer produttivo permissivo.

**Recovery.** Prima e durante il provider non può partire alcuna scrittura senza intento durevolmente confermato. Sotto il gate verificare pre-token, CAS per target, inventari e impegni; registrare l'intento prima dell'unico `apply_batch()`. Crash con intento presente, timeout ambiguo o `CommitOutcomeUnknownError` non provano rollback né dispatch. Recovery separatamente autorizzato via `observe_store()`, `observe()`, `get_document()`, `get_chunk()`, `iterate_chunks()` e `iterate_symbols()` e verifiche sorgente protette: `not_applied` richiede token e stato pre integrale; `applied` richiede stessa epoca, transizione attesa di revisione e stato post integrale (incluse assenze e documenti a zero chunk). Solo dopo verifica rendere durevole la riconciliazione; a crash durante l'aggiornamento usare soltanto un envelope integro, durevole e verificabile. Un pre-token immutato con vecchia proiezione inaccessibile perché la fonte è mutata o manca **non** basta a provare `not_applied`. Quarantena se prova o intento sono ambigui, corrotti o mancanti, oppure c'è drift inaspettato; niente SQL privato, replay, falsa conferma, readiness o avanzamento del baseline F005. Dopo conferma, un restart richiede nuova verifica, non ripristino di un'attestazione.

#### Handoff, readiness e confine rigoroso F008 (P2-L02, P2-L07)

**Handoff.** Solo il broker sotto gate può emettere un valore opaco e immutabile dall'ultimo inventario completo confermato o riconciliato. Riverificare enrollment, token esatto e assenza di recovery; legare root/identità, policy, scope, spazio, pipeline, generazioni e fingerprint F005 esatti, anche a zero chunk. Nessun costruttore pubblico, wire import o snapshot arbitrario. Non è una prova che le fonti siano ancora attuali. Per confrontarle raccogliere una nuova vista rigorosa completa e riusare `RepositorySnapshot.build()` e `compare_snapshots()`; solo assenza positiva confinata per una rimozione, mai omissione, esclusione, diniego o prova stantia. F005 rimane indipendente.

**Readiness.** Verificare nuovamente tutte le fonti ammissibili e la pubblicazione sotto token stabile, inclusi i documenti noti a zero chunk e le proiezioni esatte. Le pagine chunk non enumerano documenti estranei a zero chunk; la loro esclusione dipende dalla catena esclusiva a partire dal vuoto noto. Derivare gli attesi per l'intersezione esatta di `source_file` e `file_suffix` case-sensitive, con `(None, None)` per l'intero corpus. Legare entrambi i canali allo stesso token, scope e conteggio verificato, e il semantico allo spazio esatto. I descrittori F010/F011 sono claim passivi. Emissione esplicita e autorità separata, consumo monouso immediato in-process sotto lo stesso gate; revoca per uso, abbandono, crash, drift sorgente noto, cambio token/policy o recovery pendente. Nessun lease filesystem o refresh automatico.

**VERIFIED, da ispezione a `26f64ca`:** il percorso sorgente F008 (`store/_sqlite.py`, `_source()`) usa `open_protected_binary()` legacy per ammissione, rilettura di pubblicazione e rivalidazione delle letture di proiezioni. Non applica il confine F012 prima del probe sul medesimo handle. Il piano P1 e un precheck rigoroso esterno non rendono sicura la successiva apertura legacy.

**Minimo additivo PROPOSED:** una capacità protetta opt-in, selezionata soltanto dalla composizione fidata e vincolata al lifecycle, senza nuovi campi pubblici, nuovi default o flag permissivi. Deve valere **all'interno** del percorso che F008 usa per ogni lettura di contenuto su handle rigorosi, inclusi l'ammissione, la rilettura prepubblicazione, le verifiche di documento/chunk/simboli e tutte le riletture durante consumo readiness F010/F011. Nessun probe, fallback o seconda apertura legacy; rispettare le autorizzazioni F004/F008 e il gate di piattaforma prima del lookup. Confinare root/oggetto, verificare spelling, link/reparse, permessi e budget prima del primo byte, poi rivalidare l'oggetto e il legame col nome. Usare gli stessi byte per digest/dimensione e, ove richiesto, il testo UTF-8 originale per le slice; confrontare con il digest della generazione attesa e verificare token e policy ai confini. Nessuna lettura di vecchie proiezioni altrimenti negate, accesso SQLite privato, modifica schema o indebolimento delle API legacy. In assenza della capacità verificata, niente pubblicazione rigorosa o readiness fidata. Punto d'integrazione e qualificazione **OPEN / NOT VERIFIED**; Linux non qualificato e macOS negato prima del lookup restano invariati.

#### Budget e criteri di prova del lifecycle (P2-L08)

| Contatore | Cap per il lifecycle | Stato e regola |
|---|---:|---|
| Envelope canonico completo | 32 MiB | **PROPOSED**; include conferma, intento e digest; respingere prima di allocare/decodificare oltre il cap o prima di dispatch mutante. |
| Inventario e intento | 1.024 fonti per inventario; 1 conferma attiva e 1 intento pendente | Riusa D02/D07; vale individualmente per atteso pre e post, senza duplicare il pre già confermato. |
| Osservazioni store e lookup | 64 chiamate a `observe_store()`; 8.192 chiamate puntuali totali a `observe(path)`, `get_document()` e `get_chunk()` per operazione | **PROPOSED**; chiamate orchestrate, inclusi esiti vuoti/falliti, non contatori delle invocazioni interne F008. |
| Tentativi recovery | 1 per invocazione autorizzata, al massimo 3 per intento; 0 automatici | **PROPOSED**; riservare il tentativo durevolmente prima della riconciliazione; anche un crash consuma la riserva. Esaurimento: quarantena, non azzerare il contatore né creare un intento sostitutivo. |
| Lavoro di riconciliazione | 1 passaggio limitato per stato candidato (massimo 2 per tentativo), con budget unico cumulativo | **PROPOSED**; riusa D07: 256 chiamate di pagina anche vuote/terminali, 8.192 voci visitate, 64 MiB di byte ammessi e 60 s cooperativi complessivi, con i cap di lookup sopra. Nessun reset fra pre/post, nessun troncamento riuscito; i limiti non promettono recuperabilità di ogni corpus ammesso. |
| Backup lifecycle trattenuti | 0 backup gestiti da F012 | **PROPOSED**; un temporaneo privato di sostituzione non è backup né autorità di recovery. Non cambia la policy F008 sui suoi backup; ogni restore resta soggetto alla custodia e alla revoca dell'enrollment. |

I limiti di mutazione approvati restano 24 pubblicazioni nuove/modificate, 8 rimozioni verificate, 32 target distinti e al massimo un batch. Valori proposti non sono default pubblici, approvazione operativa o garanzia di latenza. Copertura non dimostrabile entro budget blocca il job o mantiene la quarantena.

**Contratto di test PROPOSED / NOT VERIFIED.** Usare repository e store temporanei, fault injection e processi distinti. Verificare: provisioning autorizzato e negato, creazione interrotta e vuoto non inferibile, record estranei e documenti a zero chunk mancanti, mismatch di root/repository/policy/scope/spazio/pipeline/epoca e token stale; handoff falso o revocato; manifest corrotto, non canonico, alterato, rollback singolo e restore accoppiato senza prova; contesa, denial del writer esterno, rilascio a crash senza unlink; crash prima/dopo ogni transizione, commit ambiguo, pre-stato non leggibile, quarantena e nessun replay; eliminazione verificata distinta da esclusione/diniego; readiness esatta e revocata per modifica o recovery. Testare zero byte prima della guardia rigorosa F008, nessun fallback, privacy dell'envelope e diagnostica redatta con `except` attivo. Per ogni budget, esatto e uno oltre, senza prefissi confermati. Eseguire regressioni F001–F012 e Alpha CLI su Windows, Linux e macOS (Python 3.13); qualificare nativamente storage/gate e scope delle fixture, Windows NTFS con DACL e token applicabili, rifiuto Linux non qualificato e macOS prima del lookup. Una simulazione o un test legacy non qualificano una piattaforma rigorosa.

### Risoluzione proposta dei gap del lifecycle v1.12 (fase 2B-P2B)

**PROPOSED.** Questo supplemento conserva v1.11 e precisa i suoi punti aperti; prevale solo nella lettura della proposta, non sostituisce D01–D07 né E02 P2-01–P2-08. Nessuna modifica runtime, autorizzazione, qualificazione o approvazione implicita. **VERIFIED a `26f64ca` per ispezione:** F005 costruisce snapshot e confronta dati senza autenticarne l'origine; F008 dispone di CAS per target e non di CAS globale in `apply_batch()`; le letture di proiezione rivalidano la sorgente corrente. F010/F011 accettano claim passivi. F012 ha osservazione rigorosa privata e piano iniziale terminale, non un issuer di ownership, inventario o readiness.

| ID | Contratto v1.11 e gap residuo | Alternative e raccomandazione v1.12 | Sicurezza, compatibilità e test discriminante | Stato |
|---|---|---|---|---|
| P2-L01 | Store dedicato; manca la prova fisica riusabile dopo restart. | Path/token soli vs binding root/store/gate da handle e catena di enrollment: scegliere il binding fisico e logico. | Rifiutare alias, sostituzione fisica, epoca o configurazione discordanti; nessun campo nuovo in `StoreToken`. | **PROPOSED** |
| P2-L02 | Handoff opaco; mancano provenienza operativa e revoca. | Snapshot o righe importati vs vista monoprocesso emessa dal broker per la sezione critica: scegliere la seconda. | Vietare replay, passaggio cross-broker e snapshot fabbricato; test token stale e documento zero chunk mancante. F005 invariato. | **PROPOSED** |
| P2-L03 | Manifest privato; mancano codec, commit point e policy restore. | Solo RAM, secondo DB o envelope sostituibile: scegliere envelope tipizzato e verificato; custodia OS, non hash come autenticità. | Nessun wire pubblico o migrazione implicita; golden bytes, tear, crash a ogni flush e restore accoppiato. | **PROPOSED** |
| P2-L04 | Broker e gate; manca enforcement e prova nativa. | Lock cooperativo solo, mutex per nome o lock su file stabile con ACL/mode: scegliere quest'ultimo più identità di servizio. | Nessun grant implicito; provare processi concorrenti, writer non mediato negato, release a crash, alias e permessi cambiati. SQLite invariato. | **PROPOSED** |
| P2-L05 | Creazione nota-vuota; manca la finestra tra `create()` ed enrollment. | Adottare un orfano apparentemente vuoto vs quarantena: scegliere esclusività e nessuna adozione. | Test crash tra create/token/enrollment, file estraneo e revisione zero; non ampliare l'authorizer F008. | **PROPOSED** |
| P2-L06 | Intento durevole; mancano transizioni e prova in caso di sorgente mutata. | Replay, inferenza da token o verifica pubblica completa: scegliere solo verifica completa e quarantena negli altri casi. | Test commit ambiguo, pre-token uguale con proiezione negata, conferma interrotta; nessun SQL privato o baseline. | **PROPOSED** |
| P2-L07 | Readiness monouso; manca il collegamento al lettore rigoroso F008. | Precheck esterno, flag pubblico, oppure capacità privata sullo stesso handle store: scegliere la capacità interna, soggetta ad approvazione. | Test nessun byte pre-guardia, replacement/revoca, scope esatto e consumo una volta; F010/F011 invariati. | **PROPOSED** |
| P2-L08 | Budget proposti; mancano contabilizzazione e conseguenze. | Reset per passaggio o contatori cumulativi: scegliere cap v1.11 con regole esplicite; nessun successo parziale. | Test esatto/oltre e chiamate fallite o ripetute; D07 e cap F008 non si alzano. | **PROPOSED** |

#### Codec privato e schema chiuso del manifest (P2-L01–P2-L03)

**Formato proposto:** envelope con esattamente `schema_version`, `body`, `body_sha256`; `schema_version` è l'intero `1` del formato privato, indipendente dalla versione della specifica. `body_sha256 = hex_lower(SHA256(canonical(body)))`. UTF-8 strict senza BOM, newline finale o spazi separatori. Ordinare tutte le chiavi per code point Unicode; l'ordine degli array è quello semantico definito sotto. Le stringhe usano i caratteri Unicode originali: escape solo per virgolette, backslash e U+0000–U+001F; usare le forme brevi JSON per backspace, tab, LF, form feed e CR, `\u00xx` minuscolo per gli altri controlli, mai escape per `/` o caratteri stampabili. Vietare surrogate anche in escape. Interi decimali esatti in `[0, 2**63-1]`, senza segno, esponente, frazione, zeri iniziali o coercizione da booleano; applicare poi i limiti semantici del campo. Nessun float. Timestamp UTC `YYYY-MM-DDTHH:MM:SS.ffffffZ`, data gregoriana valida, secondi 00–59, esattamente sei cifre frazionarie; nessun offset o leap second. `mtime_ns` resta un intero Unix esatto, mai convertito via float.

Tutti i campi elencati sono obbligatori, anche quelli nullable; `null` è ammesso solo dove indicato. Array vuoto è distinto da `null`. Rifiutare nomi duplicati a ogni livello prima di costruire mappe, campi ignoti/mancanti, trailing bytes, strutture fuori schema e byte diversi dal re-encoding canonico. Profondità proposta **16** contenitori con oggetto radice a 1; rigettare prima di materializzare un contenitore oltre soglia. Un envelope è l'unico record persistito, massimo **32 MiB** letti e scritti; niente file ausiliari per aggirare il cap. Limitare la lettura anche se la dimensione osservata cambia, e riservare le emissioni prima di accumularle. Versione non supportata: sola diagnosi redatta, nessun upgrade/repair automatico. Una migrazione futura richiede autorizzazione e contratto separati, decodifica della vecchia versione e prova di transizione con recupero, mai adozione di dati non autentici.

| Oggetto | Campi esatti e vincoli |
|---|---|
| `body` | `binding`, `sequence`, `state`, `confirmed`, `pending`, `quarantine_code`. `sequence` parte da 1 e avanza per ogni sostituzione durevole; overflow rifiutato. `state`: `known_empty`, `confirmed`, `recovery_required`, `quarantined`; `pending` è `null` in `known_empty`/`confirmed`, non nullo in `recovery_required`, può esserlo in `quarantined`. `quarantine_code` è `null` salvo in quarantena, dove è uno tra `ownership`, `restore`, `state_unverifiable`, `budget`. Non sovrascrivere evidenza illeggibile per registrare lo stato: quarantena operativa anche senza scrittura. |
| `binding` | `enrollment_id`, `canonical_root`, `root_identity`, `repository_id`, `policy_fingerprint`, `scope`, `space`, `pipeline_fingerprint`, `store_identity`, `gate_identity`, `store_epoch`. UUID in forma canonica minuscola con trattini, non nil; `scope` è il solo letterale `full_repository`. Root è spelling assoluto canonico riprodotto dal backend fidato, mai risolto partendo da un valore importato dal chiamante. Identità fisica V1 candidata NTFS: oggetto con `kind: "ntfs_file_id_v1"`, `volume_serial` (16 hex) e `file_id` (32 hex, byte di `FILE_ID_INFO` in ordine restituito); confrontare valori da handle, non numeri di handle. Serial e ID non nulli; nessun riconoscimento Linux/macOS nello schema abilitato. |
| `space`, `token`, `fingerprint` | `space`: esattamente `provider`, `model`, `version`, `dimension`, `normalization`, invarianti F009 senza wrapper wire. `token`: `store_id`, `repository_id`, `policy_fingerprint`, `store_revision`, con UUID pari a `store_epoch` e binding identici. `fingerprint`: `path`, `sha256`, `size_bytes`, `mtime_ns`; path POSIX relativo esatto secondo P2-01/guardia rigorosa e limiti F008, nessuna normalizzazione. `repository_id`, policy e snapshot mantengono i prefissi pubblici (`v1:`, `p1:`, `s1:`); digest pipeline, raw e commitment sono 64 hex minuscoli, non Base64. |
| `confirmed` e inventario atteso | `token`, `snapshot_id`, `collected_at`, `inventory`. `inventory` è ordinato per `fingerprint.path`, senza duplicati o collisioni P2-01; ogni voce ha `fingerprint`, `generation`, `chunk_count`, `symbol_count`, `document_sha256`. `generation` è positiva e non supera la revisione del token. `snapshot_id` e `collected_at` sono entrambi nulli solo per la conferma di provisioning con inventario vuoto e revisione iniziale attestata, anche se è il pre-stato di un intento. Per una conferma osservata, anche vuota, usare `RepositorySnapshot.build()` con `VERIFY_ALL`, fingerprint effettivi e timestamp osservato; verificare l'ID ricalcolato. |
| `pending` | `job_id`, `started_at`, `pre_token`, `pre_inventory_sha256`, `expected`, `targets`, `publication_targets_sha256`, `recovery_attempts`. `expected` ha lo schema di `confirmed` con snapshot effettivamente osservato e token post atteso. `pre_token` e commitment pre coincidono con `confirmed`. `targets` ordinato per path, senza duplicati/alias; ogni elemento ha `path`, `action` (`upsert`, `replace`, `delete`), `cas`, `post_document_sha256`. `cas` contiene `generation`, `store_revision`, esattamente uno non nullo: presente lega generazione di `confirmed`, assente lega revisione di `pre_token`; binding e path ereditati. `post_document_sha256` è nullo solo per `delete`. Verificare che differenze pre/post e appartenenza dei target corrispondano; ogni non-target mantiene generazione e commitment di pubblicazione. |

Il broker confronta binding e identità osservate **prima** di emettere un valore opaco sicuro. Né un manifest formalmente valido né il suo digest prova custodia o provenienza. Nessun payload arbitrario, metadato utente, testo (nemmeno chunk), vettore, chiave, credenziale, grant o handle nativo. Questi record sono privati, non un formato API o di import.

#### Commitment delle proiezioni e verifica pubblica (P2-L02, P2-L06, P2-L07)

**Encoding proposto:** per ogni dominio `chunk`, `symbol`, `vector`, `document`, `inventory`, `targets`, SHA-256 dei byte ASCII `monthasdevmind.f012.lifecycle.v1/` + nome di dominio + un byte NUL + JSON canonico della proiezione. Array in ordine prescritto, inclusi array vuoti; JSON delimita senza ambiguità i record e i campi. Le sequenze possono essere hashate in streaming senza materializzare i payload. Definire le seguenti proiezioni come array posizionali in ordine esatto:

| Dominio | Proiezione esatta |
|---|---|
| `chunk` | Lista per ordinale crescente, ogni record `[ordinal, chunk_id, start_offset, end_offset, content_hash, code]`. `code` è `null` o `[start_line, end_line, symbol_index]`, con indice nullable. Offset/coordinate F006/F007 originali, ID `c1:` invariato; il digest dei code point codificati in UTF-8 strict è confrontato col digest F006, mai con testo normalizzato. |
| `symbol` | Lista per indice crescente, record `[symbol_index, symbol_name, symbol_kind.value, parent_index, span, header_end_offset, docstring_span]`. Uno span è `[start_offset, end_offset, start_line, end_line]`; genitore e docstring possono essere nulli. Il nome simbolo è solo input volatile dell'hash, non un campo del manifest. |
| `vector` | Lista per lo stesso ordinale dei chunk: `[ordinal, chunk_id, content_hash, space, blob_sha256]`, con `blob_sha256` sui byte esatti del codec pubblico `EmbeddingVector.to_blob()` F009. Un solo vettore valido per chunk, digest e spazio esatti; zero vettori solo con zero chunk e spazio comunque dichiarato nel documento. Non persistere blob o coordinate. |
| `document` | `[repository_id, path, content_sha256, size_bytes, policy_fingerprint, pipeline_fingerprint, generation, space, chunk_count, symbol_count, code, chunk_sha256, symbol_sha256, vector_sha256]`. `code` è `null` o `[language, strategy.value, fallback_reason.value o null]`, con `language` nullable secondo F007. Timestamp di F008 e metadati utente non entrano nella proiezione: per questa composizione F012 i metadati utente delle pubblicazioni devono essere `{}` e se ne verifica l'assenza. Per zero chunk si verificano digest raw vuoto, dimensione zero, generazione, spazio e commitment delle liste vuote. |
| `inventory`, `targets` | `inventory` su `[token, snapshot_id, collected_at, inventory]` del record; `targets` su `[pre_token, expected.token, targets]` dell'intento. Liste in ordine POSIX esatto; CAS e commitment per ogni target vincolano membership e risultato. I token non sostituiscono i controlli live. |

Rifiutare path duplicati o con alias, `chunk_id` duplicati, ordinali/indici mancanti, non contigui da zero o duplicati, padri/riferimenti a simboli inesistenti, e vettori mancanti/extra/incoerenti. Origine, scope, attraversamento completo e generazioni si provano a parte: un commitment atteso non autentica lo store.

**Verifica proposta, solo API pubbliche:** campionare `observe_store()` prima e dopo sotto gate e legare le pagine allo stesso scope del cursore. `observe(path)` prova esistenza/generazione o assenza della chiave esatta nel DB, non assenza sorgente. `get_document(path)` per **ogni** atteso, anche zero chunk: verificare binding, generazione, digest/dimensione, pipeline/spazio, conteggi, code e metadata `{}`. Scorrere `iterate_chunks(include_embedding=True)` senza filtro path/spazio per provare le proiezioni e intercettare extra visibili; non limitarsi alle prime pagine o al solo spazio atteso. Verificare identità/slice anche via `get_chunk(id, include_embedding=True)` dove richiesto, sempre entro budget. Per ogni documento atteso percorrere `iterate_symbols(path)` fino a completamento, incluse liste vuote: non assumere assenza extra dal conteggio dichiarato. Una proiezione negata, instabile o fuori budget lascia il risultato non verificato. Non esiste un enumeratore globale documenti/simboli/vettori orfani; la catena dal vuoto noto, le invarianti F008 e il writer isolato sono indispensabili per escludere record non osservabili, inclusi estranei a zero chunk. Non rivendicare una verifica contro un writer SQLite arbitrario.

#### Integrazione rigorosa dentro F008 (P2-L07) — REQUIRES APPROVAL

**VERIFIED:** `SQLiteKnowledgeStore._read_source()` oggi delega a `_source()`, che usa `evaluate_path`, `os.scandir` e `open_protected_binary()` legacy; l'ammissione e `_apply()` passano da `_read_source()`, mentre `_verify_source()` lo usa per `get_document()`, `get_chunk()`, `iterate_chunks()` e pagine simboli non vuote. Anche `_scope()` risolve la root e `StoragePath._check_ancestors()` ne fa `stat` nell'assetto corrente. `observe_store()` e `observe()` non leggono contenuto né attestano lo spelling di un oggetto sorgente. Le pagine e i lookup forniscono record e proiezioni, non proprietà del corpus o autorità di mutazione.

**Interfaccia additiva minima proposta:** factory privata F008 per la sola composizione broker, con operazioni di create/open rigorose che riusano le stesse verifiche F008 di schema, storage, mode ed authorizer. La factory vincola a costruzione di ogni handle uno scope root/policy verificato e una capacità nominale privata F004/F012 non sostituibile per chiamata. Il punto di dispatch contenuto è `_read_source(path)`: sull'handle rigoroso invoca esclusivamente la capacità privata per il path POSIX esatto e il budget dell'operazione, restituisce lo stesso `AdmittedSource` tramite F008; sull'handle legacy rimane `_source()` invariato. La capacità produce bytes ammessi e prova privata di identità/size/mtime/digest dal medesimo handle; F008 verifica binding, decodifica UTF-8 strict senza rimuovere BOM o tradurre CRLF e valida dimensione e digest. Nessun nuovo flag pubblico, callback dal chiamante non fidato, monkeypatch o opzione di fallback. Factory/capacità non esistono a `26f64ca`; firme pubbliche `create/open/admit_source/get_*/iterate_*/apply_batch` e API F010/F011 invariate.

**Confine:** applicare il gate di piattaforma prima della costruzione policy che effettua lookup sorgente e prima di factory, aperture, verifica o query rigorose. Per handle rigorosi derivare `_scope` dalla root verificata e far consumare a `StoragePath` la stessa identità root provata dal backend, senza percorso legacy o `stat` per nome della sorgente; mantenere integralmente le protezioni del backing store. Spelling esatto e risoluzione confinata su handle, nessun symlink/reparse/recall, un solo hard link, accesso DACL/F004 e prenotazione dei byte prima del probe. Dopo lettura rivalidare oggetto, nome, root, policy e dimensione/mtime, computare il digest sullo stesso buffer. Legare le riletture a identità osservate nella sessione rigorosa dell'operazione: una sostituzione rilevata, anche a digest uguale, invalida la verifica; nessuna promessa di storia degli oggetti dopo restart. Policy revocata, identità differente, budget esaurito, alias o drift: nessun risultato riuscito o fallback. Per zero chunk `get_document()` deve verificare la fonte vuota reale e la generazione; pagina vuota non basta. Lookup e pagine devono legare generazione e vettore allo spazio atteso; la composizione controlla il token attorno alle letture e anche al consumo F010/F011 sullo stesso scope rigoroso. Autorità F004 e verifica grant F008 per azione/target restano separate; non convertire una lettura o un token in un grant. Punti interni proposti e prove native **NOT VERIFIED**; vietata produzione/readiness rigorosa finché non qualificati.

#### Isolamento, gate e protocollo di durabilità (P2-L03–P2-L05)

**OS vs applicazione.** Un solo broker attivo sotto account di servizio dedicato, distinto da agenti/client, senza condivisione handle o credenziali; nessuna elevazione automatica. Storage privato locale fuori dalla root per SQLite, sidecar, manifest, temporanei e lock. Associare il lock tramite enrollment e identità fisica da handle, non nome globale, PID o UUID rotabile. Un processo concorrente, anche se legittimo, non serve lo store senza gate; il gate non impedisce un accesso SQLite estraneo se l'OS permette di scrivere. Negare avvio o mettere in quarantena se permessi effettivi, root, identità, policy o token divergono. Policy invalida o `invalidate()` mediata revoca inventory/readiness; ruotare l'epoca non rinnova ownership.

| Piattaforma | Candidato tecnico, non qualificazione |
|---|---|
| Windows | Solo NTFS locale nel perimetro rigoroso. DACL protetta e, per directory private, ereditabile, limitata al principal broker e all'accesso `SYSTEM` previsto da E02; deny ai client e protezione degli antenati/sidecar. Gate candidato `LockFileEx` esclusivo, fail-immediate, sul primo byte di un file stabile verificato e aperto senza condivisione delete; handle non ereditabile. Provare token standard e limiti dei token elevati senza rinuncia alle DACL. Nessuna affermazione contro un amministratore fuori confine. |
| Linux | Candidato gate `flock(LOCK_EX | LOCK_NB)` sullo stesso file privato, descrittore non ereditato né duplicato nei figli; storage locale sotto amministrazione fidata, directory `0700`, file `0600`, verifiche owner, mount, link e antenati. Nessun mount remoto, trigger o filesystem di semantica ignota. Il gate sorgente F012 rimane **non qualificato** e non abilitabile tramite il broker. |
| macOS | F012 rigoroso disabilitato prima del lookup. Nessuna qualificazione di gate, persistenza o lettura; regressioni legacy richieste separatamente. |

**Ordine del gate.** Aprire/verificare l'oggetto privato, acquisire non bloccante, ricontrollare binding e custodia, poi accedere a manifest/F008; mai acquisirlo mentre si detiene una transazione SQLite. Tenerlo fino alla conferma o rifiuto, oppure per l'intera coppia emissione/consumo readiness. Chiudere in `finally`; provare rilascio kernel a crash. Un file di lock ancora presente non è un lock stale da rimuovere: verificare l'identità e tentare la sola acquisizione OS; niente unlink/steal, attesa, retry o cambio nome. Setup, decommission e recovery hanno autorizzazioni distinte.

**Protocollo durevole proposto:** (1) sotto gate, verificare binding, stato precedente, risorse, permessi, nessuna sostituzione e capacità di flush della piattaforma; per enrollment usare create esclusiva F008 e destinazione manifest non esistente. (2) creare esclusivamente un temporaneo non seguendo link nella stessa directory privata, protezione già corretta dalla creazione; verificare identità, owner e assenza di alias. (3) serializzare canonicamente entro budget, gestire scritture corte senza confermare dati incompleti, verificare byte/digest dall'oggetto scritto, eseguire flush runtime e flush durevole del file, senza proseguire se uno fallisce. (4) Installare atomicamente solo nella stessa directory/volume: non sovrascrivere durante enrollment iniziale; per aggiornamento sostituire solo il manifest atteso e verificare prima/dopo che risorsa e permessi restino quelli ammessi. (5) Eseguire la barriera durevole di directory/metadati del backend qualificato e verificare il manifest installato e la sequenza. **Commit point lifecycle:** solo dopo riuscita della barriera e verifica; per l'intento, nessun `apply_batch()` prima. Nessuna conferma basata su rename riuscito, sola rilettura o solo flush del file.

POSIX candidato: `fsync` del file e del descrittore della directory dopo installazione, con primitive di non sostituzione ove richieste; provarlo sul filesystem effettivo. Windows candidati: `FlushFileBuffers` sul file, operazione nativa same-volume di sostituzione e barriera di metadati da dimostrare; nessuna equivalenza di `ReplaceFileW`, opzione write-through o flush del file alla durabilità della directory è assunta. API precise, requisiti del token e garanzia power-loss su NTFS: **OPEN / NOT VERIFIED**. Fino a prova sufficiente nessun dispatch produttivo.

**Crash e cleanup:** prima dell'installazione, rimane solo il record precedente autorevole; un temporaneo, anche integro, non si promuove. Tra installazione e barriera o se questa fallisce, l'esito durevole è ignoto: in-process bloccare scritture/readiness, al restart accettare solo stato integro e riconciliabile con origine e token, mai inferirlo da filename o timestamp. Record troncato/torn, manca dopo enrollment, due identità concorrenti o installazione non verificabile: quarantena. Dopo barriera, risolvere l'intento presente secondo la macchina a stati. Pulire solo il temporaneo identificato e verificato, sotto gate, senza cancellare manifest, lock o prove in quarantena; un cleanup fallito non autorizza replay. Nessuna atomicità con F008 o tra F008 e F005.

#### Macchina a stati, restore e revoca (P2-L06)

| Stato/fase | Invariante, transizione e azioni ammesse |
|---|---|
| Non enrolled / `known_empty` | Solo provisioning separatamente autorizzato può partire da file F008 nuovo ed esclusivo. Crash prima della conferma nota-vuota: orfano in quarantena, mai adottato. Nessuna readiness da vuoto di provisioning. |
| `confirmed`, senza intento / provider in corso | Provider ed elaborazione volatile possono precedere intento; nessuna transazione F008 è ammessa. Crash prima dell'intento durevole: scartare candidati, riverificare enrollment e token; non ripubblicare automaticamente. No-op provato non crea intento né chiama il batch. |
| Intento durevole / transazione non iniziata o in corso | `recovery_required` è il solo stato persistito prima dell'unico dispatch. In memoria il job originale può ancora invocare una sola volta `apply_batch()` dopo preflight e grant; nessun altro job o readiness. Crash perde il punto di dispatch: l'intento da solo non prova né inizio né rollback. |
| Commit noto, ambiguo o conferma pendente/interrotta | Verificare post materiale atteso; per azioni provate materiali, revisione `pre + 1`, generazione dei target scritti uguale a nuova revisione, invariati intatti, target rimossi assenti. Non ammettere un intento con transizione materiale indeterminata; distinguere il no-op prima. Se commit noto ma verifica/conferma fallisce: `committed_unverified`; se commit non classificabile: `commit_unknown`. Se non si può durabilmente confermare, conservare l'intento. Al restart non fidarsi della fase volatile. |
| Recovery esplicito / quarantena | Autorizzazione distinta, gate, tentativo riservato durevolmente, osservazioni pubbliche e verifica sorgente rigorosa. Confrontare token stabile e tutte le proiezioni dello stato candidato: `not_applied` soltanto con pre-token e pre-stato integrale; `applied` soltanto con post-token atteso nella stessa epoca e post-stato integrale. Se fonte cambiata/mancante impedisce la lettura del pre, token invariato non basta. Drift estraneo, copertura mancante, revoca, esaurimento budget o prove irrecuperabili: quarantena, conservare le prove. Solo riconciliazione autorizzata con prove indipendenti o reprovisioning separato; nessun SQL privato, replay, CAS retry o avanzamento baseline. |
| Riconciliato / confermato | Un'unica sostituzione durevole conferma stato verificato e rimuove l'intento; non muta F008. `not_applied` mantiene la conferma pre; `applied` installa la conferma post. Un job nuovo richiede nuova raccolta e grant; readiness richiede nuova verifica e autorità separata. |

| Evento restore/rollback | Evidenza e disposizione V1 proposta |
|---|---|
| A. Solo manifest | Confrontare token, sequenza/identità disponibili e pubblicazione. Divergenza, file corrotto o catena non verificabile: revoca e quarantena. Un revert a pari store-token (es. contatore recovery) può non essere visibile senza prova indipendente. |
| B. Solo store | Verificare identità fisica, epoca, revisione e proiezioni attese. Un restore in-place può conservare identità fisica; non basta il path o l'hash del manifest. Divergenza non spiegata: revoca. |
| C. Coppia store/manifest | Epoca, token e digest possono combaciare pur essendo vecchi. Un'ancora monotona indipendente e non ripristinabile con la coppia è necessaria **se** il deployment deve rilevare questo caso; architettura dell'ancora **OPEN**. Senza di essa accettabile solo sotto una policy OS/operativa che dimostri l'esclusione dei restore non mediati. Se non dimostrabile, non abilitare V1 in quel deployment. |
| D. Restore interrotto | Revocare prima di modificare risorse, mantenendo la revoca fuori dal set ripristinato; non servire durante restore, al restart o con risorse discordanti. Ricostituire autorità solo con prova indipendente. |
| E. Restore completo autorizzato | Con il gate e autorità amministrativa distinta, documentare provenienza, risorsa/backup e transizione fuori dal set ripristinato. Non riattivare enrollment, token o attestazione precedenti; serve reprovisioning o riconciliazione autorizzata con prova di origine completa, senza adozione implicita di epoch nuove D05. |
| F. Sostituzione non autorizzata | Divergenze di ACL, identità, epoca, token o proiezioni comportano rifiuto anche con SHA-256 valido. Compromissione del broker o amministratore fuori confine non è rilevazione garantita; nessuna attestazione se custodia non provata. |

#### Budget, handoff e criteri di prova (P2-L02, P2-L07, P2-L08)

Tutti i nuovi limiti seguenti sono **PROPOSED**, inclusivi, non default; riservare prima di leggere/ammettere/allocare/dispatch. Contare tentativi falliti, vuoti e ripetuti. Il contatore di un'operazione copre tutte le sue fasi; un rifiuto non azzera il lavoro già tentato. Esaurimento non temporale `limit`, temporale `timeout`, subordinati all'esito di commit già noto o ambiguo. Nessun prefisso utile per conferma o readiness.

| Limite | Rationale, accounting ed esito | Test discriminante |
|---|---|---|
| 32 MiB envelope; profondità 16 | Due inventari fino a 1.024 voci con path fino a 4.096 byte occupano fino a 8 MiB di soli path prima dell'encoding; struttura fissa, digest e 32 target, senza payload o duplicazione pre. 32 MiB è un cap indipendente, non garanzia che ogni combinazione si serializzi; 16 copre lo schema e limita parsing ostile. Misurare byte canonici finali e rifiutare oltre budget prima dell'intento/dispatch. | Byte/depth esatti e +1 al confine del parser/encoder, nesting ostile, input non canonico; nessuna lettura/allocazione non bounded o sostituzione se eccede. |
| 64 `observe_store()`; 8.192 lookup puntuali | 64 lascia margine per osservazioni a inizio/fine e confini di fase, non una per pagina. 8.192 lascia margine rispetto a due candidate view da 1.024 con un lookup documento e uno di esistenza ciascuno più target/controlli; non autorizza un lookup per ogni chunk. Contare chiamate esplicite `observe_store`, `observe`, `get_document`, `get_chunk` prima del dispatch; le letture interne F008 non sono questi contatori. Usare contatori separati. | 64/65 e 8.192/8.193 con fault injection, somma pre/post e dinieghi. |
| 1 recovery per invocazione, 3 per intento, 0 automatici | Limite operativo proposto per lavoro ripetuto e nessun automatismo. Prenotazione durevole prima delle nuove verifiche; crash consuma la riserva confermata. Se la prenotazione non è verificabile non avviare il tentativo. Budget esaurito: quarantena, mai reset mediante intento sostitutivo. | Crash dopo la riserva, invocazione negata non avvia il lavoro, terzo accettato/quarto rifiutato. |
| 2 passaggi per tentativo | Al massimo uno per candidato pre/post, nessun retry; normalmente il token indica un solo candidato o nessuno. Totali unici D07: 256 pagine incluse simboli/vuote/terminali, 8.192 visite, 64 MiB ammessi, 60 s cooperativi, oltre ai contatori sopra. Prenotare byte delle nuove letture rigorose prima del probe (anche ripetute); niente reset fra candidati. Oltre 256 pagine, anche un corpus valido può essere non verificabile; non omettere pagine per renderlo pronto. | Due passaggi e terzo negato, somme cumulative e corpus legale che non rientra nelle pagine; niente conferma. |
| 0 backup F012 | Un solo temporaneo per scrittura non è un backup recuperabile; nessun archivio di generazioni o copie implicitamente adottabili. Politica backup F008 indipendente, ogni restore è mediato. | Mai creare backup, rifiutare temporaneo o copia come autorità. |

Restano vincolanti 1.024 fonti per inventario, una conferma e un intento, 24 pubblicazioni nuove/modificate, 8 rimozioni, 32 target, unico batch e tutti i cap upstream. Contare anche pagine da 100 righe/8 MiB o meno come chiamate, senza replicare il codec F008 o promettere tetti fisici globali.

**Handoff e readiness.** Sotto gate verificare binding, custodia, manifesto, token corrente e stato confermato senza intento; emettere solo internamente una vista immutabile e non serializzabile, legata a broker, enrollment, token, sequenza e sezione critica. Revoca su uscita dal gate, restart, errore, modifica/revoca di policy o configurazione, restore, cambio token o recovery. La vista conserva fingerprint F005 esatti e zero chunk, non certifica le fonti attuali: nuova raccolta rigorosa e `RepositorySnapshot.build()`/`compare_snapshots()` sono necessari; nessuna cancellazione da esclusione, diniego o snapshot arbitrario. Per readiness verificare intero inventario ammissibile, generazioni, chunk e vettori nello spazio esatto secondo le proiezioni; derivare il conteggio dell'intersezione esatta dei filtri sotto token stabile, senza riutilizzare dichiarazioni più ampie. Emissione e una query immediata sotto lo stesso gate e capacità rigorosa F008, senza rinnovo o garanzia permanente. Nessuna readiness con verifica negata, lavoro parziale o recovery. Autorità provisioning/mutazione/recovery/readiness distinte; no implicito agente, egress, esecuzione sorgenti o fabbrica permissiva. F023/F036 restano prerequisiti; redigere cause/context e traceback anche sotto `except`, senza path, hash o errori nativi/SQLite.

**Test obbligatori proposti (NOT VERIFIED):** golden UTF-8/escape/ordinamento/int64/timestamp/null e commitment, multi-hash-seed, duplicate/unknown fields, encoding malformato, troncamento e limite; binding esatto e provisioning/record stranieri; rollbacks singoli e accoppiati, restore autorizzato/interrotto e sostituzione senza autorità; fault injection a ogni write/flush/replace/barriera e crash reale prima/dopo commit/provisioning/conferma; contesa processi, writer esterno negato e release kernel; letture F008 rigorose con contatori pre-read zero, replacement anche a digest uguale, policy revocata, zero chunk e proiezioni mancanti/extra/stale; handoff falso o scaduto, invalidazione readiness, cap esatto/+1 e diagnostica senza cause/context sensibili. Regressione completa F001–F012 e Alpha CLI su Windows/Linux/macOS; qualificazione nativa separata per NTFS, DACL/token, isolamento e durabilità anche a perdita di alimentazione, Linux non qualificato e macOS negato prima del lookup. Test simulato e crash di processo non dimostrano durabilità a power-loss.

**OPEN / REQUIRES APPROVAL prima dell'implementazione:** approvare schema, proiezioni e cap proposti; factory/binding rigorosi F008 e loro integrazione con F004/F012; esatta barriera NTFS con evidenza nativa di persistenza, isolamento e gate in deployment; eventuale ancora monotona per threat model con rollback accoppiato non escludibile; integrazione autorizzativa F023/F036. Un recupero sempre conclusivo con proiezione pre negata non è promettibile con le API correnti: quarantena è la soluzione proposta, non un requisito di aggiramento.

### Registrazione dell'approvazione del lifecycle fidato v1.13 (fase 2B-P2C)

**APPROVED — Hervé, 2026-12-12.** Questa registrazione rende normativi i requisiti e i contratti di implementazione v1.12 indicati di seguito. Le etichette **PROPOSED** di v1.11/v1.12 e il requisito di approvazione architetturale del confine rigoroso F008 sono conservati come storico e superati nei soli limiti di questa registrazione; non si approvano automaticamente le primitive native candidate né le precedenti voci **OPEN** qui escluse. D01–D07, E02 P2-01–P2-08, i gate di piattaforma e le firme pubbliche non cambiano. L'approvazione non autorizza implementazione, commit, creazione di store produttivi, mutazioni, avanzamento F005 o emissione readiness.

| ID | Requisito architetturale approvato | Stato |
|---|---|---|
| P2-L01 | Uno store F008 dedicato all'intero corpus ammissibile, con root canonica verificata, identità repository F005, policy, scope, spazio F009 a cinque campi, pipeline e identità fisica dello store esatti. Nessuna adozione arbitraria; ownership non dimostrabile blocca il lifecycle. | **APPROVED** |
| P2-L02 | Solo il lifecycle fidato può consegnare un inventario opaco e completo, con fingerprint F005 esatti, membership, documenti a zero chunk, pubblicazione confermata e `StoreToken` corrente. Nessun input del chiamante o record F008 costituisce prova di origine. | **APPROVED** |
| P2-L03 | Opzione B: manifest privato, canonico e versionato, custodito dal broker; una conferma attiva, al massimo un intento pendente, binding esatti e verifica di integrità. Nessun formato pubblico, testo, vettore, metadato arbitrario, credenziale o grant. | **APPROVED** |
| P2-L04 | Un solo broker fidato con identità OS dedicata, custodia esclusiva di store e manifest, gate OS stabile, esclusivo, non bloccante e rilasciato dal kernel a crash. Nessun writer non mediato o privilegio implicito degli agenti; isolamento non verificabile blocca mutazione e readiness. | **APPROVED** |
| P2-L05 | Provisioning separatamente autorizzato: creazione esclusiva di un nuovo store noto vuoto, custodia verificata e enrollment durevole prima di mutare. Bootstrap interrotto richiede riconciliazione esplicita con prove; in mancanza, quarantena e reprovisioning autorizzato, mai adozione. | **APPROVED** |
| P2-L06 | Intento durevole prima dell'unico batch, prove pre/post esatte, recovery autorizzato e quarantena negli esiti incerti. Niente replay, retry CAS automatico o falso successo; finché il recovery è pendente nessuna nuova mutazione F008 o readiness. | **APPROVED** |
| P2-L07 | Readiness esplicita, monouso, emessa e consumata sotto lo stesso gate; vincolata a scope esatto, `StoreToken`, spazio e copertura verificata di documenti (anche a zero chunk), chunk e vettori. Revocare per drift o incertezza; non è un grant né un lease. | **APPROVED** |
| P2-L08 | Budget lifecycle della tabella seguente applicati cumulativamente con tutti i limiti D07 e upstream invariati; esaurimento fail-closed. | **APPROVED** |

#### Budget lifecycle approvati (P2-L08)

| Contatore | Massimo inclusivo e perimetro |
|---|---|
| Envelope canonico completo | **32 MiB**, compresi conferma, intento e digest; massimo **16** livelli di contenitori, radice a 1. |
| Osservazioni esplicite store | **64** chiamate a `observe_store()` per operazione. |
| Lookup puntuali espliciti | **8.192** chiamate complessive per operazione a `observe(path)`, `get_document()` e `get_chunk()`. Non contano le chiamate interne F008 in questi due contatori. |
| Tentativi recovery | **1** per invocazione separatamente autorizzata, **3** per intento pendente, **0** automatici. Riservare il tentativo durevolmente prima della riconciliazione; crash dopo riserva non azzera il contatore. |
| Passaggi di riconciliazione | **2** per tentativo, al massimo uno per candidato pre/post, con unico budget cumulativo fra passaggi, incluse pagine, byte ammessi, visite e tempo D07. |
| Backup gestiti da F012 | **0**. Il temporaneo privato di sostituzione non è backup né prova di conferma; la policy backup F008 resta indipendente. |

Prenotare prima di allocare, leggere/ammettere o invocare altro lavoro; contare anche lavoro ripetuto e chiamate fallite, vuote o terminali nelle rispettive categorie. Nessun reset fra passaggi, clamping, troncamento o successo parziale. L'eccedenza blocca nuovo lavoro o lascia la riconciliazione non confermata, senza perdere la classificazione già accertabile di commit. Restano validi 1.024 fonti per inventario, una conferma e un intento, 8.192 visite, 24 pubblicazioni nuove/modificate, 8 rimozioni, 32 target, 64 MiB di byte ammessi, 256 pagine, 60 s cooperativi, un solo batch e i limiti upstream. Anche un corpus valido può non essere verificabile entro questi cap. Nessuna garanzia hard su CPU, RSS, latenza o I/O fisico.

#### Confine rigoroso, durabilità e rollback

**APPROVED — confine rigoroso F008.** Pubblicazione fidata e verifica/consumo readiness richiedono una capacità privata di creazione/apertura riservata al broker. Vincolare la root verificata nei confini scope/storage e applicare ammissione rigorosa **dentro** `_read_source()` per ammissione, rilettura di pubblicazione e ogni rilettura protetta di proiezioni documento/chunk/simboli, inclusi zero chunk e consumo F010/F011. Verificare oggetto, autorizzazione e budget prima del primo byte; verificare di nuovo identità, policy e digest come in v1.12. Nessun flag permissivo, fallback, bypass raw del filesystem, SQL privato F012 o nuovo grant. Preservare firme e comportamento legacy F008 per F001–F011, autorizzazioni F004/F008 e API F010/F011. Se l'implementazione richiede modifiche pubbliche, **fermarsi e richiedere approvazione separata**. La capacità approvata non è implementata.

**APPROVED — manifest, intento e conferma.** Applicare lo schema privato v1.12: UTF-8 canonico, campi chiusi, ordinamento deterministico, rappresentazione intera esatta, parsing limitato, rifiuto di duplicati e campi ignoti. Conservare identità e fingerprint F005 esatti e commitment distinti per dominio su documento/generazione, chunk, simboli, vettori, inventario e target. Un commitment atteso non prova lo store attuale. Persistenza e recovery seguono il protocollo e la macchina a stati v1.12: intento confermato prima di dispatch, sostituzione nativa verificata, barriera durevole di metadati prima di dichiarare la conferma, mantenimento dell'intento in caso di esito incerto. Nessuna atomicità tra manifest, F008, F005 e filesystem. Bootstrap noto-vuoto non inventa un `snapshot_id` F005 e non abilita readiness.

| Evidenza | Policy V1 approvata |
|---|---|
| Corruzione rilevabile | Rifiutare i dati senza ripararli o sovrascrivere evidenza non verificata. |
| Mismatch rilevabile store/manifest | Quarantena, nessuna nuova mutazione o readiness. |
| Restore non verificabile | Invalidare ownership. Ristabilirla solo con riconciliazione autorizzata e prova indipendente completa, oppure con provisioning separato. |
| Commit ambiguo | Recovery richiesto; non dedurre rollback dal solo token, non riprodurre il batch, non emettere readiness. |
| Rollback accoppiato non rilevabile localmente | Rischio residuo: la coppia può essere coerente ma vecchia. Richiedere esclusione verificabile di restore non mediati o rilevazione indipendente; altrimenti non abilitare il deployment. Un'ancora monotona resta **OPEN** e richiede approvazione separata. |

SHA-256 rileva alterazioni rispetto al digest atteso, non dimostra autenticità o anti-rollback. Permessi e custodia OS, provisioning autorizzato e catena di transizioni restano obbligatori; il gate cooperativo da solo non impedisce scritture SQLite arbitrarie.

#### Verifica del sorgente e qualificazione residua

**VERIFIED per ispezione a `26f64ca`.** `apply_batch()` offre CAS per target, non CAS globale; uno `StoreToken` non è un lease sorgente. F008 usa ancora la rilettura F004 legacy. Le proiezioni della vecchia generazione possono essere illeggibili via API protette se la fonte cambia o manca: anche un pre-token invariato non prova rollback. Le pagine chunk non enumerano documenti estranei a zero chunk: servono origine nota-vuota, catena dei writer isolati e verifica puntuale di ogni documento atteso. In caso di recovery pendente o prove insufficienti, non emettere readiness o ricevute. Descrittori F010/F011 restano passivi; nessuna nuova autorità di lettura o mutazione.

**NOT VERIFIED.** Durabilità NTFS a perdita di alimentazione, sostituzione atomica durevole, barriera per directory/metadati, gate cross-process e rilascio a crash, isolamento OS del broker e diniego a writer non mediati, integrazione rigorosa F008 e lifecycle end-to-end. Windows: implementare e qualificare esclusivamente nel perimetro NTFS locale approvato. Linux: percorso sorgente rigoroso disabilitato in attesa di qualificazione nativa. macOS: F012 rigoroso negato prima del lookup; il caso di rifiuto non è stato verificato nativamente. Nessuna simulazione equivale a qualificazione.

**DEFERRED.** Autorizzazione produttiva F023/F036; distinte le autorità per provisioning, letture protette, mutazione, recovery ed emissione readiness. Nessun authorizer produttivo permissivo, privilegio agente implicito, egress predefinito o esecuzione sorgenti. Nessuna implementazione di lifecycle o issuer in questa fase.

**Test obbligatori invariati.** Conservare il contratto v1.12 e §6: codec/commitment, ownership/provenienza, record estranei e zero chunk, riletture rigorose senza pre-probe, isolamento broker, contesa e rilascio gate, crash a ogni confine durevole, commit ambiguo, recovery/quarantena, rollback/restore singolo e accoppiato, budget cumulativi, handoff e revoca readiness, privacy con cause/context redatti, comportamento Windows/Linux/macOS e regressioni F001–F012 e Alpha CLI. Questa registrazione non implementa né esegue questi test.

### Registrazione del contratto UUID privato v1.14 (fase 2B-L1-C1)

**APPROVED — Hervé, 2026-12-12.** Questa registrazione precisa esclusivamente il campo `pending.job_id` dello schema chiuso v1.12 approvato in v1.13. Non cambia la versione `1` dell'envelope. Se `pending` è un oggetto, `job_id` è obbligatorio e non nullable. Se `pending` è `null`, non esiste alcun `job_id` e non si aggiunge alcun campo sostitutivo all'envelope o al corpo.

Il valore deve essere di tipo esatto `str`, non vuoto, composto da esattamente 36 caratteri ASCII nella forma `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`, dove ogni `x` è una cifra esadecimale minuscola (`0`–`9`, `a`–`f`). L'UUID nil è vietato; non si impone alcuna versione UUID. Validare il formato, eseguire il parsing rigoroso senza forzare una versione, escludere il valore nil e confrontare esattamente la forma canonica restituita con la stringa originale. Rifiutare i valori malformati e quelli non canonici, inclusi spazi iniziali o finali, graffe, forma compatta e maiuscole. Non normalizzare, non rimuovere spazi e non convertire oggetti `UUID` in stringhe. Restano applicabili i controlli di canonicalità dell'intero envelope.

La validità dell'UUID è esclusivamente strutturale: non stabilisce ownership, non autorizza mutazione, recovery o readiness, non prova pubblicazione o autenticità e non impedisce il replay. Generazione ed emissione fidata rimangono fuori dalla fase L1. Non si introduce un'identità job pubblica: `IndexingJob(*, space, limits, dry_run=False)` resta invariato, senza `job_id`, `repository_id`, `repository_root`, `lifecycle_mode` o `authorization`. Anche tutte le altre firme pubbliche F012 e i contratti F005 e F008 restano invariati.

**Test futuri obbligatori — NOT VERIFIED:**

| Esito atteso | Casi |
|---|---|
| Accettare | UUID canonico minuscolo; UUID canonici di versioni diverse; oggetto `pending` completo con `job_id` obbligatorio; `pending: null` senza `job_id`. |
| Rifiutare | `job_id` mancante in `pending` non nullo; stringa vuota; `null`; UUID nil; maiuscole; forma compatta; graffe; spazi iniziali o finali; trattini in posizioni errate; caratteri non ASCII; cifre esadecimali non valide; tipo errato, inclusi oggetti `UUID` passati al posto di stringhe; serializzazione non canonica anche con un UUID logicamente valido. |
| Diagnostica redatta | Usare i messaggi fissi F012 senza riportare il valore rifiutato, il payload o errori nativi. Verificare anche sotto un `except` attivo che causa, contesto e traceback formattato non espongano dati sensibili. |

Nessun modello, codec, generatore UUID o test viene implementato da questa registrazione.

### Handoff storage e protocollo NTFS v1.15 (fase 2B-L2-C1)

**PROPOSED.** Questo supplemento non modifica i requisiti approvati P2-L01–P2-L08, lo schema envelope `1` o le API F001–F012. Descrive il confine privato da approvare prima di L2. Nessuna persistenza, emissione, qualificazione di durabilità o abilitazione produttiva deriva da questa revisione.

#### Handoff privato: autorità e durata

Solo il futuro broker fidato, dopo provisioning indipendente esplicitamente autorizzato, può emettere un handoff opaco, non serializzabile e non trasferibile. Il broker deve restare proprietario degli handle nativi, non ereditabili, per tutta la sezione critica. L'handoff lega indivisibilmente:

| Legame | Evidenza da verificare prima del primo accesso al manifest |
|---|---|
| Directory e volume | Directory già provisionata fuori dal repository, handle ancorato e antenati protetti, identità fisica da handle, volume fisico NTFS locale approvato e distinto da un semplice nome di drive. Verificare che gli oggetti rilevanti siano sullo stesso volume. |
| Principal e permessi | Identità di processo e token del broker, owner verificato da handle, DACL protetta e, per la directory, ereditabile, limitata al principal autorizzato e a `SYSTEM`. Nessuna impersonazione, elevazione, modifica ACL o presa di possesso implicita. |
| Destinazione | Nome foglia fisso del manifest nel contesto provisionato. Lettura o sostituzione legata all'identità fisica attesa della destinazione; prima creazione legata ad assenza verificata e separatamente autorizzata. Un file esistente, anche canonico, non è adottabile. |
| Sezione critica e scopo | Identità del gate OS già detenuto esclusivamente dal broker, enrollment, policy attiva, identità dell'operazione e autorità esplicita per **una** fra lettura, installazione iniziale o sostituzione della destinazione attesa. Conservare il legame con la stessa sezione critica fino alla verifica finale. |

Un singolo dispatch consuma l'handoff prima del primo accesso al manifest, anche se fallisce. Sono ammesse solo le verifiche interne di quell'operazione, nessun refresh, riciclo, passaggio cross-process o uso dopo riavvio. Rifiutare prima del dispatch e revocare durante l'operazione su rilascio del gate, drift di identità/volume/ACL, variazione o revoca di policy, chiusura dell'handle, cambio di token/processo o perdita della prova. Dopo un tentativo di installazione, la perdita di una precondizione rende incerto l'esito finché non riconciliato. Un path, un PID, un numero di handle, un `StoreToken`, un digest, un manifest decodificato o un oggetto costruito dal chiamante non concedono autorità. Nessuna factory pubblica o creazione implicita di directory. Emissione e enforcement da broker/provisioning restano **DEFERRED**.

#### Selezione candidata delle primitive NTFS

**SOURCE-REVIEWED.** F008 `StoragePath` verifica antenati, tipo, link e identità; `WindowsStorage` verifica principal, owner e DACL, e può pinzare un oggetto senza condivisione delete. La creazione F008 ha un authorizer distinto e le API F008 non offrono un grant di persistenza manifest. La verifica corrente per nome e il pin destinato all'apertura SQLite non sono una primitiva di replace o un confronto atomico dell'identità della destinazione. Il codec privato L1 verifica struttura, canonicalità e digest, non custodia. I test F008 di rifiuto storage non sicuro e redazione non qualificano il nuovo confine.

| Primitiva | Valutazione |
|---|---|
| [`CreateFileW`](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew), [`NtCreateFile`](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntcreatefile) | Candidato preferito: creazione NT relativa a directory già pinzata, nome foglia controllato dal broker, `FILE_CREATE`, oggetto non-directory, apertura senza seguire reparse e descriptor owner/DACL restrittivo dalla creazione. `CREATE_NEW` Win32 è esclusivo ma usa un nome; non sostituire il legame all'handle con un path arbitrario. Verificare sul nuovo handle owner, DACL, volume, tipo, assenza di reparse e unico hard link prima di scrivere. Niente riparazione della DACL dopo una creazione permissiva. |
| [`GetFileInformationByHandleEx` con `FileIdInfo`](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_info) | Confrontare volume serial e ID file fisico insieme, oltre a tipo/link/tag e DACL da handle; verificare il nome esatto nella directory pinzata prima e dopo l'installazione. Non prova autorevolezza, storia o assenza di rollback. |
| [`FlushFileBuffers`](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-flushfilebuffers) | Candidato file sync su handle scrivibile dopo flush runtime e scrittura completa. Una seconda chiamata sul parent scrivibile dopo il rename è **candidata** per metadata sync: il successo è stato osservato, non è un contratto documentato di durabilità della voce di directory. Flush di volume richiede privilegi amministrativi e non è fallback. `FILE_FLAG_WRITE_THROUGH` non è una barriera del parent. |
| [`ReplaceFileW`](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-replacefilew) | Non selezionato: opera per nome, può unire ACL e stream, e alcuni errori lasciano namespace o attributi modificati. `REPLACEFILE_WRITE_THROUGH` non è supportato; vietati flag che ignorano errori ACL/merge. |
| [`MoveFileExW`](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-movefileexw) | Non selezionato: opera per nome, nessun confronto dell'ID atteso. Non usare copy/delete, cross-volume o rinvio al riavvio. La descrizione di `MOVEFILE_WRITE_THROUGH`, inclusa la garanzia documentata per copy/delete, non qualifica una barriera separata del parent su rename NTFS. |
| [`SetFileInformationByHandle(FileRenameInfo)`](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-setfileinformationbyhandle) e [`NtSetInformationFile(FileRenameInformation)`](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntsetinformationfile) | Candidato preferito: classe NT base con [`FILE_RENAME_INFORMATION`](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/ns-ntifs-_file_rename_information), handle temporaneo con `DELETE`, `RootDirectory` già pinzata e nome foglia fisso. Non sostituire per creazione iniziale; sostituire solo per aggiornamento autorizzato e immediatamente riverificato. La variante Win32 con handle del parent è stata rifiutata sul profilo provato: niente fallback per path. Non selezionare la variante Ex, semantica POSIX o flag per scavalcare attributi, conflitti, privilegi o limiti di versione. Compatibilità dei sistemi e delle modalità di condivisione da qualificare. |

L'installazione candidata non offre CAS sull'ID della destinazione: tra verifica e rename la sola difesa ammissibile è la custodia OS dimostrata (anche su antenati e permessi di delete), con gate detenuto da tutti i writer mediati. Se un handle della precedente destinazione senza condivisione delete impedisce l'installazione, non rilassare la custodia e non usare flag di bypass; ove si debba chiudere quell'handle, ammetterlo solo dopo prova di esclusione degli altri writer e riverifica immediata nel confine pinzato. Chiudere o trattenere gli handle secondo il profilo qualificato, mai su base opportunistica. Se l'esclusione, la condivisione o il singolo rename non sono verificabili, non iniziare l'installazione. Nessun overwrite sconosciuto o trasferimento fra volumi. Alla rilettura protetta verificare il file aperto e la sua identità, imporre 32 MiB prima e durante la lettura, poi decodificare con il codec L1 (16 livelli, schema chiuso, digest e re-encoding). Non riparare, promuovere o adottare file esterni o temporanei.

#### Stati di evidenza e risultato incerto

Gli stati seguenti sono evidenza privata dell'operazione, non nuovi valori del manifest, non ricevute F008 e non autorizzazioni. **H è evidenza indipendente del deployment**, non lo stato successivo automatico di G. Senza H già ammessa non avviare scritture produttive; A–G possono essere studiati solo con fixture autorizzate.

| Stato | Precondizione ed evidenza necessaria | Errore e passo ammesso | Conferma |
|---|---|---|---|
| A `TEMP_CREATED` | Handoff valido e envelope validato; creazione esclusiva nella stessa directory. Handle del temporaneo verificato per ID, owner/DACL, volume, tipo, reparse e link. | Nessun write su creazione dubbia. Su A valido, scrivere sullo stesso handle. | No |
| B `TEMP_WRITTEN` | A; conteggio esatto dei byte, flush runtime e riscontro di lunghezza e canonicalità sullo stesso oggetto. Scritture corte non sono un successo parziale. | Stop prima di modificare destinazione; altrimenti sincronizzare dati. | No |
| C `FILE_SYNCED` | B; API di sync file riuscita e verifica finale di identità, bytes e digest del temporaneo. | Sync fallito: stop prima di D. Altrimenti riverificare gate, custodia, volume e destinazione attesa. | No |
| D `REPLACEMENT_ATTEMPTED` | C e invarianti riverificate; un solo tentativo nativo stessa directory/volume, senza sostituire in creazione. Registrare il tentativo prima della chiamata in memoria, non come prova durevole. | Dopo dispatch il fallimento o l'interruzione è incerto salvo prova positiva di mancata installazione; niente retry. Se ritorna successo, verificare solo lo stato. | No |
| E `REPLACEMENT_OBSERVED` | D; riaprire nel parent pinzato, osservare ID del temporaneo al nome finale, ACL e byte canonici/digest/sequenza attesi, e assenza del vecchio nome temporaneo. | Mismatch: incerto. Se E valido, tentare la barriera candidata. | No |
| F `METADATA_SYNC_ATTEMPTED` | E e parent ancora pinzato/valido; chiamata al meccanismo approvato per quel profilo. | Fallimento o interruzione: incerto, non ripetere. Altrimenti riverificare. | No |
| G `METADATA_SYNC_OBSERVED` | F; successo dell'API e riverifica installato/parent, binding, ACL, digest e sequenza, sotto il medesimo gate. | Drift o evidenza incompleta: incerto. Anche G riuscito non qualifica il deployment. | Solo con H indipendente e verifiche finali complete |
| H `DEPLOYMENT_DURABILITY_QUALIFIED` | Evidenza approvata in ambiente isolato per quella combinazione di build, token, NTFS, controller/driver e filtri, cache e politiche di arresto; prove crash e perdita di alimentazione con osservatore indipendente e verifica dopo riavvio. | In assenza di prova o se cambia il profilo, bloccare/riqualificare. | H da sola non conferma alcuna operazione |

Prima di D, non toccare la destinazione; pulire solo un temporaneo inequivocabilmente proprio, identificato e verificato sotto gate. Uno stato temporaneo ignoto, un rename fallito senza prova di mancata installazione, crash o power loss, errore post-replace o discordanza d'identità impongono conservazione delle prove e blocco di nuove scritture e readiness fino a riconciliazione autorizzata. Non scegliere il file da nome, data, digest o sequenza, non cancellare evidenza incerta, non riparare e non riprodurre. **Mapping proposto:** categorie F012 esistenti `corrupt` per corruzione strutturale, `limit` per cap, `store_unavailable` per indisponibilità prima del dispatch, e `not_ready` per esito installazione incerto, con classificazione privata separata. Non usare `commit_unknown` come sinonimo di installazione manifest: appartiene all'esito F008. Messaggio fisso, nessun path, hash, byte o errore nativo, e nessuna causa, contesto o traceback interno sensibili anche sotto `except` attivo.

#### Evidenza nativa, policy piattaforme e criteri di prova

**VERIFIED, osservazioni locali e non qualificazione:** Windows 11 build 26200 AMD64, CPython 3.13.18, fixture su NTFS locale con token a integrità media e ruolo Administrator non abilitato. In una directory temporanea, con byte sintetici, `FileRenameInfo` Win32 con `RootDirectory` ha restituito `ERROR_INVALID_PARAMETER` in creazione, collisione e sostituzione; namespace osservato invariato. La classe NT base con lo stesso legame al parent ha installato a nome assente e sostituito un file fixture atteso; la collisione senza sostituzione ha restituito `STATUS_OBJECT_NAME_COLLISION` senza alterare la fixture. Dopo i due successi sono stati osservati nome installato, stesso `FileIdInfo` del temporaneo, stessi byte e ritorno riuscito del flush parent scrivibile. Il probe L2 precedente aveva anche osservato diniego sul parent aperto solo in lettura. Non sono state modificate ACL esistenti, applicata elevazione o usate risorse produttive. Questi risultati non attestano un handoff, protezione DACL del temporaneo, atomicità sotto concorrenza, crash consistency, durabilità della voce di directory o comportamento dell'intero storage stack.

**OPEN / NOT VERIFIED:** primitiva di barriera metadata documentata o qualificata per il profilo ammesso, supporto/compatibilità del percorso NT con diritti minimi, protezione da writer estranei e modalità di condivisione sotto token di servizio, atomicità osservabile e durabilità a power-loss. **NOT EXECUTED:** prove native isolate di crash e power loss, qualificazione del controller/cache/driver/filtri effettivi, matrice token elevato e Linux/macOS. Windows è candidato solo NTFS locale, nessuna scrittura produttiva senza handoff approvato e H. Nessuna apertura di rete. Linux resta non qualificato e non abilitato; su macOS negare prima del lookup. Nessun allargamento di piattaforma o modifica F008 legacy.

**Test obbligatori futuri:** handoff valido, fabbricato, consumato o revocato; gate stale, drift di directory, volume, token, policy, DACL e destinazione; creazione non autorizzata, collisione, permessi, tipo non regolare, reparse, hard link, filesystem non supportato e impossibilità di cross-volume; DACL del temporaneo corretta dalla creazione; cap esatto e uno oltre, corruzione, digest, versione, noncanonicalità e troncamento; fault injection su scrittura corta, file flush, replace, metadata flush e verify finale; crash prima/dopo ogni confine, installazione interrotta e orfani senza adozione, replay, retry o falsa conferma. Usare osservatore concorrente e riapertura da processo distinto; per H, verificare dopo crash/power loss in ambiente isolato con storage approvato e distinguere stati pre e post da perdite di namespace o dati. Provare redazione con `except` attivo, token Windows standard/elevato (nessuna elevazione nel software), rifiuto Linux/macOS prima di accessi non autorizzati, regressione F001–F012 e Alpha CLI. Questo lavoro non implementa o esegue tali test applicativi.

### Registrazione dell'approvazione storage v1.16 (fase 2B-L2-C2)

**APPROVED — Hervé, 2026-12-12.** Questa registrazione rende normativi i requisiti architetturali seguenti. Il supplemento v1.15 e le etichette **PROPOSED** restano nello storico. L'approvazione del protocollo candidato vale solo per la qualificazione nativa isolata: non seleziona una barriera definitiva, non certifica il deployment e non autorizza implementazione, scritture produttive o commit. Schema manifest `1`, contratti F005/F008 e firme pubbliche F001–F012 invariati.

| Voce | Portata dell'approvazione |
|---|---|
| Handoff privato | Solo il futuro broker fidato può emettere un handoff opaco, monouso, non serializzabile e non trasferibile. È legato alla directory indipendentemente provisionata e pinzata (identità fisica, owner verificato e DACL protetta), al volume NTFS locale approvato, all'identità attesa della destinazione o all'assenza verificata ed esplicitamente autorizzata per la creazione, al gate OS già detenuto, alle identità esatte di broker, policy e operazione e all'autorità esplicita di persistenza limitata a quell'operazione. Nessun path arbitrario, handoff fabbricato dal chiamante, factory pubblica o provisioning implicito. `StoreToken`, SHA-256 e manifest decodificato non concedono autorità. Emissione fidata **DEFERRED** fino a implementazione e verifica di broker e provisioning. |
| Consumo e invalidazione | Consumare prima del dispatch; rifiutare riuso e operazioni discordanti. Invalidare al rilascio del gate, alla terminazione del broker, al drift di identità della directory o della destinazione attesa nella fase corrente, al cambio di policy o all'incertezza sulla proprietà/custodia. Restano i vincoli v1.15 su handle, token e processo. Nessuna capacità bearer riutilizzabile. |
| Protocollo candidato | Per qualificazione isolata: temporaneo protetto sullo stesso volume e nella stessa directory, envelope canonico, scrittura completa e limitata, sync file, installazione nativa sullo stesso volume, verifica identità della destinazione con riapertura indipendente e confronto dei byte, poi sync dei metadati parent con meccanismo qualificato ove supportato e verifica finale. La classe NT `FileRenameInformation` resta candidata; non usare un flag non supportato come garanzia. Rename, riapertura e successo di `FlushFileBuffers` non dimostrano durabilità a perdita di alimentazione. |
| Stati A–H | Approvate le distinzioni di v1.15: A `TEMP_CREATED`, B `TEMP_WRITTEN`, C `FILE_SYNCED`, D `REPLACEMENT_ATTEMPTED`, E `REPLACEMENT_OBSERVED`, F `METADATA_SYNC_ATTEMPTED`, G `METADATA_SYNC_OBSERVED`, H `DEPLOYMENT_DURABILITY_QUALIFIED`. A–G sono evidenze operative distinte; H richiede qualificazione indipendente del deployment. Né E né G implicano H. Conferma solo a G con H indipendente valida e verifiche finali complete. Implementazione e qualificazione **NOT VERIFIED**. |
| Esiti incerti | Sync fallito: nessuna durabilità confermata. Replace interrotto o replace osservato seguito da errore metadata: esito incerto. Mismatch d'identità: rifiuto e riconciliazione separata. Non adottare temporanei ignoti; in caso di crash preservare le prove e richiedere recovery autorizzata se l'esito non è dimostrabile. Errori fissi e redatti; nessun retry, replay, recovery implicita, inventario fidato, readiness o avanzamento baseline F005. L'installazione del manifest non è lo stato della transazione F008. |
| Sicurezza e piattaforme | Directory e temporaneo protetti dalla creazione; nessuna traversata reparse, ambiguità da hard link, sostituzione di identità, overwrite non autorizzato, presa di possesso, elevazione o storage di rete. Protezioni F008 invariate. Solo NTFS locale su Windows è candidato alla qualificazione isolata. Produzione disabilitata fino a handoff approvato e verificato e qualificazione del profilo ammesso. Linux rigoroso non qualificato e disabilitato; macOS negato prima del lookup; nessun fallback legacy. |

**NOT VERIFIED / OPEN.** Restano da qualificare la barriera metadata indipendente del parent e le relative API, diritti e vincoli di compatibilità, la sostituzione concorrente del namespace, crash consistency, durabilità a perdita di alimentazione e dell'intero storage stack, token di servizio ed elevati, layout produttivo, custodia del broker e gate OS. Il probe v1.15 vale solo per gli esiti osservati sulle fixture NTFS locali; non promuove alcuno di questi requisiti a verificato. Restano obbligatori i test v1.15, inclusi handoff/gate e drift, DACL e installazione same-volume, errori ai confini e crash, orfani/corruzione, redazione, assenza di replay/attestazioni, matrice token/piattaforma e regressioni F001–F012 e Alpha CLI. Questa registrazione non implementa L2 né aggiunge o esegue test applicativi.

### Isolamento broker e gate OS v1.17 (fase 2B-L3-A)

**PROPOSED.** Dettaglia F012-D04, P2-L04–P2-L08 e l'handoff storage v1.16. Nessun cambiamento a firme pubbliche, schema L1, contratti F005/F008, readiness o autorità di produzione. Non implementa né autorizza il broker, il gate, il provisioning o il recovery.

#### Evidenza di partenza e modello di minaccia

**SOURCE-REVIEWED.** `StoragePath` verifica antenati, tipo, link e identità, e sul percorso Windows può pinzare parent e database senza condivisione delete. `WindowsStorage` verifica owner/DACL e assenza di impersonation; per le scritture verifica anche `TokenOwner == TokenUser`, e per la directory privata richiede accesso pieno effettivo ed ereditabile del principal corrente. Non verifica chi possa avviare processi con quel SID, né offre un gate o una CAS di namespace. F008 apre SQLite per nome: `BEGIN IMMEDIATE`, CAS di revisione e gestione di commit ambiguo valgono per la transazione SQLite, non per il manifest. `MutationAuthorization` contiene byte di evidenza; l'authorizer verifica azione, repository, target e policy. Non vi è grant OS né grant implicito F012. I modelli e il codec L1 controllano binding, schema, canonicalità e digest, non origine, custodia o freschezza. L'accesso sorgente rigoroso è un confine distinto, non un'abilitazione a scrivere nello storage.

**VERIFIED, solo fixture L2-P/L2-Q a `2b9fb85`.** Su NTFS locale due create native senza overwrite hanno prodotto un vincitore; due replace con la destinazione tenuta aperta senza condivisione delete sono state respinte. La rivalidazione ha respinto una sostituzione avvenuta prima del controllo finale. Il parent scrivibile ha accettato il flush e il parent in sola lettura ha restituito accesso negato; la riapertura ha verificato l'oggetto installato nel filesystem in esecuzione. Il test non ha eseguito una sostituzione non mediata nel tratto dopo il controllo finale. **Bloccante HIGH di produzione:** `_verify_destination` chiude il proprio handle di lettura prima di `_Native._install`. La classe NT base riceve il temporaneo, il parent, il nome e il flag di sostituzione, non l'identità attesa della destinazione. Una rilettura positiva prova chi è presente dopo l'installazione, non chi è stato rimosso. Non è CAS sull'ID.

| Classe | Minaccia | Risposta e limite |
|---|---|---|
| A — contesa cooperativa | Due istanze broker legittime, processi distinti, riavvio simultaneo, attesa, crash o abbandono del gate. | Tutte le istanze usano lo stesso oggetto OS enrollato; una sola opera, l'altra rifiuta senza attesa/retry. Rilascio del kernel non significa stato consistente. |
| B — diniego OS | Client standard anche dello stesso utente interattivo, SQLite non mediato, sostituzione di file/directory, reparse, hard link e handle client aperti in precedenza. | Principal broker distinto; DACL e catena parent impediscono accessi mutanti e sostituzione ai principal estranei. Verifiche da handle e identità attesa bloccano drift. DACL da sole non revocano handle già concessi. |
| C — compromissione privilegiata | Un processo arbitrario con il principal effettivo del broker, amministratore ostile, `SYSTEM` non fidato, driver o restore/rollback privilegiato non mediato. | Fuori dal confine di protezione: tali soggetti possono eludere il gate o cambiare il confine stesso. Il TCB include OS, componenti `SYSTEM` pertinenti e amministrazione di deployment autorizzata. Non assumere sicurezza contro un amministratore ostile; se è nel threat model non abilitare questo profilo. |
| D — isolamento non verificabile | Identità stale, provenienza o ACL non attestabili, altri writer/handle possibili, layout o stack ignoti, restore non escludibile. | Fail-closed: prima del dispatch negare; dopo dispatch revocare l'autorità, conservare prove e bloccare mutazioni e readiness fino a riconciliazione autorizzata. Un restore coerente di store e manifest può richiedere un'ancora indipendente (§5, P2-L06). |

#### Principal e confine del servizio

- **Candidato Windows:** servizio avviato da SCM sotto account locale dedicato non amministratore, con `TokenUser` distinto da ogni utente interattivo, agente e altro servizio. Un SID di servizio aggiunto a un account condiviso non sostituisce questa separazione. Un processo utente sotto l'account interattivo, anche avviato da un launcher fidato, non è un'opzione V1 produttiva. Per il percorso F008 corrente esigere `TokenOwner == TokenUser`; eventuali incompatibilità del profilo sono **OPEN**, non un motivo per eludere il controllo.
- **Autorità di avvio e vita:** provisioning/operatore autorizzato configura servizio, identità, immagine, interprete, dipendenze, import e configurazione da posizioni non scrivibili dai client. Solo il supervisore autorizzato avvia, aggiorna o arresta il broker; niente logon interattivo del principal, credenziali distribuite, esecuzione di codice di repository, plugin non fidati, figli con handle o token ereditati. Verificare che ACL del servizio e del processo neghino ai client riconfigurazione, iniezione, duplicazione di handle e accesso mutante al token. Un restart genera una nuova istanza logica e non riusa capacità o esiti in memoria.
- **Token:** solo logon di servizio autorizzato e normali diritti DACL per il lavoro; verificare SID, owner del token, gruppi/privilegi effettivi, profilo di logon e assenza di token thread per l'I/O. Rifiutare broker elevato/amministrativo o con privilegi di bypass quali `SeBackupPrivilege`, `SeRestorePrivilege`, `SeTakeOwnershipPrivilege`, `SeDebugPrivilege` o `SeImpersonatePrivilege`; nessun backup intent, abilitazione di privilegi o elevazione automatica. Il client standard non accede direttamente allo storage; un token elevato non ottiene grant applicativi per il solo fatto di esserlo e un amministratore con capacità di modificare il confine rimane classe C.
- **IPC locale autenticato:** candidato RPC locale (`ncalrpc`) con ACL dell'endpoint, autenticazione verificata in entrambe le direzioni e autorizzazione per richiesta; pacchetto di autenticazione, bootstrap della fiducia e limiti del trasporto sono **OPEN**. Non accettare identità dichiarata, PID o nome endpoint come prova; niente endpoint remoto o fallback non autenticato. Separare autenticazione OS da policy/autorità F023/F036 per azione, repository, policy, scope e job. Il codice storage opera sempre con il principal broker, mai in impersonation. Nessun pathname di storage, handle filesystem/SQLite, token, grant di persistenza, inventario fidato o capacità readiness attraversa l'IPC. Le funzioni F008 rigorose restano interne; i risultati esterni non concedono autorità.

#### Custodia e verifica d'ammissione

Provisioning indipendente e separatamente autorizzato, non implementato qui: enrollment durevole di store F008 nuovo ed esclusivo, root fuori dal repository, volume fisico NTFS locale, directory private e file gate stabile; binding di repository, policy, principal e identità fisiche registrato in una fonte fidata non costruita dai client. Nessun uso di percorsi o database selezionati dal chiamante, storage remoto/cloud o esistente adottato; nessun ACL repair o takeover. La creazione iniziale del manifest è una fase di provisioning autorizzata a destinazione assente, non il caso di file mancante dopo enrollment.

| Oggetto | Custodia proposta e condizione di rifiuto |
|---|---|
| Volume, antenati e directory | Layout fisso enrollato: NTFS locale, antenati in catena fidata non sostituibile, aperture ancorate senza seguire reparse o alias e pin senza condivisione delete per gli oggetti richiesti dal profilo. Owner esatto predefinito per ogni oggetto; DACL di storage protetta e con ereditarietà controllata. Solo il SID broker dedicato e `SYSTEM` nel profilo approvato. Verificare sugli antenati anche diritti di creazione, sostituzione, `DELETE` e `FILE_DELETE_CHILD`, non solo la DACL del file finale. |
| F008 e sidecar | Solo connessioni e mutazioni mediate dal broker. Preservare `journal_mode=DELETE`, `synchronous=FULL` e le restrizioni F008; qualificare separatamente VFS/aperture per nome, pin/compatibilità con SQLite e owner/DACL di ogni sidecar dalla creazione, prima di accedere ai suoi dati. Journal inatteso o non attribuibile, WAL/SHM estranei, link multipli o drift bloccano ammissione; non aprire in modalità che normalizza o rimuove prove prima di recovery autorizzato. L'helper legacy e il lock SQLite non sono una prova di custodia. |
| Manifest, intento e temporaneo | Intento solo nel manifest canonico approvato, non file di autorità separato. Temporaneo esclusivo nella stessa directory/volume, owner e DACL protetta dalla creazione; verificare tipo, singolo hard link, assenza di reparse e identità da handle. Niente riuso o adozione di file sconosciuti. |
| File gate | File distinto da SQLite/sidecar/manifest, creato dal provisioning con owner e DACL protetta esatti. Legare volume, parent e ID file all'enrollment; solo apertura di oggetto esistente, niente create-on-open, truncate, rename o sostituzione. I candidati broker condividono solo i diritti compatibili necessari, mai `FILE_SHARE_DELETE`; non mappare il file. |

Prima di ciascuna azione critica il broker confronta evidenze da handle con enrollment/policy fidati: token e istanza, volume e ID fisici, nome esatto nella catena pinzata, tipo, link/reparse, owner, DACL effettiva (inclusi gruppo, ereditarietà e accesso mutante degli estranei), destinazione e validità del gate. Dopo l'acquisizione riverifica i binding prima di accedere a manifest/F008; ripete ai confini di installazione, dispatch e conferma, recovery e readiness. I controlli da handle non provano retroattivamente l'assenza di handle estranei: richiedere una nuova custodia isolata dalla creazione oppure evidenza di esclusione verificata; non tentare adozione o affidarsi a una scansione momentanea dei processi. Compatibilità del profilo con i controlli correnti F008, DACL dei sidecar e verifica indipendente dell'amministrazione di host restano **OPEN**.

#### Confronto delle primitive OS

| Meccanismo | Processi, nonblocking e crash/abbandono | Identità, privilegi e rischi | SQLite, deadlock e prove |
|---|---|---|---|
| [`LockFileEx`](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex) | Range esclusivo fra processi, `LOCKFILE_FAIL_IMMEDIATELY`; il kernel rilascia a chiusura o terminazione, eventualmente con ritardo. Nessun segnale di abbandono equivalente a `WAIT_ABANDONED`. | File enrollato e verificato da handle, non nome globale. Descrittore non ereditabile, nessuna duplicazione, apertura locale protetta con accesso documentato e senza delete sharing; niente privilegi speciali. Blocca il range del file, non il namespace o le viste mappate. | Range su file separato, non interferisce con i byte SQLite. Vietare reentrancy e inversione d'ordine; provare due processi, collisione, errore/pending, ritardo dopo crash e sostituzione del lock. **Raccomandato.** |
| Mutex nominato | Cross-process nel namespace corretto; [`WaitForSingleObject(..., 0)`](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject) non attende e può segnalare `WAIT_ABANDONED` su terminazione del thread proprietario se l'oggetto esiste ancora. Non è un registro durevole. | ACL di oggetto, nessun reparse su oggetto kernel, ma collisioni/pre-creazione del nome e scope sessione/globale; verificare namespace e DACL ([CreateMutexW](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createmutexw)). Non lega da solo il mutex a un file enrollato; accessi OS specifici, non equivalenti ad autorità storage. | Separabile da SQLite, ma ricorsivo per thread e bilanciamento release delicato. Provare collisioni, sessioni e abbandono. Non selezionato. |
| Handle aperto in esclusiva | Conflitto di condivisione respinge altre aperture incompatibili; chiusura/terminazione rilascia, senza segnale di abbandono. | Pin utile contro la sostituzione; identità e reparse da verificare prima di fidarsi dell'apertura, diritti DACL normali. Conflitto non identifica il titolare e non equivale a verifica ownership. | Su DB/manifest impedirebbe aperture legittime o replace; su sentinella rende l'ispezione indipendente più difficile. Provare share matrix e release; non usarlo come gate V1 da solo. |
| Altri lock nativi su file | Un lock di byte range kernel può coordinare processi; modalità fail-immediate, stato pendente e release a crash dipendono dal contratto dell'API. Nessuna deduzione di abbandono. | Stessi prerequisiti di file stabile, ACL, reparse e privilegi. Nessun vantaggio di custodia rispetto a `LockFileEx` dimostrato. | Non usare i range SQLite né introdurre un binding NT alternativo senza apposita qualificazione di errori, ordine e compatibilità. Non selezionato. |
| Coordinamento interno al broker | Dispatcher può impedire lavoro concorrente e reentrancy nello stesso processo, ma non coordina due processi o prova crash release/abbandono. | Nessun oggetto OS persistente, privilegio speciale o prova di identità; nessuna difesa da sostituzione del filesystem. | Utile solo come complemento al gate, senza lock interni annidati durante SQLite. Provare reentrancy, crash e doppio avvio. |

#### Ciclo del gate, sostituzione e handoff

1. **Apertura e acquisizione.** Il broker risolve l'enrollment, pinza il confine, apre il file gate in I/O sincrono senza crearlo, ne controlla l'identità e chiede una sola volta `LockFileEx` esclusivo con `LOCKFILE_FAIL_IMMEDIATELY` sul primo byte (offset 0, lunghezza 1). Nessuna attesa per il lock, coda interna di attesa, loop o tentativo alternativo. Contesa: `not_ready` (`gate_contended`); impossibilità di provare possesso, errore o stato pendente inatteso: negare senza accesso a manifest/F008. Un handle aperto o la presenza del file non prova possesso. Non rimuovere o cambiare nome per forzare l'ingresso. Il fail-immediate non è un limite wall-clock sui syscall di apertura o I/O.
2. **Prova e ordine.** Dopo successo, vincolare in memoria istanza broker, enrollment, handle esatto, range ed epoca privata di acquisizione, e verificare ancora ID/ACL, token e policy; nessuna query ad hoc, handle riaperto o flag del chiamante sostituisce quell'evidenza. Una sola operazione non rientrante per gate: ammissione/risorse → pin enrollment → gate OS → manifest e verifica → connessione/transazione F008 se necessaria → chiusura transazione → verifica/conferma → rilascio. Mai richiedere il gate detenendo SQLite, mai due gate nello stesso job, callback client non fidate sotto gate o stop forzato che lasci proseguire un worker. Preparazione/provider prima del gate quando possibile; rivalidare sotto gate tutte le precondizioni utilizzate. Le operazioni di lettura rigorosa, invalidazione, recovery e readiness usano lo stesso ordine; emissione e consumo readiness restano nella stessa sezione critica, senza rilascio o rinnovo intermedio.
3. **Esclusione durante replace.** Dalla prima osservazione fino alle verifiche finali, tutte le istanze broker rispettano il gate; il confine OS nega scrittura/sostituzione/creazione ad altri writer e il broker mantiene il controllo esclusivo degli handle mutanti. Rivalidare la destinazione attesa o l'assenza autorizzata immediatamente prima del dispatch. Creazione senza overwrite; sostituzione nativa una volta sola. L'eventuale chiusura necessaria del precedente handle della destinazione è ammessa solo nel profilo qualificato e con esclusione già provata, senza rinuncia ai pin degli antenati. Non usare fallback per pathname, flag di bypass della condivisione, retry o replay. Un writer estraneo ancora possibile rende il profilo non ammissibile. La soluzione è una precondizione di custodia, non una CAS del kernel. Nessuna atomicità tra F008, rename/manifest e baseline F005.
4. **Handoff privato v1.16.** Solo il broker già titolare del gate può predisporre un handoff opaco, monouso, non serializzabile e non trasferibile per una singola lettura/installazione iniziale/sostituzione. Legare al volume NTFS verificato, directory/owner/DACL da handle, identità attesa della destinazione o assenza esplicitamente autorizzata, handle/range/epoca del gate, identità esatte di istanza broker, enrollment, policy e operazione, e autorità di persistenza esplicita per quel dispatch. L'osservazione confinata non adotta un manifest sconosciuto. Consumare prima del dispatch; per intento e successiva conferma servono handoff distinti anche sotto lo stesso gate. Invalidare a rilascio del gate, terminazione del broker, chiusura handle, drift di identità, owner/DACL o policy/token, mismatch, riuso, revoca o incertezza della custodia. Nessun input caller, `StoreToken`, digest o manifest decodificato è autorità. Emissione e enforcement **DEFERRED**.
5. **Uscita.** Revocare le capacità prima del rilascio e non lasciare mutazioni o letture vincolate al gate ancora in corso. In `finally`, se acquisito, rilasciare con `UnlockFileEx` esattamente lo stesso range sullo stesso handle, poi chiuderlo; errore o prova di rilascio incerta blocca nuovo lavoro, non apre un secondo gate. A crash il cleanup del kernel può tardare: nessun break/steal, eliminazione del file o inferenza di rollback. Oggetto mancante, stale o sostituito: rifiuto/quarantena, non ricreazione on demand.

#### Crash, restart, restore e durabilità

| Confine | Decisione proposta |
|---|---|
| Prima dell'acquisizione / dopo acquisizione ma prima del dispatch | Nessuna autorità sopravvive. Tornare in stato non pronto alla partenza e verificare sotto gate enrollment, stato durevole e prove; senza intento nuovo e con pre-stato integro e riconciliato, nessun replay. Temporaneo residuo non adottabile, conservare prove. |
| Durante o dopo replace, prima della verifica/conferma | Esito incerto se il risultato non è dimostrabile; bloccare attività normale, preservare prove e quarantena operativa. Dopo riavvio non fidarsi dello stato volatile (incluse D–G). Flush parent fallito, ID inatteso o stack non qualificato non producono conferma o readiness. |
| Intento pendente / SQLite iniziato, commit ambiguo o conferma interrotta | Prima dell'unico batch, intento già durevole con G, H valida e verifica finale; nessun `apply_batch()` prima. Preservare l'intento durevole fino a conferma/recovery qualificata. `commit_unknown` riguarda F008, non replace del manifest. A restart ammettere solo recovery separatamente autorizzato sotto gate, con prove pre/post e prenotazione durevole dei tentativi approvati. Nessun replay, retry CAS o avanzamento F005. Non rimuovere prove né consentire recovery SQLite implicito nel percorso di ammissione. |
| Riavvii concorrenti, abbandono del gate o lock stale | Tutti ripartono non pronti e il vincitore rivalida lo stato sotto lo stesso gate; gli altri rifiutano. `LockFileEx` non distingue nuovo ingresso da crash del predecessore. Un'intenzione pendente, oggetto stale, binding non dimostrato o stato inconcludente non può essere promosso da un acquisitore successivo. |
| Restore / rollback | Preservare revoca e prova di origine fuori dal set ripristinato. Restore autorizzato con autorità distinta e broker fermo o esclusione dimostrata; nessun restore concorrente, adozione o riuso di epoch/attestazioni. Un rollback coerente può superare ID/digest/token: senza esclusione verificabile di restore non mediato o ancora indipendente, deployment non ammissibile. |

A `TEMP_CREATED`, B `TEMP_WRITTEN`, C `FILE_SYNCED`, D `REPLACEMENT_ATTEMPTED`, E `REPLACEMENT_OBSERVED`, F `METADATA_SYNC_ATTEMPTED`, G `METADATA_SYNC_OBSERVED` descrivono il protocollo, non il deployment. H `DEPLOYMENT_DURABILITY_QUALIFIED` richiede prova indipendente del profilo (build, token, NTFS, controller/cache/driver/filtri e osservazione post-riavvio). Nessun E/G, gate detenuto o isolamento dimostrato implica H; [il flush Windows](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-flushfilebuffers) non documenta un punto di commit durevole della voce parent dopo rename. Produzione disabilitata fino a prova di tutti i prerequisiti. Windows solo NTFS locale candidato; Linux rigoroso non qualificato/disabilitato; macOS rigoroso negato prima del lookup. Nessun fallback legacy o mutamento F001–F011.

#### Risorse e decisioni da approvare

Riutilizzare integralmente D07 e P2-L08, inclusi 60 s monotoni cooperativi per job (non deadline del gate), 32 MiB/16 livelli, unico batch, 64 osservazioni, 8.192 lookup puntuali, 1 recovery per invocazione/3 per intento/0 automatici, due passaggi cumulativi e zero backup F012. Il solo limite del protocollo gate proposto è un'acquisizione immediata per operazione, senza attesa di contesa, e un solo titolare attivo per enrollment (P2-L04). Esaurimento budget: non avviare nuovo lavoro; un timeout durante esito dubbio non può chiudere anticipatamente gli handle o promuovere lo stato. Non far dipendere la sicurezza da un timeout forzato.

| Risorsa aggiuntiva | Stato |
|---|---|
| Istanze avviate/standby per deployment e richieste che possono contendersi l'ingresso | **OPEN**; ogni store ha al massimo un titolare e nessun waiter interno, anche in presenza di più candidati contemporanei. |
| Timeout acquisizione | **PROPOSED**, nessuna attesa sul lock in contesa. Deadline per apertura/IPC e come trattare I/O nativo non interrompibile: **OPEN**. |
| Durata massima sotto gate e politica di restart/watchdog | **OPEN**; non assimilare ai 60 s cooperativi o al budget di recovery. Nessun restart è una ripetizione del job. |
| Handle aperti e richieste in coda | **OPEN**; dimensionare separatamente per enrollment/antenati, SQLite e sidecar, manifest, IPC e concorrenza. Riservare prima di aprire/ammettere; rifiutare saturazione senza code illimitate, handle trasferibili o rinnovo di grant. |

| ID | Soluzione proposta | Alternative non selezionate | Implicazioni sicurezza / compatibilità | Prove obbligatorie | Stato |
|---|---|---|---|---|---|
| L3-A01 | Principal dedicato, servizio SCM, IPC locale autenticato | Stesso utente, servizio con account condiviso | Separazione SID e processo; profilo token/F023/F036 da qualificare | T1, T8 | **PROPOSED** |
| L3-A02 | Enrollment fisico e custodia OS di directory, DB, sidecar, manifest e lock | ACL solo sul manifest, adozione di DB esistente | Esclude writer estranei non privilegiati; compatibilità F008 da provare senza cambiare legacy | T2, T4 | **PROPOSED** |
| L3-A03 | `LockFileEx` fail-immediate su file stabile | Mutex nominato, handle esclusivo, lock su DB, solo dispatcher | Identità da handle; local NTFS, nessuna CAS o barriera metadata | T3 | **PROPOSED** |
| L3-A04 | Gate non rientrante, ordinato prima di SQLite, revoca e release espliciti | Attesa/retry, ordine inverso | Evita inversioni; nessun timeout di I/O implicito | T3, T5, T6 | **PROPOSED** |
| L3-A05 | Esclusione OS più gate fino a verifica finale | Replace per nome affidandosi al controllo post, oppure sola CAS SQLite | Chiude il tratto L2-Q solo con custodia dimostrata; senza profilo nativo qualificato rifiutare | T2, T4 | **PROPOSED** |
| L3-A06 | Handoff interno v1.16 monouso per dispatch | Token caller, handle esportato, grant riutilizzabile | Revoca legata a gate/istanza/policy; nessuna modifica API o autorità da digest | T5 | **PROPOSED** |
| L3-A07 | Restart non pronto, intento durevole e recovery esplicito, quarantena | Replay, adozione del journal/temporaneo, dedurre commit da unlock | Mantiene semantiche F008/F005 e separa A–G da H; restore non sempre rilevabile | T6, T7 | **PROPOSED** |
| L3-A08 | Applicare cap esistenti, ingresso fail-immediate e progettare cap broker separati | Attese/code senza limiti, reset budget al restart | Backpressure senza dispatch parziale; numeri nuovi **OPEN** | T3, T6, T8 | **PROPOSED** |

**Contratto di test futuro — NOT VERIFIED, nessun test implementato in L3-A.**

| ID | Prove e criterio di accettazione |
|---|---|
| T1 — identità | Servizio con SID dedicato, token broker standard (non elevato), rifiuto broker elevato/admin o impersonato, client standard e altro processo dello stesso utente interattivo senza accesso mutante diretto o handle/token duplicabile; client elevato non riceve un grant implicito. Verificare confine di avvio/configurazione/IPC; non qualificare un attacco da amministratore ostile come coperto. |
| T2 — custodia | Owner/DACL protetti effettivi dalla creazione, inclusi sidecar SQLite; diniego a SQLite non mediato, altri writer e sostituzione sugli antenati; prove su ACL/gruppi, handle preesistenti, volume non ammesso, link e reparse, nessuna riparazione automatica. Un processo non fidato ammesso col SID broker implica rifiuto del profilo. |
| T3 — gate | Due processi e restart concorrenti; acquisizione immediata, unico titolare, reentrancy respinta, lock inversion assente. Terminare il titolare, osservare eventuale contesa transitoria e successiva acquisizione senza cancellazioni; nessuna inferenza di coerenza da abbandono. Gate stale/mancante, sharing incompatibile o risultato non dimostrato non autorizzano dispatch. |
| T4 — namespace | Tentativi di sostituire directory/destinazione prima e durante l'intervallo protetto; osservazione stale respinta, nessun overwrite ignoto sotto contesa lecita o accesso estraneo. Verificare pin, stesso volume, ID di temporaneo e installato, creazione senza overwrite, conflitto di sharing senza fallback; non etichettare rename come CAS. |
| T5 — handoff | Handoff fabbricato, trasferito, riusato, discordante, stale per crash/restart o revoca policy, gate rilasciato o drift: nessun accesso. Emissione/consumo readiness solo nel medesimo gate con autorità distinta, mai in presenza di incertezza. |
| T6 — crash e commit | Fault e process exit a ciascun confine, incluso crash dopo possesso e prima/dopo replace o verifica. Preservare intento, orfani ed evidenze; commit ambiguo e perdita di prova portano a quarantena. Recovery esplicito, contatori durevoli ed esaurimento budget senza replay, CAS retry o avanzamento F005. |
| T7 — durabilità | Flush parent fallito, mismatch e replace ignoto: nessuna conferma. A–G distinti e nessuna promozione a H; qualificazione indipendente del profilo in ambiente isolato con prove di crash/power loss e osservatore post-riavvio, non semplice terminazione di un processo. |
| T8 — regressioni e privacy | Errori fissi senza path, contenuti, credenziali, ID, handle o errori nativi; catene e traceback sicuri anche dentro `except` con segreto sintetico. Limiti broker esatto/oltre dopo approvazione; Linux/macOS rigorosi fail-closed, macOS prima del lookup; regressione completa F001–F012 e Alpha CLI. |

**OPEN / NOT VERIFIED:** approvazione delle decisioni L3-A, profilo di account/token e IPC, evidenza indipendente di custodia e assenza di writer/handle estranei nel layout reale, compatibilità del gate e di connessioni/sidecar F008 rigorosi, autorità F023/F036, limiti aggiuntivi, strategia restore/ancora se necessaria, barriera indipendente del parent e qualificazione H. Senza queste prove non implementare un fallback o abilitare scritture produttive. Nessuna nuova pretesa contro compromissione privilegiata.

### Registrazione dell'approvazione broker/gate v1.18 (fase 2B-L3-B)

**APPROVED — Hervé, 2026-12-12.** Le decisioni L3-A01–L3-A08 della v1.17 sono approvate nei limiti qui registrati. Le etichette **PROPOSED** e **OPEN** della proposta restano nello storico: questo supplemento risolve solo l'approvazione architetturale, non i punti tecnici ancora aperti. Firme pubbliche, schema L1, F005, F008, D07 e P2-L08 invariati. Nessun broker, gate, provisioning, recovery o persistenza produttiva implementato o autorizzato; nessun commit autorizzato.

| ID | Requisito approvato (mappatura v1.17 invariata) | Stato |
|---|---|---|
| L3-A01 | Principal Windows dedicato non amministratore, servizio SCM con autorità esplicita di avvio e IPC locale autenticato. Separare provisioning, mutazione, recovery e readiness. Niente elevazione, impersonation per scrivere, bypass backup/restore, autorità implicita degli agenti o handle filesystem/SQLite esposti ai client. Autorizzazione produttiva F023/F036 **DEFERRED**; profilo token e IPC specifici **OPEN**. | **APPROVED** |
| L3-A02 | Enrollment indipendente e custodia OS verificata su NTFS locale dedicato: identità fisiche di volume, directory, store e gate, owner esatto del broker su oggetti privati, antenati fidati, DACL protette per directory e file. Custodia di F008 SQLite e sidecar, manifest con intento, temporanei e gate. Escludere writer non mediati, adozione arbitraria di store, storage di rete, alias/reparse, hard link ambigui, riparazione automatica ACL e takeover. L'esclusione deve valere anche rispetto agli handle già aperti. | **APPROVED** |
| L3-A03 | `LockFileEx` candidato V1 Windows: range esclusivo, fail-immediate, oggetto stabile distinto da SQLite e già enrollato, non creabile dal chiamante. Coordinamento cross-process con rilascio del kernel a terminazione richiesto, non verificato per il deployment. Nessun retry silenzioso, bypass o sostituzione del lock. Il lock non impedisce scritture arbitrarie su altri oggetti. | **APPROVED, candidato** |
| L3-A04 | Gate non rientrante. Prima pin dell'enrollment, poi gate OS, infine accesso a manifest/F008; mai acquisire il gate detenendo SQLite. Tenerlo dall'osservazione della destinazione fino a rivalidazione, installazione, verifica successiva, mutazioni F008 pertinenti e conferma del lifecycle; usarlo anche per recovery e per verifica, emissione e consumo della readiness. Chiudere le operazioni protette, revocare gli handoff, rilasciare il range sullo stesso handle e chiudere. Nessuna atomicità tra filesystem, F008 e F005. | **APPROVED** |
| L3-A05 | Il gate serializza i broker autorizzati; la custodia OS nega scritture e sostituzioni estranee, anche nello spazio tra l'ultimo controllo e l'installazione e fino alla verifica finale. La classe NT di rename non effettua CAS dell'ID: nessun fallback per pathname, bypass di sharing, retry o replay. Se non è dimostrabile che nessun altro writer possa intervenire, rifiutare prima del dispatch; dopo dispatch, conservare le prove e bloccare su incertezza. Nessuna garanzia contro compromissione privilegiata dell'host. | **APPROVED** |
| L3-A06 | Handoff v1.16 privato, opaco, monouso, non serializzabile e non trasferibile, consumato prima del dispatch. Legare volume, identità directory, owner/DACL, identità attesa della destinazione o assenza esplicitamente autorizzata, gate detenuto, broker, policy, operazione e autorità di persistenza esplicita. Invalidare a rilascio gate, terminazione, drift di directory/destinazione, cambio policy, mismatch, riuso, revoca o incertezza di custodia. Emissione fidata **DEFERRED**; nessuna autorità da caller, digest, manifest o `StoreToken`. | **APPROVED** |
| L3-A07 | Riavvio non pronto. Il rilascio del gate a crash non dimostra rollback, commit o coerenza. L'intento deve essere confermato durevolmente prima dell'unico dispatch F008 e conservato indipendentemente dal lock dove il profilo è qualificato. Avvio concorrente, intento pendente, commit ambiguo, replace ignoto o drift non autorizzano nuove mutazioni o readiness. Esito incerto in quarantena operativa; recovery distintamente autorizzato, senza riparazione implicita, replay, retry CAS o avanzamento F005. | **APPROVED** |
| L3-A08 | Riutilizzare integralmente D07 e P2-L08; fail-immediate riguarda la contesa e non impone un limite wall-clock alle aperture, all'I/O o al possesso del gate. Restano **OPEN** i limiti specifici per istanze, contendenti, timeout operativo di acquisizione, durata sotto gate, restart, handle e richieste in coda. Nessun nuovo valore numerico approvato. | **APPROVED**, limiti nuovi **OPEN** |

**SOURCE-REVIEWED / VERIFIED, nei soli confini precedenti.** `StoragePath` e `WindowsStorage` verificano storage, principal, owner/DACL e possono pinzare oggetti; non attestano custodia esclusiva. `MutationAuthorization` richiede validazione dell'authorizer F008 e non è autorità OS. L1 convalida struttura e byte, non origine, custodia o freschezza. L2-P/L2-Q restano esperimenti su fixture test-only: collisioni, sharing, identità e flush osservati non verificano il futuro deployment. La soluzione al rischio HIGH L2-Q è la precondizione congiunta di L3-A05, non un nuovo potere del rename.

**NOT VERIFIED.** Qualificazione di `LockFileEx` (incluso rilascio a crash o abbandono), token di servizio, custodia broker, esclusione concorrente del namespace, integrazione rigorosa F008/sidecar, recovery, barriera dei metadati parent, comportamento a perdita di alimentazione e garanzie dello storage stack. A–G restano evidenze operative distinte; H richiede qualificazione indipendente del deployment e non deriva dal gate, dall'isolamento, da rename/riapertura o da flush riuscito. I profili IPC/token, la verifica delle condizioni di deployment, la strategia di restore/ancora se necessaria e i limiti broker restano **OPEN**.

**Piattaforme e prove normative.** Windows è candidato solo su NTFS locale, con produzione disabilitata fino a qualificazione e autorizzazione. Linux rigoroso resta disabilitato in attesa di qualificazione nativa; macOS rigoroso resta disabilitato prima del lookup. Nessun fallback legacy; comportamento F001–F011 invariato. Si conferma obbligatorio il contratto di test T1–T8 v1.17: identità e diniego a client standard/stesso utente, profili servizio/standard/elevato, contesa e acquisizione non bloccante, release a crash e abbandono, lock stale, sostituzione di directory/destinazione, DACL e sidecar, conservazione dell'intento e quarantena del commit ambiguo, forgery/riuso/revoca handoff, fallimento del flush parent, errori e catene redatti, fail-closed Linux/macOS e regressioni F001–F012/Alpha CLI. Nessuna nuova prova eseguita o implementata in questa registrazione.

### Custodia dei sidecar SQLite e identità del broker v1.19 (fase 2B-L3-F)

**PROPOSED.** Questo supplemento non approva né implementa il broker, il gate, l'handoff, la custodia o l'integrazione F008, non crea account o servizi, non modifica ACL, non qualifica nativamente le ipotesi e non cambia firme pubbliche, schema L1, contratti F005/F008 pubblici, budget approvati o decisioni L3-A01–L3-A08. Dove v1.18 non è soddisfacibile con SQLite standard, la discrepanza è registrata come **REQUIRES APPROVAL** e non è risolta silenziosamente. Le nuove decisioni L3-F01–L3-F08 sono proposte e non approvate.

#### Contraddizioni tra contratto approvato ed evidenza

| ID | Contraddizione | Evidenza | Stato |
|---|---|---|---|
| C1 | L3-A02 richiede DACL protette per directory e file; SQLite crea journal, WAL/SHM e database ereditando ACE dalla directory senza flag di protezione sul file. | **VERIFIED** L3-C/L3-E: ACE attese presenti, DACL non protetta. **SOURCE-REVIEWED**: `WindowsStorage.check` richiede protezione solo per le directory; il test F008 `_assert_windows_state_acl` accetta i file con ACE ereditate. | **REQUIRES APPROVAL** (ridefinire la protezione come protezione della directory più ACE ereditate limitate, oppure cambiare il meccanismo di creazione) |
| C2 | v1.18 richiede owner esatto; il token predefinito ha `TokenOwner` diverso da `TokenUser` e F008 rifiuta le scritture. | **VERIFIED** L3-E: `check_principal(writing=True)` fallisce. **SOURCE-REVIEWED**: il fixture F008 Windows allinea il default owner del processo al SID utente prima di creare i file; la procedura va resa esplicita nel broker. | **REQUIRES APPROVAL** (procedura di avvio del broker); nessun indebolimento di F008 |
| C3 | v1.18 vieta recovery automatico da sidecar non fidato; SQLite applica un hot journal alla prima lettura. | **VERIFIED** L3-E: il crash journal è ammesso da F008 e poi applicato. **SOURCE-REVIEWED**: `_database` e `_connect` controllano prima delle letture, ma non rifiutano la presenza di `-journal` prima di `sqlite3.connect`. | **REQUIRES APPROVAL** (cambia il comportamento di apertura F008 per journal presenti) |
| C4 | La posizione dei statement journal non è controllata da `temp_store = MEMORY`. | **SOURCE-REVIEWED** (SQLite tempfiles): journal di statement con nome casuale, fuori dalla directory possibile. **NOT VERIFIED**: nessun statement journal osservato in L3-E. | **NOT VERIFIED** |

#### Identità del broker (L3-F01, L3-F02)

| Opzione | Vantaggi | Limiti e prerequisiti | Valutazione |
|---|---|---|---|
| Virtual service account (`NT SERVICE\<nome>`) | SID unico per servizio, nessuna password gestita, nessun utente interattivo con token equivalente. | Installazione e configurazione del servizio richiedono provisioning amministrativo separato; `TokenOwner` e default owner vanno verificati; il SID dipende dal nome del servizio. | **Raccomandata** |
| Restricted service SID (`SERVICE_SID_TYPE_RESTRICTED`) | Vincolo DACL aggiuntivo per il SID del servizio; con `CreateRestrictedToken` l'accesso richiede sia il controllo sui SID abilitati sia quello sui SID restricting. | Non è un principal autonomo; tutti i servizi dello stesso processo devono essere ristretti; aggiunge World e write-restricted SID; la modifica di configurazione è documentata come effettiva al riavvio del sistema. | Difesa in profondità, **PROPOSED**, non sostitutiva |
| Account locale dedicato | Principal esplicito, DACL semplici. | Creazione e gestione credenziali amministrative, rotazione, rischio se un client gira con lo stesso account. | Alternativa solo se il virtual account non è disponibile |

- **L3-F01 (identità):** il broker opera come virtual service account non amministrativo; token non elevato; nessun privilegio di backup, restore, ownership, debug o impersonation; nessuna impersonation per scritture; default owner allineato a `TokenUser` prima di ogni operazione F008 scrivente tramite procedura di avvio **REQUIRES APPROVAL** e qualificazione nativa.
- **L3-F02 (separazione client):** i client non ricevono ADD_FILE, ADD_SUBDIRECTORY, DELETE, WRITE_DATA, WRITE_DAC, WRITE_OWNER, né lettura diretta dello store; ricevono solo risultati via IPC autenticato. Gli antenati non concedono ADD_FILE, ADD_SUBDIRECTORY o DELETE_CHILD ai client; nessun handle illimitato attraversa l'IPC; nessuna elevazione automatica.

#### Contratto di custodia dei sidecar SQLite (L3-F03)

| Oggetto | Creazione | Owner richiesto | DACL e ACE ammesse | Controlli in creazione | Controlli in apertura/recovery | Rivalidazione dopo ricreazione | Fallimento |
|---|---|---|---|---|---|---|---|
| Database principale | `create_empty` di F008 sotto il token broker allineato | SID broker esatto | Ereditata da directory protetta; ACE solo broker e SYSTEM | Verifica post-creazione da handle | `check` prima e dopo `connect`; antenati e directory pinzati | Dopo ogni apertura scrivente | `store_unavailable`; nessuna adozione |
| Rollback journal | Creato da SQLite in `BEGIN IMMEDIATE`, nella stessa directory | SID broker esatto | Ereditata; ACE solo broker e SYSTEM; flag di protezione **non richiesto** salvo C1 approvata diversamente | Non controllabile da F008 prima della creazione: solo rivalidazione al confine successivo | Presenza di `-journal` (anche di dimensione zero) prima di `connect`: rifiuto `recovery_required` senza rollback automatico | Ogni commit elimina il journal; ogni nuova creazione è rivalidata al confine successivo | `not_ready`/quarantena; nessuna cancellazione o adozione automatica |
| WAL e SHM | Non previsti: F008 richiede `journal_mode = delete` | Non applicabile | Nessuna ammessa | Presenza rifiutata | Presenza rifiutata prima di apertura | Non applicabile | `store_unavailable` |
| Statement journal | Creati da SQLite per statement multi-riga con vincoli o conflitti, con nome casuale | SID broker esatto, solo se creati in directory custodita | Come sopra | **NOT VERIFIED** la creazione con il workload F008 | Rilevamento tardivo dopo commit/rollback | Non ricreabile | Fallimento della transazione, quarantena; nessun replay |
| File temporanei SQLite | `temp_store = MEMORY` copre tabelle e indici temporanei, non journal | Broker, se ammessi | Solo broker e SYSTEM | **NOT VERIFIED** | Nessun file fuori dalla custodia accettato | Ogni ricreazione rivalidata | Fallimento chiuso |

Il contratto non indebolisce owner esatto e directory protetta. Le ACE dei file possono essere ereditate solo se l'insieme dei trustee resta limitato al broker e a SYSTEM; questa tolleranza su file è **REQUIRES APPROVAL** (C1).

#### Confine hot-journal (L3-F04)

Ordine proposto: (1) pinzare antenati e directory; (2) inventariare le voci della directory con prefisso del database e rifiutare `-journal`, `-wal`, `-shm` e voci inattese prima di qualsiasi `connect`; (3) verificare owner e ACE del database; (4) `connect`; (5) ricontrollare; (6) prima lettura, dove SQLite può applicare un hot journal. Il codice attuale ha già i controlli prima della lettura, ma manca il passo (2) (C3). Un processo dello stesso principal può creare un journal tra (2) e (6): questo non è mitigabile con il timing, ma solo dalla separazione del principal e dalla DACL di directory (L3-F02). Nessun rollback automatico da journal di qualsiasi dimensione; nessuna adozione; il recovery richiede autorità separata (L3-A07).

#### Opzioni SQLite (L3-F05)

| Opzione | Pre-creazione | Post-creazione | Hot journal | Transazioni | Recovery | Complessità | Python 3.13 | Piattaforme | Valutazione |
|---|---|---|---|---|---|---|---|---|---|
| A: VFS standard, directory protetta, validazione | Solo tramite directory | Tardiva: il journal esiste già durante la transazione | Non bloccabile prima dell'applicazione senza il passo (2) | Invariate | Invariato | Bassa | Stdlib | Solo profilo Windows qualificato | Substrato necessario, insufficiente da solo |
| B: controlli privati F008 additivi | Directory e inventario prima di `connect` | Ricontrollo ai confini e dopo commit | Rifiuto prima dell'applicazione | Invariate: nessuna modifica a `BEGIN`/`COMMIT` | Recovery separato | Media | Stdlib | Richiede controlli equivalenti per ogni piattaforma | **Raccomandata insieme ad A** |
| C: VFS personalizzato o controllo nativo della creazione | Completo | Completo | Gestibile | Da verificare | Da verificare | Alta | Richiede estensione C o dipendenza (per esempio APSW) | Da qualificare per piattaforma | **Rigettata per V1**: nuova dipendenza o codice nativo non approvato |

Journal mode `PERSIST` non è raccomandato: cambia il contratto F008 e non elimina la creazione con ACE ereditate. Pre-creare un journal vuoto è inefficace, perché SQLite lo elimina e lo ricrea a ogni commit con i default del token.

#### Integrazione minima con F008 (L3-F06) — REQUIRES APPROVAL

Nessuna modifica di API pubbliche, CAS, transazioni, F001–F011, Alpha CLI o test esistenti:
1. Inventario privato delle voci sidecar prima di `connect`, con rifiuto di qualunque journal, WAL o SHM.
2. Controllo privato delle DACL degli antenati su Windows, in sola lettura, senza ACL repair e senza nuove dipendenze.
3. Ricontrollo privato dei sidecar al confine successivo al commit e nel percorso di eccezione, con esito incerto se rilevato un oggetto inatteso.
4. Allineamento del default owner: procedura del broker all'avvio, non comportamento di F008; `check_principal` resta invariato.
5. Tolleranza di ACE ereditate sui file solo se approvata (C1); il test F008 `_assert_windows_state_acl` resta autorevole e non va indebolito.

#### Test nativi richiesti (L3-F07)

Prerequisiti: principal distinto autorizzato, provisionabile senza modificare ACL dell'host; in assenza, **NOT EXECUTED**. Test: identità e token del broker; diniego a client su scrittura, delete, ownership e lettura diretta; owner esatto e DACL di directory protetta; ricreazione del journal a ogni commit; inventario che rifiuta journal presenti prima di `connect`; journal dello stesso principal come rischio residuo documentato; crash con journal aperto rifiutato prima dell'apertura; rifiuto di WAL e SHM; osservazione dei statement journal con workload F008; contesa del gate durante transazione; crash e riavvio del broker; errori sanitizzati senza SID, percorsi, SQLite o eccezioni native.

#### Limiti aperti (L3-F08)

**OPEN:** approvazione di C1–C3; autorizzazione del provisioning del virtual service account; procedura di default owner all'avvio; osservazione dei statement journal e dei file temporanei; qualificazione del restricted SID; autenticazione IPC; limiti broker aggiuntivi; durabilità H; autorizzazione produttiva F023/F036. Nessun comportamento di produzione è autorizzato da questo supplemento.

### Risoluzione proposta C1–C3 v1.20 (fase 2B-L3-F2)

**PROPOSED.** Questo supplemento risolve per proposta i conflitti C1–C3 della v1.19. Nessuna decisione è approvata. Non modifica F008, non implementa VFS, broker o recovery, non crea account o servizi, non modifica ACL e non cambia firme pubbliche, schema L1, F005, budget approvati o decisioni L3-A01–L3-A08. Ogni garanzia non dimostrabile con API SQLite standard è registrata come **OPEN**; nessuna race è dichiarata risolta senza evidenza.

Evidenze usate: **VERIFIED** (L3-C/L3-E) ACE ereditate sui sidecar e DACL non protetta; `connect` e prima lettura osservati nel crash con journal aperto; TokenOwner diverso da TokenUser sul token predefinito; operazione `SetTokenInformation(TokenOwner)` riuscita nel processo figlio disposable. **SOURCE-REVIEWED** `WindowsStorage.check` richiede la protezione solo per le directory, `_check_ancestors` non verifica DACL degli antenati, `_database` esegue `check` prima di `_connect`, `_connect` lo ripete dopo `connect`, e il ciclo dei suffissi in `StoragePath.check` accetta `-journal` presente.

#### C1 — DACL dei sidecar

**Analisi.** La protezione SE_DACL_PROTECTED di un file non è ereditata; SQLite crea il journal con CreateFileW senza descrittore, quindi il flag non è garantibile prima che SQLite usi il file. Ciò che è verificabile prima della creazione è l'insieme delle ACE ereditabili della directory. Se la directory è protetta e le sue ACE ereditabili sono esattamente broker e SYSTEM, un sidecar creato in essa riceve solo quelle ACE (**VERIFIED** sul profilo L3-C; generalizzazione Windows **OPEN** da qualificare). L'esclusione dei client dipende quindi dalla DACL di directory dalla creazione, non dal flag sul file.

**Proposta C1.** Sostituire il requisito «DACL protetta del file» con: (a) directory protetta; (b) ACE ereditabili della directory esattamente {broker, SYSTEM}, verificate da handle prima di ogni apertura; (c) per ogni sidecar, owner esatto, ACE effettive ⊆ {broker, SYSTEM}, identità fisica, link count 1 e assenza di reparse, verificati da handle al primo confine successivo alla creazione; (d) qualsiasi mismatch è fail-closed con quarantena, senza adozione né cancellazione automatica. Per la modifica del requisito si richiede approvazione (**REQUIRES APPROVAL**).

**Residuo.** Un processo con lo stesso principal può creare o modificare sidecar prima della verifica (**OPEN**). Un client distinto non può farlo, perché la DACL di directory lo nega fin dalla creazione (**PROPOSED**, da qualificare con principal distinto). L'accettazione di ACE ereditate non è approvata perché i test la tollerano: è approvata solo la combinazione di directory protetta, ACE limitate e verifica.

**Alternativa non selezionata.** Journal mode `PERSIST` con journal pre-creato protetto: cambia il contratto F008 (**REQUIRES APPROVAL**) e il riuso del file da parte di SQLite non è verificato (**OPEN**).

#### C2 — Identità del broker e TokenOwner

**Confronto.**

| Opzione | Vantaggi | Limiti e prerequisiti | Valutazione |
|---|---|---|---|
| Virtual service account (`NT SERVICE\<nome>`) | SID unico per servizio, nessuna password, nessun utente interattivo che ottenga lo stesso token. | Installazione e configurazione richiedono provisioning amministrativo separato (**REQUIRES APPROVAL**); il default owner del token SCM è **NOT VERIFIED**. | **Raccomandata** |
| Service SID con tipo restricted (`SERVICE_SID_TYPE_RESTRICTED`) | Vincolo DACL aggiuntivo: con token ristretto l'accesso richiede anche i SID restricting. | Non è un principal autonomo; tutti i servizi del processo devono essere ristretti; aggiunge World e write-restricted SID; effetto su TokenOwner e accessi **OPEN**. | Difesa in profondità, **PROPOSED** |
| Account locale dedicato | Principal esplicito, DACL semplici. | Creazione e credenziali amministrative; rischio se un client usa lo stesso account. | Alternativa se il virtual account non è disponibile |

**Contratto di default owner.** All'avvio, prima di ogni operazione F008 scrivente, il broker verifica TokenUser e TokenOwner. Se differiscono, imposta TokenOwner uguale a TokenUser sul proprio token primario con `SetTokenInformation`, operazione locale al processo che non aggiunge privilegi (**VERIFIED** sul figlio disposable; **NOT VERIFIED** con token di servizio). Dopo l'impostazione, `check_principal(writing=True)` deve passare; altrimenti il broker rifiuta le scritture. F008 non cambia.

**Requisiti del principal.** Non amministratore; token non elevato; nessun privilegio di backup, restore, ownership, debug o impersonation; nessuna impersonation per scritture; nessun handle illimitato attraverso IPC; nessuna elevazione automatica. La DACL della directory dello store concede accesso al solo broker e a SYSTEM; i client non ricevono ADD_FILE, ADD_SUBDIRECTORY, DELETE, WRITE_DATA, WRITE_DAC, WRITE_OWNER né lettura diretta dello store; gli antenati non concedono ADD_FILE, ADD_SUBDIRECTORY o DELETE_CHILD ai client. Il default DACL del token non è usato per oggetti creati in una directory con ACE ereditabili (**OPEN**, da verificare nativamente).

**Stato.** Virtual account e restricted SID **PROPOSED**; provisioning **REQUIRES APPROVAL**; distinctness reale **NOT EXECUTED** senza principal autorizzato.

#### C3 — Hot journal

**Contratto pre-open minimo (private F008).**
1. Pinzare antenati e directory (già presente in `pin_parents`).
2. Enumerare la directory e rifiutare ogni voce con nome del database seguito da `-journal` (qualunque dimensione), `-wal` o `-shm`, anche se è reparse point o ha link multipli; l'assenza va verificata con apertura sotto directory pinzata. Il rifiuto produce `recovery_required` senza chiamare `sqlite3.connect`.
3. Se nessun sidecar è presente, aprire con `connect`, rifare il controllo di assenza tramite la verifica già esistente in `_connect`, e solo dopo eseguire la prima lettura.
4. Nessun rollback automatico: un journal presente non viene applicato, eliminato né adottato; il recovery richiede autorità separata (L3-A07).
5. Un journal dopo una transazione normale è un'anomalia: SQLite lo elimina al commit.

**Residui.** Un journal creato dopo il controllo e prima della prima lettura non è escluso dalle API standard. Un client distinto non può crearlo se la DACL della directory lo nega (**PROPOSED**). Un processo con lo stesso principal può crearlo (**OPEN**). Tenere un handle sul journal senza `FILE_SHARE_DELETE` blocca la sua eliminazione al commit e rompe la semantica transazionale; rilasciarlo prima di `connect` riapre la finestra. Quindi il vincolo «identità verificata = identità usata dalla recovery» **non è legabile con API standard: OPEN**. La garanzia proposta è: nessun recovery da journal presenti al controllo. Non è: nessun journal valido creato dopo il controllo.

**Cambio di comportamento F008.** Un crash lascia un journal; con il contratto proposto l'apertura successiva lo rifiuta invece di applicare il rollback automatico. Questo cambia il contratto di apertura e richiede approvazione (**REQUIRES APPROVAL**), con mappatura dell'esito in quarantena F012.

#### Opzioni SQLite

| Opzione | Garanzie | Residui | Compatibilità | Complessità | Qualificazione nativa | Privilegi | Test |
|---|---|---|---|---|---|---|---|
| A: VFS standard con confine di directory protetto | Esclusione dei client dalla creazione tramite DACL ereditata; owner esatto dopo allineamento | Journal creato dopo il controllo; stesso principal; hot journal applicato se presente | Invariata | Bassa | Principal distinto | Nessuno oltre al broker | Creazione, ricreazione, DACL |
| B: controlli privati F008 additivi (sopra A) | Rifiuto pre-open, verifica di antenati, ricontrollo dopo transazione | Stesso residuo di A per race con stesso principal; cambio di comportamento al crash | Invariata per API pubbliche; cambio di apertura richiede approvazione | Media | Sì, con test di rifiuto e di crash | Nessuno | Pre-open, replacement, crash |
| C: boundary nativo di creazione o VFS personalizzato | Potenziale controllo di SECURITY_ATTRIBUTES e identità per handle | Race ridotta ma da qualificare | Richiede estensione C o dipendenza (per esempio APSW), non ammessa senza approvazione | Alta | Estesa, per ogni piattaforma | Compilazione o dipendenza | Completi, più test di ABI |

**Raccomandazione minima.** A più B limitata ai punti 1–4 dell'integrazione sotto, senza dichiarare l'esclusione dello stesso principal. Non è approvata automaticamente; richiede approvazione e principal distinto per la qualificazione.

#### Integrazione F008 minima — REQUIRES APPROVAL

Nessuna modifica alle API pubbliche, a CAS, a `BEGIN`/`COMMIT`, a F001–F011, all'Alpha CLI o ai test esistenti; nessun SQL privato da F012; nessun fallback legacy.
1. Controllo privato di assenza di sidecar prima di `connect` in `_database`; rifiuto con stato non pronto F012.
2. Estensione di `StoragePath.check`, oggi accettante per `-journal` (`_storage.py`, ciclo dei suffissi), per rifiutare la presenza.
3. Verifica in sola lettura delle DACL degli antenati su Windows, aggiunta a `_check_ancestors`, senza ACL repair.
4. Ricontrollo dei sidecar dopo `_transaction`, sia su successo sia nel percorso di eccezione; oggetto inatteso = esito incerto.
5. Allineamento di TokenOwner come procedura del broker; `check_principal` resta invariato.

#### Test nativi obbligatori (nessuna implementazione in questa fase)

Prerequisito: principal distinto autorizzato; altrimenti **NOT EXECUTED**. Test: owner esatto; DACL di directory protetta e ACE dei sidecar limitate a broker e SYSTEM; diniego a client su scrittura, delete, ownership e lettura diretta; scrittura dello stesso principal come limite documentato; creazione e ricreazione del journal a ogni commit; rifiuto pre-open di qualunque journal; race di sostituzione del journal tra controllo e prima lettura (**OPEN**); rollback SQLite e WAL/SHM rifiutati; osservazione dei statement journal con workload F008 (**NOT VERIFIED**); crash e riavvio del broker con journal presente; contesa del gate durante transazione; sanitizzazione di errori e catene di eccezione; regressioni F001–F012 e Alpha CLI.

#### OPEN

Approvazione di C1–C3; principal distinto e provisioning; default DACL del token rispetto all'ereditarietà; effetto del tipo restricted SID; race di sostituzione del journal con stesso principal; statement journal e file temporanei; autenticazione IPC; durabilità H; autorizzazione produttiva F023/F036.

### Registrazione condizionata C1–C3 v1.21 (fase 2B-L3-G)

**CONDITIONALLY APPROVED** per C1 (candidato) e C3 (misura parziale fail-closed). **APPROVED DIRECTION** per C2. Questa è registrazione documentale della decisione di Hervé: non implementa F008, broker, gate, VFS, recovery, readiness o inventario; non crea account o servizi; non modifica ACL; non autorizza produzione. Le garanzie native non dimostrate restano **OPEN** o **NOT VERIFIED**. Dove un'approvazione condizionata contraddice un contratto approvato, prevale il requisito più forte.

**Conflitto preservato.** Il requisito di v1.18 (L3-A02) richiede DACL protette per directory **e file**. La candidatura C1 (protezione della directory più ACE ereditate limitate) non soddisfa il requisito sul file. Per questo il requisito di file protetto **resta in vigore**; nessun rilassamento di produzione è autorizzato. Un eventuale rilassamento richiede approvazione separata e successiva a un'esclusione dimostrata dei writer.

#### C1 — CONDITIONALLY APPROVED (candidato)

Condizioni, tutte necessarie:
1. Directory dello store protetta, di proprietà del broker, con ACE ereditabili esattamente {broker, SYSTEM}.
2. Owner esatto del sidecar uguale al SID del broker; ACE effettive ⊆ {broker, SYSTEM}; verifica da handle.
3. Identità fisica del sidecar, link count 1 e assenza di reparse point; rifiuto di ambiguità da hard link.
4. Rivalidazione fail-closed al primo confine successivo alla creazione; nessuna adozione né cancellazione automatica di un sidecar non conforme.
5. Esclusione dei client dimostrata nativamente con principal distinto (gate qualificazione A e B).

**Non approvato.** Sidecar con DACL ereditata e non protetta non è equivalente al requisito di file protetto. Un sidecar creato da SQLite non è automaticamente fidato: è fidato solo dopo le verifiche sopra.

#### C2 — APPROVED DIRECTION

- Virtual service account dedicato, distinto da ogni client.
- Nessun accesso di scrittura o cancellazione per i client; nessun accesso per cambiare owner.
- Nessuna elevazione automatica; nessun bypass tramite privilegi di backup o restore.
- Nessun handle di scrittura illimitato attraverso IPC.
- All'avvio, il broker può allineare TokenOwner a TokenUser solo tramite operazioni di token supportate e autorizzate; la procedura è esterna a F008.
- Comportamento dei token di servizio: **NOT VERIFIED**. Restricted service SID: **OPEN**.
- Nessun account o servizio creato; il provisioning richiede autorizzazione separata.

#### C3 — CONDITIONALLY APPROVED (misura parziale)

- Rifiuto prima di `sqlite3.connect()` di qualunque `-journal`, `-wal` o `-shm` pre-esistente, di qualunque dimensione.
- Nessuna adozione automatica; nessun rollback automatico di sidecar pre-esistenti non fidati; nessuna autorizzazione implicita al recovery.
- Nessuna readiness finché lo stato è incerto.

**Race del journal — OPEN.** Il controllo di assenza e `sqlite3.connect()` non sono atomici. Un controllo su percorso non vincola l'apertura SQLite successiva. Un handle senza `FILE_SHARE_DELETE` sul journal bloccherebbe la sua eliminazione al commit e romperebbe la transazione. Dunque la race non è risolta. Se non può essere esclusa da custodia del broker e qualificazione nativa, **F012 di produzione resta disabilitata**.

#### Integrazioni F008 — DEFERRED / REQUIRES SEPARATE APPROVAL

Non implementate in questa fase:
1. Controlli privati di sidecar prima di `connect`.
2. Rivalidazione privata dei sidecar dopo i confini di transazione.
3. Verifica Windows delle DACL degli antenati.
4. Contratto di allineamento del default owner all'avvio del broker.
5. Ammissione e rilettura rigorose in F008.

Preservati: API pubbliche di F008, semantica CAS, garanzie delle transazioni SQLite, comportamento F001–F011, Alpha CLI. Nessun SQL privato da F012 e nessun fallback legacy.

#### Gate di qualificazione prima di qualunque abilitazione di produzione

A. Principal distinto del broker testato nativamente.
B. Diniego di scrittura, cancellazione e cambio owner ai client dimostrato nativamente.
C. Custodia di database principale e sidecar verificata sotto il token del broker.
D. Creazione e ricreazione dei sidecar verificate.
E. Rifiuto pre-open dei journal verificato.
F. Race di sostituzione del journal esclusa da custodia applicabile, oppure esplicitamente irrisolta con produzione disabilitata.
G. Contesa del gate e rilascio a crash verificati sotto il deployment del broker.
H. Privacy e sanitizzazione delle catene di eccezione verificate.
I. Regressioni F001–F012 e Alpha CLI superate.

Nessuna simulazione sostituisce la qualificazione nativa.

#### Piattaforme

- **Windows:** candidato NTFS locale; broker e persistenza di produzione restano disabilitati.
- **Linux:** F012 strict resta non qualificata e disabilitata.
- **macOS:** F012 strict resta disabilitata prima del lookup del repository.
- Nessun fallback legacy.

#### Limitazioni di sicurezza

- `LockFileEx` è coordinamento cooperativo, non esclusione di scrittura.
- I writer con lo stesso principal restano un rischio.
- Una DACL di directory protetta non implica una DACL di file protetta.
- Un sidecar creato da SQLite non è automaticamente fidato.
- Il controllo pre-open non è atomico con `sqlite3.connect()`.
- SHA-256 non prova autenticità.
- `StoreToken` non prova ownership.
- Nessuna readiness di produzione senza lifecycle e pubblicazione verificati.

#### Contratto di test (nessun test implementato)

Identità di servizio distinta; `TokenOwner` e `TokenUser`; DACL di directory protetta; owner e ACE dei sidecar; creazione di journal, WAL e SHM; ricreazione dei sidecar; rifiuto pre-open dei journal; race di sostituzione del journal; limitazione del writer con stesso principal; diniego di scrittura e cancellazione ai client; riavvio del broker; rilascio del gate a crash; rilettura rigorosa di F008; privacy e catene di eccezione; gate Windows, Linux e macOS; regressioni complete F001–F012 e Alpha CLI.

#### Restrizioni di produzione

Nessuna abilitazione di produzione prima dei gate A–I e di approvazione separata. Nessun rilassamento del requisito di file protetto. Nessun avanzamento F005. Nessuna readiness e nessun inventario fidato. F023/F036 restano prerequisiti.

### Decisione condizionata E7-D1 v1.28 (fase 2B-P4-L9-E7-D1): mitigazione parziale create-only

**Stato e ambito.** CONDITIONALLY APPROVED (approvazione utente, 2026-12-13). È un'**eccezione parziale** alla direzione C3, limitata al provisioning di un nuovo store in F008 `create()`. **C3 globale NON è soddisfatta**: il rifiuto di qualunque `-journal`, `-wal` o `-shm` pre-esistente prima di ogni connessione F008 (`Rifiuto prima di sqlite3.connect()…` in C3, sopra) resta non implementato per `open()` e per le operazioni ordinarie. Il testo storico di C1 e C3 non è riscritto. Questa decisione non è implementazione, qualificazione nativa, readiness o autorizzazione di produzione, e non modifica la specifica F008.

**Direzioni registrate.**
- **D1.** `create()` rifiuta un `-journal` preesistente prima di `sqlite3.connect()`.
- **D2.** Il rifiuto di `-wal` e `-shm` preesistenti resta invariato; è già applicato da `StoragePath.check()` in `store/_storage.py`.
- **D3.** Si usa la categoria esistente `store_io` (`StoreIOError`); nessuna nuova categoria pubblica.
- **D4.** Nessuna cancellazione automatica, adozione, riparazione o replay del contenuto di un sidecar. La rimozione del solo inode vuoto creato da `create()` dopo un bootstrap fallito (`remove_if_empty`) non tocca i sidecar e resta invariata.
- **D5.** Il comportamento di `open()` non cambia.
- **D6.** Il comportamento di `_operation()` non cambia.
- **D7.** Un journal legittimo creato da un altro writer SQLite attivo non è rifiutato nelle operazioni concorrenti ordinarie.
- **D8.** Il controllo pre-connessione precede `sqlite3.connect()` nel percorso `create()`.
- **D9.** Nessuna modifica alle interfacce pubbliche di F008.
- **D10.** La correzione deve essere coperta da test nativi disposable e dalla regressione completa (sotto).

**Direzione di integrazione (CONDITIONAL, non implementata).** Meccanismo privato preferito: `StoragePath.check(..., reject_journal: bool = False)`. La modalità strict è usata solo dal provisioning `create()`: pre-create e post-create in `create_empty()`; pre-connessione in `_database()` quando chiamato da `create()`; post-connessione in `_connect()` quando chiamato da `create()`. Ogni altro chiamante mantiene il default `False`. Nessun controllo globale dentro ogni chiamata a `check()`.

**Perché solo `create()`.** Un `-journal` può appartenere a una transazione legittima di un altro writer attivo. Un rifiuto globale romperebbe letture durante una scrittura e scritture concorrenti (regressioni F008 `test_knowledge_store_sqlite.py` sui casi di lettura durante transazione e di scrittori concorrenti). In `create()` il database è creato in modo esclusivo e nessun journal legittimo dello store può esistere prima del bootstrap.

**Semantica dei fallimenti.** `StoreIOError` → `store_io`, con messaggio della sola categoria (`store/errors.py`, `_StoreError`). Nessun percorso, nessun contenuto di journal, nessun byte viene esposto. Nessun retry, nessun fallback, nessuna connessione alternativa, nessuna pulizia automatica.

**Limiti residui (non risolti da E7-D1).**
- La finestra TOCTOU tra controllo e uso del journal da parte di SQLite non è chiusa.
- Writer con lo stesso principal restano possibili; `LockFileEx` è coordinamento cooperativo.
- Race di sostituzione del journal: OPEN.
- Broker principal isolation mancante; custodia DACL dei file non qualificata.
- `open()` continua ad accettare un `-journal` non-hot preesistente (osservato in E7-E1); la decisione per `open()` e le operazioni ordinarie resta separata.
- P4-D3 (continuità della root fisica) e P4-D5 (replay/rollback) restano OPEN.

**Test richiesti (futuri, non implementati; disposable native, nessun database di produzione).**
- T1. `create()` senza sidecar riesce.
- T2. `create()` con `-journal` preesistente rifiuta prima di connessione.
- T3. `create()` con `-wal` preesistente rifiuta.
- T4. `create()` con `-shm` preesistente rifiuta.
- T5. I byte del journal restano invariati dopo il rifiuto.
- T6. Nessuna pulizia automatica né adozione.
- T7. `open()` invariato.
- T8. Operazioni F008 concorrenti restano funzionanti.
- T9. Il ciclo di vita del journal legittimo resta funzionante.
- T10. Errore privacy-safe `store_io`.
- T11. Regressioni F008 esistenti superate.
- T12. Suite pytest completa superata.

**Non autorizza** pubblicazione, `PublicationReceipt`, readiness, grant di mutazione o produzione. Il broker di produzione resta BLOCKED.

### Decisione condizionata broker Windows v1.29 (fase 2B-P4-L10-D1): contratto di sicurezza

**Stato e ambito.** Registrazione di direzioni architetturali condizionate per il futuro broker fidato Windows di F012. Non è implementazione, qualificazione nativa, produzione o autorizzazione di pubblicazione. Nessun servizio, account, ACL, broker, IPC, gate o codice è creato o modificato. Le decisioni storiche non sono riscritte. C3 globale resta non soddisfatta; E7-D1 resta create-only.

**Stati usati (non equivalenti).** CONDITIONALLY APPROVED DIRECTION; APPROVED CONTRACT DIRECTION; OPEN; IMPLEMENTED; HOST TESTED; NATIVE QUALIFIED; PRODUCTION ENABLED. Nessun elemento di questa sezione è IMPLEMENTED, HOST TESTED come garanzia di produzione, NATIVE QUALIFIED o PRODUCTION ENABLED.

**B1 — Principal del broker — CONDITIONALLY APPROVED DIRECTION.** Candidato preferito: servizio Windows dedicato sotto account di servizio virtuale (`NT SERVICE\<nome-servizio>`). Il nome esatto del servizio resta OPEN. Requisiti: SID distinto dal client ordinario; nessun client interattivo condivide il principal; nessuna gestione di password; privilegi minimi; nessun diritto amministrativo non necessario; nessun LocalSystem per default; token del servizio ispezionato nativamente. Prima di ogni scrittura F008, TokenUser e TokenOwner devono essere verificati; TokenOwner non è assunto uguale a TokenUser. Nessuna procedura `SetTokenInformation` è prescritta come workaround non verificato. Se l'allineamento del token non è qualificabile, l'attivazione futura del broker è bloccata.

**B2 — Custodia controllata dal broker — CONDITIONALLY APPROVED DIRECTION.** Il broker è l'unico componente applicativo fidato autorizzato a scrivere: database F008, journal di rollback SQLite, envelope del registro, file temporanei del registro, artefatti di recovery, artefatti di quarantena e file del gate. I client ordinari non ottengono accesso diretto di scrittura o cancellazione. Il broker esegue F008 nel proprio processo. Identità, manifest, snapshot o `StoreToken` forniti dal chiamante non stabiliscono custodia. I processi dello stesso principal restano dentro il confine fidato. Nessuna garanzia è dichiarata contro amministratori o SYSTEM.

**B3 — DACL protette — CONDITIONALLY APPROVED DIRECTION.** Richiesta DACL protetta per: directory del registro, file del registro, database F008, sidecar SQLite, file temporanei, artefatti di quarantena e file del gate. Principal consentiti: SID del servizio broker qualificato; SYSTEM solo se richiesto. Nessun ACE di scrittura o cancellazione per client ordinari. Verifiche richieste: owner esatto; DACL protetta; rifiuto dei reparse point; controlli hard link; evidenza di identità da handle; nessuna adozione di file estranei preesistenti. Stato implementativo: i controlli `WindowsStorage` esistenti non applicano ancora tutte le proprietà a livello di file (protezione richiesta solo per le directory, vedi C1); nessuna implementazione è dichiarata. Qualificazione nativa richiesta.

**B4 — IPC autenticato — CONDITIONALLY APPROVED DIRECTION.** Candidato preferito: named pipe Windows. Requisiti: solo connessioni locali; DACL esplicita del pipe; verifica del SID del chiamante; autorizzazione per operazione; frame limitati; validazione dell'input; limiti di risorse; richieste di mutazione resistenti al replay; errori privacy-safe; cancellazione sicura; nessuna mutazione sotto impersonation del chiamante. Il PID del client non è autenticazione. localhost non è considerato fidato. Gruppo client esatto: OPEN. IPC non implementato.

**B5 — Autorizzazione di mutazione — CONDITIONALLY APPROVED DIRECTION.** Solo il broker può costruire il `MutationAuthorizer` F008 usato per la pubblicazione fidata F012. Il broker non accetta authorizer forniti dal chiamante. Il broker verifica: enrollment, binding del repository, policy, epoca dello store, revisione dello store, target autorizzati, intento pendente, ownership del gate e evidenza nativa richiesta. Nessun nuovo token pubblico di autorizzazione è introdotto. Nessuna modifica alle API pubbliche F008. Un oggetto Python privato non è un confine di sicurezza.

**B6 — Gate nativo — CONDITIONALLY APPROVED DIRECTION.** Candidato preferito: `LockFileEx` esclusivo su file di gate di proprietà del broker. Requisiti: identità stabile da handle; binding all'enrollment; acquisizione esclusiva; nessun unlink o furto di lock; rilascio al crash verificato nativamente; esclusione di più istanze del broker; nessuna identità basata solo su PID o nome file; nessuna mutazione senza gate. Il gate è cooperativo e non sostituisce la custodia OS. Non implementato.

**B7 — Crash e riavvio — APPROVED CONTRACT DIRECTION.** Preserva integralmente P2-L06 (intento durevole, riconciliazione esplicita, quarantena negli esiti non dimostrabili) e P4-D1 (ricevuta in-process, invalidata a terminazione, riavvio e pubblicazione pendente o ignota). Regole: nessun replay automatico di mutazione; commit-unknown resta irrisolto fino a riconciliazione indipendente; intento pendente blocca nuove mutazioni e readiness; il crash del chiamante invalida l'autorità di sessione; il riavvio del broker richiede verifica indipendente dello stato durevole; nessun `PublicationReceipt` ricostruito dalla cache del chiamante; stato non verificabile fallisce chiuso; quarantena e recovery richiedono autorità esplicita. Recovery non implementato.

**B8 — Rollback — OPEN.** P4-D5 resta OPEN. Nessuna ancora indipendente contro il rollback è approvata. Epoca dello store, revisione e sequenza del registro non bastano a rilevare un restore coerente dell'intero stato. Nessuna ancora crittografica o monotona è introdotta. Produzione BLOCKED.

**B9 — Continuità della radice fisica — OPEN.** P4-D3 resta OPEN. L'identità logica F005 non prova la continuità della radice fisica. FileIdInfo NTFS è solo fonte candidata di identità. L'accesso alla sorgente da handle attraverso F008 apply resta non qualificato. Nessuna implementazione di continuità è approvata. Produzione BLOCKED.

**Qualificazioni native richieste (N1–N15).** Nessuna è qualificata. Ciascuna richiede evidenza nativa indipendente prima di qualsiasi stato superiore: N1 identità del token del servizio; N2 compatibilità TokenOwner/TokenUser; N3 diniego DACL ai client ordinari; N4 DACL protette a livello di file; N5 journal SQLite di proprietà del broker; N6 autenticazione peer della named pipe; N7 rifiuto del replay IPC; N8 esclusività del gate; N9 rilascio del gate dopo crash; N10 esclusione di più broker; N11 operazioni F008 sotto il principal del broker; N12 resistenza alla sostituzione del journal; N13 durabilità del registro; N14 continuità della radice; N15 protezione dal rollback.

**Limiti.** Nessuna autorizzazione a implementazione, servizio, account, ACL, pubblicazione, readiness o produzione. API pubbliche F008, F005, decisioni P4-D1–P4-D6, O1–O7 ed E7-D1 restano invariate.

### Decisione condizionata IPC V1 v1.30 (fase 2B-P4-L11-D1): contratto strutturale minimo di sola lettura

**Stato e ambito.** Registrazione di una direzione IPC strutturale minima per il futuro broker Windows. Non è implementazione di IPC, broker, servizio, account, ACL, sessione, handler, pipe o codice. Non introduce sessioni fidate, autorità di enrollment, autorità di mutazione, `PublicationReceipt`, readiness o capacità di broker produttivo. Le decisioni storiche non sono riscritte. P4-D3 e P4-D5 restano OPEN; C3 globale resta incompleta; produzione BLOCKED.

**IPC-D1 — Versione del protocollo — CONDITIONALLY APPROVED DIRECTION.** Versione candidata: `1`. È l'unica versione supportata dal futuro codec strutturale puro. Negoziazione, migrazione e deprecazione: OPEN. Nessun fallback di compatibilità.

**IPC-D2 — Codifica canonica — APPROVED STRUCTURAL DIRECTION.** Riuso obbligatorio dei primitivi canonici UTF-8 di `_manifest_wire.py` (`_parse`, `_canonical`, `_hash` e i limiti di profondità). Requisiti: chiavi duplicate rifiutate; campi sconosciuti rifiutati; numeri non finiti rifiutati; BOM rifiutato; serializzazione canonica e deterministica; validazione rigorosa dei tipi; limiti di profondità. Nessun secondo parser. La codifica canonica non stabilisce autenticità del messaggio.

**IPC-D3 — Dimensione del messaggio — CONDITIONALLY APPROVED DIRECTION.** Limite strutturale massimo candidato: 65536 byte per messaggio. È un limite del messaggio strutturale, non una dimensione di buffer della named pipe né una garanzia di framing di trasporto; il limite del frame di trasporto resta soggetto a revisione nativa. I messaggi oltre il limite sono rifiutati. Il limite di 32 MiB del manifest non è riusato come default IPC.

**IPC-D4 — Identità della richiesta — APPROVED STRUCTURAL DIRECTION.** `request_id` è un UUID canonico non nil, validato con il contratto UUID F012 esistente. Serve solo alla correlazione. Non stabilisce identità del chiamante, autenticazione, autorizzazione, resistenza al replay o enrollment fidato.

**IPC-D5 — Operazioni iniziali — CONDITIONALLY APPROVED DIRECTION.** Operazioni candidate, solo informative: `health` e `capabilities`. Non espongono contenuti del registro o dello store, percorsi del repository, segreti di enrollment, token interni o identificatori di sicurezza nativi. Schemi esatti di richiesta e risposta: soggetti ad approvazione separata (OPEN). Nessun handler implementato. Operazioni non disponibili: `publish`, `recover`, `enroll`, `authorize`, `apply_batch`.

**IPC-D6 — Confine di sessione — APPROVED SECURITY CONSTRAINT.** Il codec strutturale V1 non ha identificatore di sessione fidato. Emissione autenticata, scadenza, binding al SID e ciclo di vita della sessione: OPEN. Nessun token di sessione fornito dal chiamante. `request_id` non è un identificatore di sessione.

**IPC-D7 — Replay — APPROVED SECURITY CONSTRAINT.** Il rilevamento strutturale di duplicati non stabilisce resistenza al replay; nessuna garanzia di replay è dichiarata. La protezione futura richiede: sessione autenticata con stato di proprietà del broker, ordinamento delle richieste, semantica di scadenza e cancellazione, qualificazione nativa. N7 resta non qualificata. Nessuna operazione di mutazione è disponibile.

**IPC-D8 — Semantica degli errori — REQUIRES ADDITIONAL EVIDENCE, OPEN.** Riuso del vocabolario di errori esistente solo dove contestualmente approvato. Non mappare automaticamente i frame IPC malformati a `configuration`. Restano OPEN: input IPC malformato; versione non supportata; operazione sconosciuta; fallimento di autenticazione; richiesta duplicata; sospetto di replay; cancellazione; interruzione IPC. Nessuna nuova categoria pubblica di errore. La validazione pura non assegna categorie terminali non approvate.

**IPC-D9 — Trasporto nativo — REQUIRES NATIVE QUALIFICATION, OPEN.** Trasporto futuro preferito: named pipe Windows autenticata. OPEN: nome della pipe; DACL della pipe; gruppo client approvato; verifica del SID del chiamante; framing; ciclo di vita della sessione; cancellazione; protezione dal replay; limiti di risorse. Nessun trasporto implementato. Nessuna fiducia implicita in localhost.

**Forme dei messaggi concettuali (non schemi approvati).**
- Richiesta: `protocol_version`, `request_id`, `operation`, `body`.
- Risposta: `protocol_version`, `request_id`, `status`, `body` oppure `category`.
- Chiavi esatte. Nessun `session_id` nella richiesta strutturale iniziale. Nessun campo che porti autorità (token, receipt, authorizer, grant, enrollment, snapshot come autorità).
- Il futuro codec si FERMA se gli schemi mancanti impediscono una validazione sicura.

**Limiti.** Nessuna autorizzazione a implementazione IPC, broker, servizio, account, ACL, pubblicazione, readiness o produzione. Nessuna qualificazione nativa dichiarata. F008, F005, B1–B9, P4-D1–P4-D6, O1–O7 ed E7-D1 restano invariati.

### Schemi operativi IPC V1 v1.31 (fase 2B-P4-L11-D2): `health` e `capabilities` informativi

**Stato e ambito.** Schemi strutturali minimi PROPOSED, soggetti ad approvazione separata. I nomi delle operazioni restano CONDITIONALLY APPROVED come da IPC-D5. Non è implementazione di IPC, handler, trasporto, broker, sessione, autenticazione o capability discovery. Nessuna risposta dichiara readiness, fiducia di enrollment, stato dello store, verifica del registro, completamento di pubblicazione o recovery, né autorizzazione di mutazione.

**Compatibilità con i contratti esistenti (verificata).**
- `_manifest_wire.py` (`_parse`, `_canonical`, `_hash`) rifiuta duplicati, numeri non finiti, BOM, UTF-8 non strict e profondità eccessiva. Per profondità e dimensione solleva però `IndexingError` di categoria `limit` (`resource_limit`), che è una categoria pubblica. Il wrapper IPC deve intercettarla e convertirla in un rifiuto interno privato, senza esporla.
- La categoria `invalid_input` mappa a `configuration` (`_errors.py`). Non è usata per frame IPC malformati (IPC-D8).
- `_uuid` (`_manifest_models.py`) valida `request_id` come UUID canonico non nil.
- Nessun conflitto con le API pubbliche F008, con `PublicationReceipt` (`_InternalOnly`), con l'identità F005, con B1–B9, P4-D1–P4-D6 o O1–O7.

**Campo `service_status` — NON APPROVATO (STOP sul valore candidato).** Il valore `"available"` può essere letto come disponibilità dello store, readiness o fiducia del broker, e non può essere definito in modo sicuro. Campo più sicuro (PROPOSED): `handler_status` con valore unico `"responding"`. Significato esclusivo: il dispatcher informativo ha accettato e risposto a una richiesta strutturalmente valida, senza leggere alcuno stato. `handler_status` non afferma nulla su store, registro, broker, enrollment, pubblicazione, recovery, mutazione o readiness.

**Schema della richiesta (PROPOSED, comune alle due operazioni).** Chiavi esatte:
- `protocol_version`: intero `1` (non bool; IPC-D1).
- `request_id`: UUID canonico non nil (IPC-D4; solo correlazione).
- `operation`: stringa esatta `health` oppure `capabilities`.
- `body`: oggetto JSON vuoto `{}`.

Nessun altro campo. Non sono ammessi `session_id`, autorizzazioni, claim di enrollment, `StoreToken`, `PublicationReceipt`, token, handle, nomi di campi di estensione. Dimensione massima: 65536 byte (IPC-D3, CONDITIONALLY APPROVED).

**Risposta `health` (PROPOSED).** Chiavi esatte:
- `protocol_version`: `1`.
- `request_id`: eco della richiesta.
- `status`: `"ok"`.
- `body`: `{"handler_status": "responding"}`.

Nessun altro campo.

**Risposta `capabilities` (PROPOSED).** Chiavi esatte:
- `protocol_version`: `1`.
- `request_id`: eco della richiesta.
- `status`: `"ok"`.
- `body`: `{"operations": ["capabilities", "health"]}`.

Regole: lista chiusa di nomi esatti; ordine canonico ordinato lessicograficamente; nessun nome arbitrario; nessuna operazione di mutazione (`publish`, `recover`, `enroll`, `authorize`, `apply_batch` escluse); nessuna informazione nativa, di repository o token interno. La lista è una dichiarazione strutturale, non prova dell'esistenza di un broker fidato.

**Requisiti di validazione (PROPOSED).** Riuso di `_parse` e `_canonical` tramite un wrapper privato, senza secondo parser. Chiavi esatte per ogni oggetto; tipi esatti; UTF-8 strict; BOM rifiutato; duplicati rifiutati; campi sconosciuti rifiutati; numeri non finiti rifiutati; `bool` non accettato come intero; `body` di richiesta esattamente `{}`; `body` di risposta solo nelle forme sopra; limite di 65536 byte verificato prima del parsing; UUID canonico non nil; serializzazione canonica deterministica con confronto di ricodifica, come `_decode_manifest`.

**Contract gap: risposte d'errore (IPC-D8 OPEN).** Il validatore può rifiutare internamente un input non valido tramite un'eccezione privata non categorizzata, senza emettere una risposta pubblica. Nessuno schema di risposta d'errore è però approvato: `status: "error"` con `category` richiederebbe una categoria non approvata per IPC (malformato, versione non supportata, operazione sconosciuta, autenticazione, duplicato, replay, cancellazione, interruzione). Restano OPEN: lo schema d'errore e il comportamento del trasporto dopo un rifiuto interno (chiusura, silenzio o altro).

**Limiti di sicurezza.** Operazioni solo informative (S1); nessun trasporto reale (S2); nessuna sessione autenticata (S3); nessuna protezione dal replay: la presenza di `request_id` non prova unicità né resistenza al replay (S4); nessuna mutazione F008 (S5); nessun enrollment fidato (S6); nessun `PublicationReceipt` (S7); nessuna readiness (S8); nessuna autorità di broker (S9); nessuna qualificazione nativa (S10); P4-D3 e P4-D5 OPEN (S11–S12); C3 globale incompleta (S13). Produzione BLOCKED.

**Stop conditions verificate.** Nessuna operazione richiede stato fidato; nessuna risposta implica readiness dopo la sostituzione di `service_status`; nessuno schema richiede autenticazione; nessuna categoria è inventata; nessun campo di estensione è necessario. L'unico punto non risolto è la risposta d'errore (contract gap sopra).

**Stato dei termini.** PROPOSED: schemi, `handler_status`, validazione. CONDITIONALLY APPROVED: nomi delle operazioni (IPC-D5), versione (IPC-D1), limite di 65536 byte (IPC-D3). IMPLEMENTED: nessuno. NATIVE QUALIFIED: nessuno. PRODUCTION ENABLED: nessuno.

### Contratto CLI Alpha sperimentale v1.32 (fase 2B-P5-L2-D1): `index` dry-run iniziale

**Stato e ambito.** Registrazione documentale di direzioni per un'integrazione CLI sperimentale Alpha del solo dry-run iniziale. Non è implementazione CLI, qualificazione nativa, readiness, pubblicazione o autorizzazione di produzione. L'indicizzazione di produzione e la CLI completa restano DEFERRED (§2 *Fuori scope*; F038 §12.1). Il dettaglio di interfaccia è in F038 §13.

| ID | Stato | Contenuto |
|---|---|---|
| CLI-D1 | CONDITIONALLY APPROVED DIRECTION | Superficie candidata `monthasdevmind index REPOSITORY --dry-run --json`, con `REPOSITORY` default come in `scan` (F038 D-CLI-6). Nessuna indicizzazione implicita. Il comando si identifica come Alpha sperimentale nell'help e nel campo `label`. Nessuna mutazione, pubblicazione o readiness. |
| CLI-D2 | APPROVED ALPHA CONSTRAINT | Solo chiamata del percorso iniziale `_plan_initial_dry_run` tramite la pipeline Alpha. Non accettati `--previous`, `--incremental`, `--publish`, `--recover`, `--enroll`, `--apply`: non sono registrati nel parser e producono errore d'uso (exit 2). La pipeline incrementale privata resta non esposta, perché il previous snapshot è caller-supplied e non verificato. |
| CLI-D3 | APPROVED REUSE DIRECTION | Policy `FileAccessPolicy(PolicyConfig(root=root))` come in `scan` (F038 §11.9, D-CLI-10); risoluzione del repository esistente (`_resolve_repository`). Nessun default nuovo, nessuna esclusione allentata, nessun override dell'identità del repository. |
| CLI-D4 | OPEN | Limiti: `IndexingLimits` richiede argomenti espliciti e non ha default (Firme V1, v1.4 Chiarimenti; §D07 "non sono default"). I massimi approvati sono tetti inclusivi, non valori operativi. Nessun valore operativo è approvato: non usare `_MAXIMA` come default. Opzioni candidate non approvate: (a) opzioni CLI obbligatorie per ogni campo, validate contro i massimi; (b) valori di composizione approvati da Hervé; (c) file di configurazione (F042, DEFERRED). Implementazione bloccata finché non decisa. |
| CLI-D5 | CONDITIONALLY APPROVED DIRECTION | Output JSON secondo le convenzioni F038 §11.7 (`sort_keys`, `ensure_ascii`, `schema_version` 1). Campi richiesti: `command`=`index`, `schema_version`=1, `label`=`ALPHA_DRY_RUN_NON_AUTHORITATIVE`, `mode`=`initial`, `dry_run`=true, più i campi del risultato Alpha (`snapshot_id`, `previous_binding`=`not_applicable`, `targets` con `path` e `operation`). Percorsi relativi POSIX validati. Vietati: percorsi assoluti, identificatori nativi di sicurezza, token interni, segreti di enrollment, `PublicationReceipt`, affermazioni di readiness o di successo di produzione. Nessun campo `complete` o `counts`. |
| CLI-D6 | APPROVED REUSE per 1, 2, 4; OPEN per il resto | Vedi sezione seguente. |
| CLI-D7 | CONDITIONALLY APPROVED DIRECTION | Integrazione `cli.py` → `_run_alpha_dry_run()` (`knowledge/indexing/_alpha_pipeline.py`). Nessuna API pubblica di indicizzazione, nessun nuovo entry point, nessuna seconda implementazione CLI. L'import privato da `cli.py` è un'eccezione sperimentale che richiede approvazione prima dell'implementazione. |
| CLI-D8 | CONDITIONALLY APPROVED DIRECTION | Solo Windows NTFS. Altre piattaforme falliscono chiuse prima di ogni osservazione della sorgente. Nessun fallback POSIX. Nessuna qualificazione nativa dichiarata. |
| CLI-D9 | APPROVED SECURITY CONSTRAINT | Nessuna mutazione F008, nessuna scrittura SQLite o nel registro durevole, nessuna iscrizione fidata, pubblicazione, `PublicationReceipt`, readiness, attivazione del broker, recovery automatico o autorità di replay. Il comando non crea la directory di stato. |
| CLI-D10 | BLOCKED | Produzione BLOCKED. P4-D3 e P4-D5 OPEN; C3 globale incompleta; IPC-D8 e IPC-D9 OPEN. Nessuna autorità di produzione è concessa. |

**Codici di uscita (CLI-D6).**

- `2` usage — APPROVED REUSE (F038 §11.5): argomenti non validi, repository non valido, opzioni non ammesse incluse quelle di CLI-D2.
- `1` internal — APPROVED REUSE (F038 §11.5): eccezione non prevista, messaggio fisso, nessun traceback.
- `4` configuration — APPROVED REUSE per `ConfigurationError` e per la categoria `configuration`. Piattaforma non supportata mappata a `4`: PROPOSED, derivazione dal mapping v1.4 (`invalid_input` → `configuration`); richiede conferma.
- Successo del dry-run con `exit 0`: PROPOSED, non approvato. Non implica readiness; richiede conferma esplicita.
- OPEN, senza mappatura: `source_denied`, `source_changed`, `policy_changed`, `limit`, `cancelled`, `timeout`, e ogni altra categoria F012 non elencata (`invalid_plan`, `incomplete`, `conflict`, `provider_failure`, `store_unavailable`, `mutation_denied`, `commit_unknown`, `not_ready`, `corrupt`, `stale`, `incompatible`). Finché non decise, l'implementazione deve fermarsi: non mappare a successo, né a `partial` (exit 7), che è riservato agli errori di scansione di F038.

Nessuna nuova categoria pubblica è introdotta. Nessuna direzione in questa sezione implementa, qualifica o abilita produzione. Le approvazioni precedenti (v1.4–v1.31) restano invariate.

### Contratto operativo Alpha CLI v1.33 (fase 2B-P5-L2-D2): profilo limiti, codici di uscita e confine privato — PROPOSED

**Stato.** PROPOSED per approvazione condizionata. Non è implementazione CLI, né modifica di `ExitCode`, `IndexingLimits`, `_MAXIMA` o codice. Non è qualificazione nativa, readiness, pubblicazione o autorizzazione di produzione. L'interfaccia operativa è in F038 v1.6 §14.

**Profilo limiti (CLI-D4 — PROPOSED).** Valori di composizione candidati per l'Alpha, non default della classe pubblica `IndexingLimits`, che richiede tutti i campi come keyword-only e senza default. Nessun override da CLI.

| Campo | Valore proposto | Massimo F012 (`_MAXIMA`) | Esito |
|---|---:|---:|---|
| `max_eligible_files` | 256 | 1.024 | entro il massimo |
| `max_visited_entries` | 2.048 | 8.192 | entro il massimo |
| `max_changed_files` | 24 | 24 | entro il massimo |
| `max_deleted_files` | 8 | 8 | entro il massimo |
| `max_mutation_targets` | 24 | 32 | entro il massimo |
| `max_source_bytes` | 16.777.216 | 64 MiB | entro il massimo |
| `max_chunks` | 1.024 | 4.096 | entro il massimo |
| `max_symbols` | 2.048 | 8.192 | entro il massimo |
| `max_chunk_utf8_bytes` | 2.097.152 | 8 MiB | entro il massimo |
| `max_embedding_inputs` | 512 | 2.048 | entro il massimo |
| `max_provider_batches` | 16 | 64 | entro il massimo |
| `max_embedding_input_bytes` | 2.097.152 | 8 MiB | entro il massimo |
| `max_embedding_coordinates` | 524.288 | 2.097.152 | entro il massimo |
| `max_verification_pages` | 64 | 256 | entro il massimo |
| `max_elapsed_seconds` | 30.0 | 60 s (limite cooperativo) | entro il massimo |

Vincolo osservato: `max_mutation_targets` = 24 con `max_changed_files` = 24 e `max_deleted_files` = 8. Il controllo `_check_budget` (`_incremental_planning.py`) limita `changed + deleted` a `max_mutation_targets`, quindi il tetto effettivo combinato è 24. È più stretto del massimo approvato (32) ed è quindi ammesso, ma va confermato. Verifica eseguita in sola lettura: tutti i valori sono entro `_MAXIMA` e `_MAX_ELAPSED_SECONDS`, e la costruzione di `IndexingLimits` con il profilo riesce.

**Codici di uscita (CLI-D6).** I codici 0–7 restano invariati (F038 §11.5). I codici 8–13 sono PROPOSED: non sono ancora in `ExitCode` e non sono approvati. I codici 3, 5, 6 e 7 non sono riutilizzati per nuovi significati.

| Codice | Nome proposto | Stato |
|---|---|---|
| 8 | `SOURCE_DENIED` | PROPOSED |
| 9 | `SOURCE_CHANGED` | PROPOSED |
| 10 | `POLICY_CHANGED` | PROPOSED |
| 11 | `LIMIT` | PROPOSED |
| 12 | `CANCELLED` | PROPOSED |
| 13 | `TIMEOUT` | PROPOSED |

**Successo (exit 0) — PROPOSED.** Significa solo che il dry-run Alpha non autoritativo è stato completato. Non significa indice pubblicato, store aggiornato, enrollment fidato, `PublicationReceipt` emesso, readiness raggiunta o indicizzazione di produzione completata. Requisiti: `label` = `ALPHA_DRY_RUN_NON_AUTHORITATIVE`, `dry_run` = true, nessun campo `complete` o di readiness.

**Mappatura dei fallimenti.**

| Categoria F012 (`_errors._FAILURES`) | Exit | `kind` proposto | Stato |
|---|---:|---|---|
| `configuration` (da `invalid_input`) | 4 | `configuration_error` | APPROVED REUSE (CLI-D6 v1.32) |
| piattaforma non supportata (da `invalid_input` in `_backend()`) | 4 | `platform_unsupported` | PROPOSED, non approvata |
| `source_denied` | 8 | `source_denied` | PROPOSED |
| `source_changed` | 9 | `source_changed` | PROPOSED |
| `policy_changed` | 10 | `policy_changed` | PROPOSED |
| `limit` (da `resource_limit`) | 11 | `resource_limit` | PROPOSED |
| `cancelled` | 12 | `cancelled` | PROPOSED |
| `timeout` | 13 | `timeout` | PROPOSED |

Errori d'uso (argomenti, repository non valido, opzioni non ammesse) restano exit 2, APPROVED REUSE.

**Categorie senza mappatura approvata.**
- Raggiungibili nell'Alpha: `incomplete` (da `coverage_missing` e `uncertain_absence`), `invalid_plan`, `stale` (da `observation_stale`), `conflict` (da `path_alias`). Il fallback a exit 1 non è approvato per queste categorie: sono errori di dominio noti, non eccezioni non previste. F038 §11.5 riserva 1 a eccezioni non previste e la riga 105 di F038 richiede la mappatura delle eccezioni di dominio. L'implementazione deve fermarsi per queste categorie. **OPEN.**
- Non raggiungibili nell'Alpha: `mutation_denied`, `provider_failure`, `store_unavailable`, `commit_unknown`, `not_ready`, `corrupt`, `incompatible`. Fallback **PROPOSED** a exit 1 con `category` = `internal` e `kind` = `internal_error`. Per `store_unavailable` e `provider_failure` il requisito F038 di stati distinti per le indisponibilità (riga 110) è in conflitto con il fallback: **OPEN**.
- Regole comuni alle categorie non mappate: nessun successo, nessun `partial` (7), nessun traceback, nessun messaggio grezzo, nessun percorso, nessun fallback di esecuzione, nessun retry.

**Envelope di errore.** Forma di F038 §11.7: `{"command": "index", "error": {"category": ..., "kind": ..., "reason_code": null}, "schema_version": 1}`. I nomi di categoria F012 sono riusati come stringhe al confine CLI; non sono nuove categorie di `IndexingError`. I nuovi `kind` (`source_denied`, `source_changed`, `policy_changed`, `resource_limit`, `cancelled`, `timeout`, `platform_unsupported`) non collidono con il vocabolario F038 esistente. Vicinanza semantica tra `policy_changed` (10) e `policy_fingerprint_mismatch` (5): kind distinti, da confermare. I messaggi umani sono fissi e non includono percorsi, SID, messaggi nativi, diagnostica SQLite o segreti.

**Confine privato (CLI-D7 — PROPOSED).** Unica eccezione: `cli.py` → `knowledge.indexing._alpha_pipeline._run_alpha_dry_run()`, solo per il dry-run iniziale sperimentale. `IndexingLimits` e `IndexingError` si importano dal pacchetto pubblico `knowledge.indexing`. L'eccezione non autorizza altri import privati, come `_plan_initial_dry_run`, `_plan_incremental`, `_evidence`, `_job`, `_manifest_*`, `_registry_transitions`, `_ipc_contract` o `_lifecycle`. Nessun `--previous`, nessun broker, nessuna readiness, nessun nuovo entry point, nessuna seconda implementazione CLI.

**Piattaforma (CLI-D8 — PROPOSED).** Solo Windows NTFS. Le altre piattaforme falliscono chiuse prima dell'osservazione della sorgente, con exit 4 e `platform_unsupported`. Nessun fallback POSIX. Nessuna qualificazione nativa è dichiarata.

**Invarianti di sicurezza.** S1–S16 della richiesta restano in vigore: nessuna mutazione F008, nessuna scrittura SQLite o nel registro durevole, nessuna iscrizione fidata, pubblicazione, `PublicationReceipt`, readiness, attivazione del broker, recovery automatico o autorità di replay, nessun default pubblico di `IndexingLimits`, nessuna indicizzazione di produzione. P4-D3 e P4-D5 restano OPEN; C3 globale resta incompleta; IPC-D8 e IPC-D9 restano OPEN. Produzione BLOCKED.

**Stato dei contratti.**
- PROPOSED: profilo limiti, codici 8–13, fallback per categorie non mappate, kind nuovi, `platform_unsupported`.
- APPROVED REUSE: exit 0–7 invariati, exit 1, 2 e 4 secondo F038 e v1.32.
- IMPLEMENTED: nessuno dei punti sopra. HOST TESTED: nessuno. NATIVE QUALIFIED: no. PRODUCTION ENABLED: no.

**Decisioni non risolte.**
1. Approvazione del profilo CLI-D4.
2. Approvazione dei codici 8–13 e del loro inserimento in `ExitCode`. Il test `test_exit_code_values_match_f038_contract` andrà aggiornato solo con approvazione.
3. Mappatura delle categorie raggiungibili non elencate (`incomplete`, `invalid_plan`, `stale`, `conflict`).
4. Conferma del fallback exit 1 per le categorie non raggiungibili, e soluzione del conflitto per `store_unavailable` e `provider_failure`.
5. Tetto combinato di `changed + deleted` rispetto a `max_mutation_targets`.
6. Successo con exit 0 e vicinanza di `policy_changed` con `policy_fingerprint_mismatch`.

### Decisioni finali del contratto Alpha CLI v1.34 (fase 2B-P5-L2-D3A): CONDITIONALLY APPROVED FOR ALPHA

**Stato.** CONDITIONALLY APPROVED FOR ALPHA per il solo dry-run iniziale sperimentale e non autoritativo. Non è implementazione: `ExitCode`, `cli.py`, `IndexingLimits`, `_MAXIMA` e i test restano invariati. Non autorizza produzione, qualificazione nativa, readiness, pubblicazione, `PublicationReceipt` o enrollment fidato. Il comando e l'interfaccia sono in F038 v1.7 §15; il contratto precedente (v1.33) resta invariato come storia.

**Limiti Alpha (CLI-D4).** Profilo privato di composizione, non default pubblici di `IndexingLimits` e senza override da CLI:

| Campo | Valore | Massimo F012 |
|---|---:|---:|
| `max_eligible_files` | 256 | 1.024 |
| `max_visited_entries` | 2.048 | 8.192 |
| `max_changed_files` | 24 | 24 |
| `max_deleted_files` | 8 | 8 |
| `max_mutation_targets` | 24 | 32 |
| `max_source_bytes` | 16.777.216 | 64 MiB |
| `max_chunks` | 1.024 | 4.096 |
| `max_symbols` | 2.048 | 8.192 |
| `max_chunk_utf8_bytes` | 2.097.152 | 8 MiB |
| `max_embedding_inputs` | 512 | 2.048 |
| `max_provider_batches` | 16 | 64 |
| `max_embedding_input_bytes` | 2.097.152 | 8 MiB |
| `max_embedding_coordinates` | 524.288 | 2.097.152 |
| `max_verification_pages` | 64 | 256 |
| `max_elapsed_seconds` | 30.0 | 60 s |

**Budget dei target iniziali.** Il dry-run iniziale richiede al massimo 24 target eleggibili: il budget è `min(max_changed_files, max_mutation_targets)` = 24 (`_initial_planning.py`, `_evidence.py` `_collect_evidence`, controllo `resource_limit`). Se servono più di 24 target, il comando fallisce chiuso con `limit` (exit 11): nessun piano parziale, nessun troncamento silenzioso, nessuna pubblicazione. Il budget esistente non viene modificato.

**Codici di uscita (CLI-D6).** 0–7 invariati (F038 §11.5). Codici aggiunti, CONDITIONALLY APPROVED FOR ALPHA e non ancora in `ExitCode`:

| Codice | Nome | Uso |
|---|---|---|
| 8 | `SOURCE_DENIED` | diniego definitivo di una sorgente |
| 9 | `SOURCE_CHANGED` | sorgente modificata durante l'osservazione |
| 10 | `POLICY_CHANGED` | policy modificata durante il piano |
| 11 | `LIMIT` | budget superato |
| 12 | `CANCELLED` | annullamento riconosciuto (riservato, non raggiungibile dal CLI v1) |
| 13 | `TIMEOUT` | tempo massimo superato |
| 14 | `PLANNING_FAILURE` | prova o piano incompleto o incoerente (gruppo sotto) |

Nessun codice 15–17. I codici 3, 5, 6 e 7 non sono riutilizzati.

**Mappatura completa delle categorie F012 (18 categorie).**

| Categoria F012 | Exit | `category` envelope | `kind` |
|---|---:|---|---|
| `configuration` | 4 | `configuration` | `configuration_error` |
| piattaforma non Windows (pre-controllo CLI) | 4 | `configuration` | `platform_unsupported` |
| `source_denied` | 8 | `source_denied` | `source_denied` |
| `source_changed` | 9 | `source_changed` | `source_changed` |
| `policy_changed` | 10 | `policy_changed` | `policy_changed` |
| `limit` | 11 | `limit` | `resource_limit` |
| `cancelled` | 12 | `cancelled` | `cancelled` |
| `timeout` | 13 | `timeout` | `timeout` |
| `incomplete` | 14 | `planning_failure` | `incomplete` |
| `invalid_plan` | 14 | `planning_failure` | `invalid_plan` |
| `stale` | 14 | `planning_failure` | `stale` |
| `conflict` | 14 | `planning_failure` | `conflict` |
| `mutation_denied`, `provider_failure`, `store_unavailable`, `commit_unknown`, `not_ready`, `corrupt`, `incompatible` | 1 | `internal` | `internal_error` (contenimento, vedi sotto) |

La tabella copre tutte le 18 categorie di `_errors._FAILURES`. Ogni categoria futura richiede una nuova mappatura approvata prima dell'implementazione.

**Gruppo PLANNING_FAILURE (exit 14).** Le quattro categorie mantengono la categoria F012 specifica nel campo `kind`, uguale al nome F012. Non sono mappate a INTERNAL né a PARTIAL (7). Sono errori terminali: nessun risultato di successo, nessun piano parziale, nessun retry.

**Categorie inattese (contenimento).** Le sette categorie `mutation_denied`, `provider_failure`, `store_unavailable`, `commit_unknown`, `not_ready`, `corrupt` e `incompatible` non sono attese dal percorso iniziale approvato. Se una di esse raggiunge il confine del CLI: fallimento chiuso con exit 1, `internal_error` fisso e privo di dettagli, nessuna categoria originale né eccezione esposta, nessun retry, nessun risultato. Questo è solo un contenimento del percorso inatteso. Non è una mappatura di queste categorie a INTERNAL e non afferma che il fallimento originale sia semanticamente interno. I percorsi futuri che possono legittimamente produrle richiedono mappature separate.

**Successo (exit 0).** Significa che il dry-run iniziale sperimentale e non autoritativo è completato. Requisiti: `label` = `ALPHA_DRY_RUN_NON_AUTHORITATIVE`, `dry_run` = true. Non è ammesso alcun campo `complete`, di readiness o di pubblicazione. Non significa indice pubblicato, store aggiornato, enrollment fidato, `PublicationReceipt` emesso, readiness raggiunta o indicizzazione di produzione completata.

**Confine privato (CLI-D7).** Consentito solo `cli.py` → `knowledge.indexing._alpha_pipeline` → `_run_alpha_dry_run()`. `IndexingLimits` e `IndexingError` si importano dal pacchetto pubblico `knowledge.indexing`. Nessun altro import privato indicizzazione, nessun `previous`, nessun CLI incrementale, nessuna modifica dell'API pubblica di indicizzazione.

**Piattaforma.** Solo Windows NTFS. Su altre piattaforme il CLI fallisce chiuso prima dell'osservazione della sorgente con exit 4 e `platform_unsupported`. Nessun fallback POSIX. Il controllo interno di `_backend()` non basta da solo, perché produce `configuration_error` senza distinguere la causa: il pre-controllo del CLI è necessario. Un fallimento di binding nativo su Windows (`unavailable`) resta `incomplete` e quindi exit 14.

**Envelope di errore.** Forma F038 §11.7 con `command` = `index` e `schema_version` = 1. Messaggi fissi; nessun percorso nativo, SID, messaggio nativo, diagnostica SQLite, traceback o segreto.

**Invarianti di sicurezza.** Nessuna mutazione F008, nessuna scrittura SQLite o nel registro durevole, nessuna iscrizione fidata, pubblicazione, `PublicationReceipt`, readiness, attivazione del broker, recovery automatico o autorità di replay. P4-D3 e P4-D5 restano OPEN; C3 globale resta incompleta; IPC-D8 e IPC-D9 restano OPEN. Produzione BLOCKED.

**Stato di implementazione.** CONDITIONALLY APPROVED FOR ALPHA: profilo, budget, codici 8–14, mappatura, contenimento, successo, confine privato e piattaforma. IMPLEMENTED: no. HOST TESTED: no per questa interfaccia. NATIVE QUALIFIED: no. PRODUCTION ENABLED: no.

### Modello di installazione e identità Windows V1 v1.35 (fase 2B-P6-L2-D1): CONDITIONALLY APPROVED

**Stato.** Registrazione documentale di direzioni condizionate per il futuro broker Windows. Non è implementazione, provisioning, installazione, creazione di account o gruppi, creazione o avvio di servizi e pipe, modifica di ACL, qualificazione nativa, readiness, `PublicationReceipt` o autorizzazione di produzione. Windows non applica oggi questo modello: IMPLEMENTED = no. Nessuna decisione storica è riscritta.

| ID | Area | Stato | Contenuto |
|---|---|---|---|
| W1 | Modello di installazione | CONDITIONALLY APPROVED DIRECTION | Un servizio broker per macchina; un utente interattivo autorizzato per installazione; installazione a livello di macchina; setup guidato; nessuna configurazione manuale di SID, DACL o servizio. Multi-utente: OPEN per versioni future. |
| W2 | Principal del broker | CONDITIONALLY APPROVED DIRECTION | Servizio Windows dedicato, principal distinto dai client, non amministratore, privilegio minimo, nessun LocalSystem di default, nessun token interattivo condiviso, nessuna autorità diretta di mutazione dei client. Candidato `NT SERVICE\<nome-servizio>`. Nome del servizio: OPEN. SID del servizio: OPEN fino al provisioning. Allineamento TokenOwner/TokenUser: REQUIRES NATIVE QUALIFICATION. |
| W3 | Identità del client | CONDITIONALLY APPROVED DIRECTION | Un utente interattivo autorizzato. L'installer lega l'identità tramite un meccanismo Windows verificato. Non fidarsi di SID o username forniti dal chiamante, del solo PID, di localhost o di identificatori di sessione non autenticati. Gruppo client: OPEN. Gestione dell'appartenenza: OPEN. Sostituzione e revoca: OPEN. |
| W4 | Boundary IPC | SECURITY CONSTRAINT | Named pipe futura con DACL esplicita, identità del chiamante verificata, appartenenza approvata, nessun accesso anonimo, nessun Everyone, nessun grant implicito di amministratore, nessuna operazione di mutazione finché l'autorizzazione non è qualificata. Nome, namespace e DACL della pipe: OPEN. Verifica del SID del chiamante: REQUIRES NATIVE QUALIFICATION. IPC-D8 e IPC-D9 restano OPEN. |
| W5 | Installer | CONDITIONALLY APPROVED DIRECTION | Richiede approvazione amministrativa solo quando necessaria; provisiona il servizio dedicato; configura l'identità del servizio e i controlli di accesso approvati; lega l'identità del client; valida i prerequisiti di sicurezza; fallisce chiuso con setup incompleto. Nessuna escalation automatica; nessun indebolimento silenzioso delle ACL. Tecnologia dell'installer: OPEN. Implementazione: NOT IMPLEMENTED. |
| W6 | Ciclo di vita del servizio | REQUIRES CONTRACT DECISION | Requisiti vincolanti: nessuna mutazione durante setup incompleto; nessuna sessione fidata prima della verifica dell'identità; gate rilasciato su uscita controllata; recovery secondo B7; nessuna adozione automatica non sicura; nessuna accettazione implicita di rollback. Installazione, avvio, arresto, riavvio, recovery, upgrade e sostituzione dell'utente autorizzato: requisiti da approvare, senza valori approvati. Configurazione SCM esatta: OPEN. |
| W7 | Disinstallazione | REQUIRES CONTRACT DECISION | L'uninstaller distingue: binari del servizio, registrazione del servizio, identità del broker, appartenenza dei client, stato protetto del repository, manifest, record del registro ed evidenze di recovery. Non elimina automaticamente stato protetto; non elimina file sconosciuti; non indebolisce le ACL per semplificare la rimozione. Conservazione dei dati e rimozione sicura: OPEN. |

**Compatibilità con le decisioni esistenti.** Nessun conflitto rilevato con B1–B9, P4-D1–P4-D6, O1–O7, IPC-D1–IPC-D9, F008 o F038. Il modello è coerente con B1 (principal dedicato, nessun LocalSystem di default), B4 (verifica del SID del chiamante; PID non è autenticazione), B7 (recovery) e con la regola di un solo broker attivo (sezione OS vs applicazione). Lo stato di L3-A01 (APPROVED) e di B1 (CONDITIONALLY APPROVED) coesistono già nel documento; questa registrazione non li riscrive.

**Test di custodia esistenti.** I test di custodia del servizio (`support_service_custody.py`, `test_incremental_indexing_service_custody.py`) verificano il comportamento del token predefinito su fixture disposable. Non verificano installazione, principal del broker o identità client, quindi non sono prova dei punti W1–W7.

**Dipendenze.** W3 (gruppo e sostituzione) dipende da W1 (utente autorizzato) e dal provisioning, che richiede approvazione. W4 (pipe) dipende da W2 (nome del servizio e SID) e da W3. W5 (installer) dipende da W2, W3 e dalla tecnologia OPEN. W6 e W7 dipendono da W5, da B7, da P4-D5 (rollback, OPEN) e da O2 (registro durevole). Nessuna di queste dipendenze è risolta implicitamente.

**Contratti aperti invariati.** P4-D3 OPEN; P4-D5 OPEN; C3 globale incompleta; IPC-D8 OPEN; IPC-D9 OPEN; N1–N15 NOT NATIVE QUALIFIED; N7 replay non qualificato; multi-utente OPEN; gruppo client OPEN; gestione dei gruppi OPEN; nome del servizio e SID OPEN; nome, namespace e DACL della pipe OPEN; tecnologia dell'installer OPEN; configurazione SCM OPEN; disinstallazione e conservazione dei dati OPEN.

**Stato.** CONDITIONALLY APPROVED: W1–W5, come direzioni. REQUIRES CONTRACT DECISION: W6 e W7. NOT IMPLEMENTED: installer, servizio, pipe, principal, gruppi, ACL. HOST TESTED: nessuna prova per questo modello. NATIVE QUALIFIED: no. PRODUCTION ENABLED: no. Produzione BLOCKED.

### Vincoli di sicurezza del ciclo di vita e della disinstallazione Windows V1 v1.36 (fase 2B-P6-L2-D2A): CONDITIONALLY APPROVED

**Stato.** CONDITIONALLY APPROVED come vincoli di sicurezza. Non approva contratti eseguibili di installazione, avvio SCM, arresto, disinstallazione, aggiornamento, rollback o sostituzione dell'utente. Non è implementazione, provisioning, creazione di servizi, account, gruppi, pipe o ACL, né readiness o autorizzazione di produzione. Non riscrive decisioni storiche (W1–W7 di v1.35, B1–B9, P2-L05/L06, P4-D1–P4-D6, O1–O7, IPC-D1–IPC-D9 restano invariati).

**Vincoli di sicurezza (CONDITIONALLY APPROVED).**

| ID | Vincolo | Riferimenti |
|---|---|---|
| W6-S1 | Avvio fail-closed: il servizio non muta né apre sessioni finché identità del token, ownership e inventario confermato non sono verificati. | W6; B1; O1; P2-L05 |
| W6-S2 | Nessuna readiness prima della verifica completa di identità, ownership, inventario, intenti pendenti e stato di recovery. | W6; B7; P4-D6 |
| W6-S3 | Il riavvio invalida sessioni, handoff e `PublicationReceipt`; nessuna ricostruzione dalla cache del chiamante. | B7; P4-D1; IPC-D6 |
| W6-S4 | Nessuna adozione automatica di stato sconosciuto, intenti o artefatti temporanei; un esito incerto resta ignoto fino a riconciliazione autorizzata. | P2-L05; P2-L06; O6 |
| W6-S5 | Nessuna accettazione implicita di rollback: un ripristino dello stato non è accettato senza ancora indipendente. | P4-D5 (OPEN); O4 (OPEN) |
| W6-S6 | Rilascio controllato del gate (revoca delle capacità prima del rilascio, rilascio dello stesso range e handle); nessuno steal, break forzato o rimozione del file di gate. | B6; L3 (rilascio in finally) |
| W7-S1 | Stato protetto, manifest, registro durevole ed evidenze di recovery sono preservati per default. | W7; O2; B7 |
| W7-S2 | La rimozione richiede identità verificata, stato del servizio verificato (fermato, gate non detenuto, nessun broker attivo) e autorizzazione esplicita. Nessun indebolimento delle ACL per semplificare la rimozione. | W7; B3 |

**Classificazione della disinstallazione (vincolo, non procedura eseguibile).**

| Oggetto | Classificazione | Condizione |
|---|---|---|
| Registrazione del servizio | REMOVE ONLY AFTER VERIFICATION | Identità e stato verificati (W7-S2). |
| Binari del servizio | REMOVE ONLY AFTER VERIFICATION | Identità verificata; nessun file sconosciuto nel perimetro. |
| Identità del broker (principal) | REQUIRES EXPLICIT DECISION; default PRESERVE | Decisione esplicita dell'utente. |
| Autorizzazione dei client | REQUIRES EXPLICIT DECISION; default PRESERVE | Decisione esplicita dell'utente. |
| Configurazione della pipe | OPEN | Nome, namespace e DACL non approvati. |
| Stato protetto del repository | PRESERVE | W7-S1. |
| Registro durevole | PRESERVE | W7-S1; O2. |
| Manifest | PRESERVE | W7-S1. |
| Evidenze di recovery | PRESERVE | W7-S1; B7. |
| File sconosciuti | NEVER DELETE AUTOMATICALLY | Qualsiasi file non identificato. |
| Evidenze di audit di sicurezza | OPEN | Nessun contratto di audit approvato. |

**Contratti aperti (non approvati da questa registrazione).** Contratti eseguibili W6 e W7; nome del servizio e SID; configurazione SCM; gruppo client e gestione dell'appartenenza; nome, namespace e DACL della pipe; aggiornamento e migrazione dello store; sostituzione dell'utente autorizzato; conservazione dei dati e rimozione sicura; audit. Restano OPEN anche P4-D3 (radice fisica), P4-D5 (replay e rollback), C3 globale (incompleta), IPC-D8, IPC-D9 e N1–N15 (non qualificati nativamente).

**Dipendenze.** I contratti eseguibili dipendono dal nome del servizio e dal SID del principal, dalla configurazione SCM, dal gruppo client, dalla DACL della pipe, dal registro durevole (O2), dal recovery (B7), dal rollback (P4-D5, O4), dalla continuità della radice (P4-D3, O5) e dalla qualificazione nativa (N1–N15). Nessuno di questi viene approvato implicitamente.

**Invarianti di sicurezza.** Nessuna creazione di servizi, account, gruppi, pipe o ACL; nessuna mutazione F008; nessuna scrittura SQLite; nessun trusted enrollment; nessun `PublicationReceipt`; nessuna readiness; nessuna attivazione di produzione. Nessuna modifica a F005, F008 o a F038.

**Stato.** CONDITIONALLY APPROVED: W6-S1–S6, W7-S1–S2 e la classificazione sopra. IMPLEMENTED: no. HOST TESTED: nessuna prova specifica per questi vincoli (i test di crash esistenti su fixture disposable non coprono servizio o disinstallazione). NATIVE QUALIFIED: no. PRODUCTION ENABLED: no. Produzione BLOCKED.

### Decisione di trasporto IPC Windows V1 v1.37 (fase 2B-P6-L4-D1): PROPOSED FOR CONDITIONAL APPROVAL

**Stato e ambito.** Decisione architetturale proposta per il solo trasporto IPC del futuro broker Windows V1: un broker per macchina, un utente interattivo autorizzato per installazione, solo comunicazione locale, nessuna ammissione di client remoti, nessuna autorità di produzione. Non è implementazione IPC, né creazione di pipe, endpoint, account, gruppi, ACL, servizi o token. Le decisioni storiche non sono riscritte. P4-D3 e P4-D5 restano OPEN; C3 globale resta incompleta; N1–N15 NOT NATIVE QUALIFIED; produzione BLOCKED.

**Compatibilità con i contratti approvati.** B4 (named pipe come candidato preferito, CONDITIONALLY APPROVED DIRECTION), IPC-D9 (trasporto futuro preferito: named pipe Windows autenticata) e W4 (named pipe futura con DACL esplicita) sono coerenti con IPC-T1. La sezione v1.17 "Principal e confine del servizio" propone `ncalrpc` come candidato con stato OPEN e non approvato; nessun contratto approvato dipende da `ncalrpc`. Pertanto la sostituzione per Windows V1 non entra in conflitto con decisioni approvate e non richiede di riscrivere il testo storico. Nessun conflitto di sicurezza materiale è aperto per la direzione named pipe; restano aperti i parametri elencati in IPC-T8.

**Confronto (sola lettura, nessuna pretesa di autenticazione automatica per nessuno dei due trasporti).**

| Criterio | Named pipe Windows (IPC-T1) | `ncalrpc` (v1.17, IPC-T2) |
|---|---|---|
| Solo locale | Candidato: rifiuto di client remoti da qualificare con le opzioni di creazione del pipe | Candidato: endpoint locale; esclusione del remoto da qualificare |
| Verifica identità del peer | Candidato: SID da contesto di sicurezza autenticato del peer; da qualificare (N6) | Candidato: autenticazione RPC verificata in entrambe le direzioni; pacchetto e bootstrap OPEN |
| Controllo di accesso dell'endpoint | DACL esplicita del pipe; trustee esatti OPEN | ACL dell'endpoint; trustee esatti OPEN |
| Separazione del principal del servizio | Richiesta da B1; nessun LocalSystem per default | Richiesta da B1; invariata |
| Autorizzazione del client | Gruppo client approvato OPEN; verifica per operazione | Stessa richiesta; nessun gruppo approvato |
| Ciclo di vita della sessione | IPC-D6 e IPC-D9 OPEN | Non definito; OPEN |
| Replay | N7 NOT NATIVE QUALIFIED; IPC-D7 vieta garanzie implicite | Non definito; OPEN |
| Occupazione dell'endpoint (squatting) | Rischio da qualificare; mitigazione con istanza esclusiva, mai adozione di pipe sconosciuto (IPC-T5) | Rischio da qualificare; nessuna evidenza in repository |
| Complessità di distribuzione | Più semplice; uso dell'API di pipe di Windows | Più complessa: runtime RPC, bootstrap della fiducia e pacchetto di autenticazione OPEN |
| Qualificazione nativa | Obbligatoria (N6, N7, DACL, istanza) | Obbligatoria e più ampia (pacchetto di autenticazione, bootstrap, limiti del trasporto) |

**IPC-T1 — Direzione di trasporto (PROPOSED FOR CONDITIONAL APPROVAL).** Candidato: named pipe Windows locale. Ambito: solo Windows V1; un broker per macchina; un utente interattivo autorizzato; solo comunicazione locale; nessuna ammissione di client remoti; nessuna autorità di produzione. Non è approvato come trasporto implementato: l'approvazione condizionata non autorizza né creazione, né apertura, né uso della pipe.

**IPC-T2 — Candidato storico `ncalrpc` (PROPOSED).** `ncalrpc` resta registrato come candidato storico di v1.17, non approvato e non cancellato. Per Windows V1 è sostituito da IPC-T1 solo nel momento in cui IPC-T1 riceve approvazione condizionata. Il contenuto di v1.17 non è riscritto.

**IPC-T3 — Identità del peer (SECURITY CONSTRAINT).** Il broker deve derivare l'identità del peer da un contesto di sicurezza Windows autenticato. Non fidarsi di: SID o username forniti dal chiamante; PID da solo; localhost; token di sessione non autenticati. La verifica del SID del peer richiede qualificazione nativa (N6). Questa sezione non definisce né implementa l'ispezione dei token.

**IPC-T4 — Sicurezza dell'endpoint (SECURITY CONSTRAINT).** Richiesti: descrittore di sicurezza esplicito; DACL a privilegio minimo; nessun accesso anonimo; nessun accesso Everyone; nessun grant implicito di amministratore; nessun gruppo client non approvato; nessuna ammissione di client remoti. La DACL esatta resta OPEN.

**IPC-T5 — Sicurezza dell'istanza (PROPOSED SECURITY REQUIREMENT).** Requisiti proposti: protezione della prima istanza; resistenza all'occupazione dell'endpoint; proprietà esclusiva del servizio; riavvio sicuro; nessuna adozione di un pipe sconosciuto; nessun fallback verso un altro endpoint. Nessun nome di endpoint è inventato. Il meccanismo nativo esatto resta OPEN fino a qualificazione.

**IPC-T6 — Confine di sessione (SECURITY CONSTRAINT).** Un messaggio strutturalmente valido non autentica il client. Un `request_id` non prova unicità né resistenza al replay. Un identificatore di sessione fornito dal client non è autorità. Il broker deve separare: stabilimento del trasporto; verifica dell'identità del peer; autorizzazione del client; binding di sessione; validazione strutturale del messaggio; autorizzazione dell'operazione. IPC-D6 resta un vincolo di sicurezza; IPC-D8 e IPC-D9 restano OPEN.

**IPC-T7 — Confine delle mutazioni (SECURITY CONSTRAINT).** Nessuna operazione di mutazione è abilitata finché non sono qualificati: principal del broker; verifica del peer; autorizzazione del client; ciclo di vita della sessione; protezione dal replay; custodia del registro durevole; contratti di recovery e rollback soddisfatti; continuità della radice fisica. Nessun `PublicationReceipt`, nessuna readiness, nessun enrollment fidato.

**IPC-T8 — Parametri OPEN.** Restano OPEN: nome del servizio; SID del principal del broker; nome della pipe; namespace della pipe; DACL esatta dell'endpoint; gruppo client approvato; gestione dell'appartenenza al gruppo; meccanismo di verifica del SID del peer; meccanismo nativo di prima istanza; creazione e scadenza della sessione; protezione dal replay; semantica degli errori IPC; IPC-D8; IPC-D9; N1–N15 NOT NATIVE QUALIFIED.

**Qualificazioni native richieste prima di ogni stato superiore.** N6 autenticazione del peer della named pipe; N7 rifiuto del replay IPC; N1–N2 identità del token del servizio e allineamento TokenOwner/TokenUser; N3–N4 DACL di negazione ai client e protezione a livello di file; N11 operazioni F008 sotto il principal del broker; qualificazione del meccanismo di prima istanza e dell'occupazione dell'endpoint; qualificazione del comportamento al riavvio del servizio.

### Verifica dell'identità del peer IPC Windows V1 v1.38 (fase 2B-P6-L4-D3): PROPOSED FOR CONDITIONAL APPROVAL

**Stato e ambito.** Requisiti di sicurezza proposti per la verifica dell'identità del peer del futuro broker IPC Windows V1. Non sono implementazione di API native, qualificazione nativa, creazione di pipe, endpoint, account, gruppi, ACL o servizi, né autorizzazione di produzione. Le decisioni storiche (v1.17, B4, IPC-T1–T8) non sono riscritte. N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; P4-D3, P4-D5 e C3 globale restano aperti; produzione BLOCKED.

**Compatibilità.** PEER-D1–D9 sono coerenti con B1 (principal dedicato, nessun LocalSystem), B4 (verifica del SID del chiamante; PID non è autenticazione; nessuna mutazione sotto impersonation del chiamante), W3–W4 (identità del client verificata; nessun grant implicito di amministratore), IPC-T3–T7, IPC-D6–D7 e T1 (client elevato non riceve grant impliciti). Le verifiche sui token elevati della sezione di storage non sono in conflitto: riguardano il processo broker e non l'identità del peer IPC. Nessun conflitto materiale.

**PEER-D1 — Verifica per richiesta (PROPOSED FOR CONDITIONAL APPROVAL).** Per ogni richiesta IPC l'identità Windows autenticata del peer è verificata. Non si assume che l'identità resti invariata tra richieste. Nessuna fiducia è ereditata da una connessione o da una richiesta precedente.

**PEER-D2 — Cache dell'identità (PROPOSED FOR CONDITIONAL APPROVAL).** In Windows V1 nessuna identità del peer in cache è usata come evidenza di autorizzazione. La cache di sessione resta OPEN per versioni future.

**PEER-D3 — Client elevati (PROPOSED FOR CONDITIONAL APPROVAL).** In Windows V1 i client elevati sono rifiutati. `TokenUser` da solo non basta, perché token elevato e token filtrato dello stesso utente possono condividere il SID. La verifica nativa dell'elevazione del token deve essere qualificata prima dell'uso. Nessun grant implicito di amministratore.

**PEER-D4 — Livello di impersonation (PROPOSED SECURITY REQUIREMENT).** Minimo candidato: `SecurityImpersonation`. Rifiutati: `SecurityAnonymous` e `SecurityIdentification`. Il livello non è assunto: va verificato nativamente sul token effettivo. La politica di accettazione esatta resta soggetta a qualificazione N6.

**PEER-D5 — Riversione (SECURITY CONSTRAINT).** Dopo l'ispezione dell'identità del peer, `RevertToSelf` deve riuscire e il thread non deve più detenere un token di impersonation. Nessun ulteriore lavoro del broker prima della riversione riuscita. Se la riversione fallisce: fail-closed; richiesta e sessione invalidate; thread non riutilizzabile; terminazione del worker o del processo solo tramite un meccanismo di fail-safe separatamente qualificato. La terminazione di processo non è implementata in questa fase.

**PEER-D6 — Sicurezza dei thread (SECURITY CONSTRAINT).** Un thread con impersonation residua o incerta non torna mai al pool di worker. Nessuna operazione F008 sotto l'identità impersonata del client. La pulizia dei handle di token è verificata. L'incertezza di pulizia è terminale.

**PEER-D7 — Nessun fallback di identità (SECURITY CONSTRAINT).** Non ci si affida mai a: token del processo broker; SID o username forniti dal chiamante; PID; localhost; identificatore di sessione non autenticato. L'assenza di evidenza d'identità causa rifiuto fail-closed.

**PEER-D8 — Nessuna autorità di mutazione (SECURITY CONSTRAINT).** La sola verifica del peer non autorizza mutazioni. Richiedono qualificazione separata: principal del broker; autorizzazione del client; binding di sessione; protezione dal replay; custodia del registro durevole; recovery; protezione dal rollback; continuità della root fisica. Nessun accesso F008 con mutazione, nessun enrollment fidato, nessun `PublicationReceipt`, nessuna readiness.

**PEER-D9 — Contratti OPEN.** Restano OPEN: N6 (autenticazione del peer); IPC-D8 (semantica degli errori); IPC-D9 (trasporto nativo); nome e namespace della pipe; DACL della pipe; gruppo client e relativa gestione; sicurezza della prima istanza dell'endpoint; creazione e scadenza della sessione; protezione dal replay; provisioning del principal del servizio; P4-D3; P4-D5; C3 globale; N1–N15 (NOT NATIVE QUALIFIED). Nessuna qualificazione nativa è dichiarata.

### Decisioni DACL e timeout della probe disposable N6 v1.40 (fase 2B-P6-L4-D5): CONDITIONAL, non eseguibile

**Stato e ambito.** Decisioni sulle parti del contratto di probe disposable N6 che la documentazione consultata sostiene. Non è implementazione, esecuzione, qualificazione nativa né autorizzazione di produzione. Nessuna ACL, security descriptor, pipe, token impersonato, privilegio, account, gruppo o servizio è creato o modificato. N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; P4-D3 e P4-D5 OPEN; C3 globale incompleta; produzione BLOCKED.

**Compatibilità.** Coerente con N6P-D1–D9 (v1.39), PEER-D1–D9 (v1.38), IPC-T1–T8 (v1.37), B1, B4, W3–W4 e N1–N15. Il timeout di test non entra in conflitto con i limiti di produzione o CLI (30 s e 60 s), che governano l'indicizzazione e non la probe. Nessuna decisione storica è riscritta.

**N6P-D3 — DACL disposable (OPEN per la maschera; trustee come SECURITY CONSTRAINT).**

Evidenze consultate (Microsoft Learn, *Named Pipe Security and Access Rights*):
- il descrittore predefinito concede controllo completo a LocalSystem, amministratori e creator owner, e lettura a Everyone e all'account anonimo; un descrittore esplicito è quindi obbligatorio;
- `CreateNamedPipe` richiede che il DACL consenta `FILE_CREATE_PIPE_INSTANCE` al thread chiamante quando apre un'istanza di una pipe esistente;
- `FILE_GENERIC_WRITE` include `FILE_APPEND_DATA`, che ha lo stesso valore di `FILE_CREATE_PIPE_INSTANCE`; la documentazione raccomanda i singoli diritti invece di `FILE_GENERIC_WRITE`;
- la documentazione consultata non rende obbligatorio il trustee SYSTEM.

Analisi del candidato `D:P(A;;GA;;;<SID_TEST_USER>)`:
- **Struttura, giustificata**: `P` rende il DACL protetto dall'ereditarietà; un solo ACE per un solo SID esclude Everyone, Anonymous Logon, Authenticated Users e Builtin Administrators come concessioni implicite.
- **Maschera, non giustificata come definitiva**: `GA` (generic all) si mappa su tutti i diritti del file, inclusi `WRITE_DAC`, `WRITE_OWNER` e `DELETE` per lo stesso utente. Non è il minimo necessario per connettere, leggere, scrivere e creare un'istanza. Un modello più stretto (diritti singoli, incluso `FILE_CREATE_PIPE_INSTANCE`) richiede maschere numeriche e non è verificabile senza prova nativa; non è approvato.
- **Stesso utente elevato**: un token elevato o filtrato dello stesso utente condivide il SID e supera il DACL. Il DACL non esclude gli elevati; questo compito spetta a N6P-D5 (PEER-D3).
- **Owner**: il creator owner del descrittore non è ancora verificato come `TokenOwner` del processo di test; va registrato come NOT VERIFIED.
- **SYSTEM**: non è richiesto dalla documentazione consultata, ma non è verificato nativamente; non è escluso né assunto come necessario. Non è un'attenuazione: SYSTEM mantiene comunque privilegi di sistema.

Decisione: la maschera esatta resta **OPEN**. Il trustee è vincolato come SECURITY CONSTRAINT (vedi sotto). Non si crea né si applica alcun descrittore.

**Vincoli del trustee (SECURITY CONSTRAINT).**
- Il SID del trustee è letto dal token del processo di test stesso, tramite la lettura di `TokenUser` del processo (non impersonazione). Non è mai fornito da un argomento, da un file, da variabili d'ambiente o da un altro processo.
- Il processo figlio ricava il proprio SID indipendentemente e lo confronta con quello del padre; mismatch = fail-closed.
- Il SID è rifiutato se è un SID noto ad ampia concessione: Everyone (S-1-1-0), Anonymous Logon (S-1-5-7), Authenticated Users (S-1-5-11), Builtin Administrators (S-1-5-32-544), o simili.
- Il SID non è un'identità autenticata del peer: è il trustee della pipe disposable. La verifica del peer resta N6P-D5.

**N6P-D7 — Timeout del probe (CONDITIONALLY APPROVED DIRECTION, solo test).**
- Valore: 20 secondi di tempo di parete massimo per l'intero esperimento disposable, misurato dal processo padre.
- Precedente: `_PROCESS_TIMEOUT = 20` (`src/monthasdevmind/tests/test_incremental_indexing_manifest_persistence.py:43`), usato per processi di test disposable e importato dal test del gate (`test_incremental_indexing_broker_gate.py`).
- Non è un timeout di broker di produzione, né una scadenza di sessione IPC, né un timeout di recovery, né una scadenza di autorizzazione. I timeout di produzione o CLI (30 s/60 s) non sono usati.
- Allo scadere: il padre termina il figlio disposable e registra un fallimento fail-closed; non riporta successo.

**Cleanup e isolamento del processo (SECURITY CONSTRAINT).**
- `multiprocessing` con contesto `spawn`, come nei test esistenti.
- Il padre traccia il figlio, applica il timeout con `join`, poi termina i figli disposable se necessario. La terminazione è consentita solo per processi di test disposable creati dal padre; non richiede privilegi.
- Chiusura esplicita di ogni handle; nessuna pipe persistente; nessun worker orfano.
- Se un figlio non può essere terminato o la pulizia non è verificata: fail-closed; nessun successo riportato; l'incertezza di cleanup è terminale.
- Nessun accesso a stato di produzione; nessun aumento automatico di privilegi; nessuna modifica dei permessi Windows.

**Endpoint (N6P-D2, N6P-D4).**
- Nome generato a runtime con suffisso casuale crittografico e prefisso di test esplicito (PROPOSED); nessun nome di produzione.
- `PIPE_REJECT_REMOTE_CLIENTS` è un flag documentato, ma la sua efficacia è NATIVE QUALIFICATION e richiede un host remoto (REQUIRES REMOTE HOST).
- Successo di `FILE_FLAG_FIRST_PIPE_INSTANCE` non prova proprietà fidata dell'endpoint: la creazione della prima istanza dimostra soltanto che la pipe non esisteva. La resistenza allo squatting è NON QUALIFICATA e resta OPEN. Il nome casuale riduce la probabilità di pre-creazione, senza qualificarla.
- Nessun endpoint di ricaduta; nessun nuovo tentativo con sicurezza più debole.

**Impersonation (PEER-D5, N6P-D5).** Nessun fallback al token del broker o del processo; nessuna autenticazione basata su PID; nessuna fiducia nel SID fornito dal chiamante; nessun bypass di elevazione; nessun riuso del worker dopo incertezza di cleanup. `SeImpersonatePrivilege` è assente sul host corrente: non si assume né successo né fallimento dell'impersonation per questo motivo; il comportamento è NOT VERIFIED. Non si eleva il processo.

**Matrice dei casi N6P-D8 (classificazione).**

| Caso | Ambiente richiesto | Comportamento fail-closed atteso | Evidenza nativa richiesta | Eseguibile su questo host | Contributo |
|---|---|---|---|---|---|
| A. Client same-user non elevato | utente di test, non elevato | rifiuto se DACL, SID o livello non corrispondono | connessione e ispezione del token | sì, dopo chiusura di N6P-D3 | solo host test |
| B. Endpoint già occupato | due processi dello stesso utente | fallimento della prima istanza; nessun fallback | `FILE_FLAG_FIRST_PIPE_INSTANCE` | sì, dopo N6P-D3 | solo host test (squatting OPEN) |
| C. Disconnessione del client | client che esce durante la validazione | invalidazione; nessun successo | chiusura della connessione | sì, dopo N6P-D3 | solo host test |
| D. Impersonation non disponibile | `SeImpersonatePrivilege` assente | fallimento chiuso; nessun fallback | risultato di `ImpersonateNamedPipeClient` | osservazione: NOT VERIFIED | solo host test |
| E. Livello insufficiente | client con `SECURITY_SQOS_PRESENT` a identificazione/anonimo | rifiuto; nessuna autorità | livello effettivo del token | sì (stesso utente), NOT VERIFIED | N6 se verificato |
| F. Token del thread mancante | nessun token impersonato | `ERROR_NO_TOKEN` accettato come stato pulito | verifica di `ERROR_NO_TOKEN` | sì, solo come controllo | solo host test |
| G. Token residuo | thread con token non revocato | non simulare; uscita fail-closed | non forzabile pulitamente | NOT VERIFIED; non simulare | nessuno |
| H. `RevertToSelf` fallito | errore di riversione | fail-closed; worker terminato; nessun riuso | non forzabile pulitamente | NOT VERIFIED; non simulare | nessuno |
| I. SID del client errato | secondo account non amministrativo | rifiuto del DACL/SID | account aggiuntivo | REQUIRES ADDITIONAL IDENTITY | N6 |
| J. Client elevato | stesso utente con token elevato | rifiuto (PEER-D3) | sessione elevata | REQUIRES ELEVATED ENVIRONMENT | N6 |
| K. Client remoto | host remoto | rifiuto da `PIPE_REJECT_REMOTE_CLIENTS` | rete e host remoto | REQUIRES REMOTE HOST | N6 |
| L. Timeout e cleanup | processo figlio bloccato | fallimento chiuso dopo 20 s; cleanup verificato | misura del padre; terminazione e join | sì, dopo N6P-D3 | solo host test (cleanup) |

Nessun caso è dichiarato superato. Nessun esito nativo è simulato.

**Stati di decisione.**
- **N6P-D3**: OPEN (maschera e descrittore esatto); vincoli del trustee SECURITY CONSTRAINT.
- **N6P-D7**: CONDITIONALLY APPROVED DIRECTION (test-only, 20 s).
- **N6P-D2, N6P-D4, N6P-D5, N6P-D6, N6P-D8, N6P-D9**: PROPOSED o SECURITY CONSTRAINT come in v1.39; nessun passaggio di stato.
- Nessuno stato è elevato a IMPLEMENTED, HOST TESTED, NATIVE QUALIFIED o PRODUCTION ENABLED.

**Contratti OPEN residui.** N6P-D3 (maschera e descrittore esatto, owner, eventuale SYSTEM); prima istanza nativa e resistenza allo squatting; `SeImpersonatePrivilege` e impersonation sul host; classe esatta di `TokenImpersonationLevel`; politica del livello (PEER-D4); rifiuto degli elevati (PEER-D3); fail-safe di terminazione del worker per `RevertToSelf` fallito (PEER-D5); N6; IPC-D8; IPC-D9; nome e namespace della pipe di produzione; gruppo client; sessione; replay; principal; P4-D3; P4-D5; C3 globale; N1–N15.

### Contratto di sicurezza della probe disposable N6 v1.39 (fase 2B-P6-L4-D4): PROPOSED, contratto non eseguibile

**Stato e ambito.** Definisce i limiti di sicurezza di un esperimento disposable di identità del peer su named pipe Windows. Non è implementazione, esecuzione, qualificazione nativa né autorizzazione di produzione. Nessuna pipe, token, ACL, privilegio, account o gruppo è creato o modificato. N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; P4-D3 e P4-D5 OPEN; C3 globale incompleta; produzione BLOCKED.

**Compatibilità.** Coerente con PEER-D1–D9 (v1.38), IPC-T1–T8 (v1.37), B1, B4, W3–W4 e N1–N15. Nessuna riscrittura della storia.

**N6P-D1 — Perimetro dell'esperimento (PROPOSED FOR CONDITIONAL APPROVAL).** Un processo server disposable e un processo client disposable, stesso utente di test autorizzato, entrambi non elevati, solo host Windows locale. Nessun servizio persistente, nessun account o gruppo aggiuntivo. Nessun accesso a F008, store SQLite, registro durevole, manifest di produzione, enrollment, recovery o pubblicazione. L'esperimento non concede alcuna autorità.

**N6P-D2 — Nome dell'endpoint (PROPOSED).** Nome di test generato a runtime, con suffisso casuale crittograficamente sicuro e prefisso di test esplicito. Nessun nome di servizio di produzione, nessun endpoint prevedibile o fisso, nessun endpoint di ricaduta, nessuna configurazione persistente. Nessun nome di produzione è inventato.

**N6P-D3 — DACL disposable (REQUIRES SECURITY CONTRACT VALIDATION, OPEN).** Politica candidata: consentire solo il SID dell'utente di test autenticato. Non concedere a Everyone, Anonymous Logon, Authenticated Users o Builtin Administrators. Riferimenti Microsoft Learn: il descrittore predefinito di una named pipe concede controllo completo a LocalSystem, agli amministratori e al creator owner, e lettura a Everyone e all'account anonimo; quindi un descrittore esplicito è obbligatorio. `CreateNamedPipe` richiede che il DACL consenta `FILE_CREATE_PIPE_INSTANCE` al thread chiamante. La documentazione consultata non rende obbligatorio il trustee SYSTEM; non è verificato nativamente e non è assunto. Modello candidato non approvato: `D:P(A;;GA;;;<SID utente test>)`, con SID letto a design-time. Il modello non è approvato perché: il SID runtime non è ancora fissato; la sua applicazione e la verifica del diniego ad altri account non sono qualificate; e un token elevato dello stesso utente passa il DACL, quindi il rifiuto degli elevati resta compito di N6P-D5 (PEER-D3). Nessun DACL è creato o applicato.

**N6P-D4 — Prima istanza (PROPOSED SECURITY REQUIREMENT).** `FILE_FLAG_FIRST_PIPE_INSTANCE`: il primo tentativo deve essere esclusivo; fallimento se l'endpoint esiste già; nessuna adozione di una pipe sconosciuta; nessun fallback di endpoint; nessun nuovo tentativo con sicurezza più debole. Limite documentato: la prima istanza non impedisce che un attaccante crei la pipe prima del server. La resistenza allo squatting resta NON QUALIFICATA e OPEN.

**N6P-D5 — Ispezione del token del peer (PROPOSED).** Sequenza candidata: (1) connessione locale del client; (2) `ImpersonateNamedPipeClient`; (3) `OpenThreadToken` con `TOKEN_QUERY`; (4) lettura di `TokenUser`; (5) lettura di `TokenElevation`; (6) lettura di `TokenImpersonationLevel`; (7) validazione del livello effettivo, con minimo candidato `SecurityImpersonation` (PEER-D4) e rifiuto di `SecurityAnonymous` e `SecurityIdentification`; (8) chiusura del handle del token; (9) `RevertToSelf`; (10) verifica di `ERROR_NO_TOKEN`. Non si assume che l'impersonation funzioni senza `SeImpersonatePrivilege`: il host corrente non concede tale privilegio, quindi questo punto è NOT VERIFIED. `TokenUser` da solo non autorizza nulla (PEER-D7). Nessuna chiamata nativa è implementata.

**N6P-D6 — Pulizia (SECURITY CONSTRAINT).** Ogni impersonation riuscita è seguita da una riversione verificata. Nessun riuso del thread con token residuo. Se `RevertToSelf` fallisce: fail-closed; nessun ulteriore lavoro del broker; worker non riutilizzato; terminazione del worker solo con un meccanismo fail-safe separatamente revisionato, non implementato. Tutti i handle chiusi. L'incertezza di pulizia è terminale.

**N6P-D7 — Isolamento del processo (PROPOSED; timeout OPEN).** Uso di `multiprocessing` con contesto `spawn`. Richiesti: timeout limitato; cleanup controllato dal padre; nessun worker orfano; nessun handle di pipe persistente; nessuno stato di produzione condiviso; nessuna escalation automatica di privilegi. Timeout: nessun valore approvato. Il harness di test esistente usa `_PROCESS_TIMEOUT = 20` s (`test_incremental_indexing_manifest_persistence.py:43`) per processi disposable; questo valore è un precedente di test, non un'approvazione, e resta OPEN per N6P-D7.

**N6P-D8 — Matrice dei casi (PROPOSED).**

| Caso | Classificazione |
|---|---|
| Client same-user non elevato | TESTABLE ON CURRENT HOST (dopo chiusura di N6P-D3; SeImpersonatePrivilege da verificare) |
| Endpoint già occupato | TESTABLE ON CURRENT HOST (due processi dello stesso utente) |
| Disconnessione del client | TESTABLE ON CURRENT HOST |
| Impersonation fallita | TESTABLE ON CURRENT HOST (solo se causata senza simulare successo; NOT VERIFIED) |
| Livello di impersonation insufficiente | REQUIRES ADDITIONAL IDENTITY (client con `SECURITY_SQOS_PRESENT` a livello inferiore; stesso utente, da verificare) |
| Token del thread mancante | TESTABLE ON CURRENT HOST (verifica di `ERROR_NO_TOKEN` dopo riversione) |
| Fallimento di `RevertToSelf` | NOT VERIFIED (non forzabile senza simulare; non simulare) |
| Token residuo nel thread | TESTABLE ON CURRENT HOST (solo verifica di `ERROR_NO_TOKEN`) |
| SID del client errato | REQUIRES ADDITIONAL IDENTITY (secondo account non amministrativo) |
| Client elevato | REQUIRES ELEVATED ENVIRONMENT (stesso utente con token elevato) |
| Client remoto | REQUIRES REMOTE HOST |
| Timeout e cleanup | TESTABLE ON CURRENT HOST (dopo chiusura di N6P-D7) |

Nessun caso è dichiarato superato in questa fase. Nessun requisito è indebolito per far passare l'host corrente.

**N6P-D9 — Confine di qualificazione (SECURITY CONSTRAINT).** Tre livelli distinti e non equivalenti:
- A. Probe disposable HOST TESTED: esito di un esperimento same-user non elevato. Non qualifica N6.
- B. N6 NATIVE QUALIFIED: richiede tutti i casi negativi, incluso SID errato, elevato e remoto; evidenza di DACL, prima istanza e riversione; e un ambiente controllato.
- C. Broker di produzione autenticato: richiede principal, sessione, autorizzazione, registro durevole, recovery, rollback e continuità della root (PEER-D8).
Il successo di A non qualifica B né C.

**Contratti OPEN.** N6P-D3 (DACL); N6P-D7 (timeout); prima istanza nativa e resistenza allo squatting; SeImpersonatePrivilege e impersonation sul host; classe esatta `TokenImpersonationLevel`; politica del livello (PEER-D4); rifiuto degli elevati (PEER-D3); fail-safe di terminazione (PEER-D5); N6; IPC-D8; IPC-D9; nome e namespace della pipe di produzione; gruppo client; sessione; replay; principal; P4-D3; P4-D5; C3 globale; N1–N15.

### Maschere di accesso minime della probe disposable N6 v1.41 (fase 2B-P6-L4-D7): PROPOSED FOR DISPOSABLE TEST ONLY

**Stato e ambito.** Registra le maschere di accesso minime candidate per la probe disposable N6 su named pipe Windows. Non approva il descrittore di sicurezza, non autorizza l'esecuzione della probe e non è qualificazione nativa. Nessuna pipe, ACL, token impersonato, privilegio, account, gruppo o servizio è creato o modificato. N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; P4-D3 e P4-D5 OPEN; C3 globale incompleta; produzione BLOCKED.

**Compatibilità.** Nessun conflitto materiale con N6P-D1–D9 (v1.39), N6P-D3/D7 (v1.40, N6P-D3 resta OPEN), PEER-D1–D9 (v1.38), IPC-T1–T8 (v1.37), B1, B4, W3–W4 e N1–N15. La v1.40 descriveva `GA` come candidato più ampio del necessario; questa sezione lo sostituisce come candidato di test, senza riscrivere la storia. Le maschere sono confrontate con le fonti Microsoft (*File Access Rights Constants*, *ACCESS_MASK*, *Named Pipe Security and Access Rights*, *CreateNamedPipe*) e non sono inventate.

**Costanti verificate (Winnt.h).**

| Costante | Valore | Fonte |
|---|---|---|
| `FILE_READ_DATA` | 0x00000001 | File Access Rights Constants |
| `FILE_WRITE_DATA` | 0x00000002 | File Access Rights Constants |
| `FILE_APPEND_DATA` = `FILE_CREATE_PIPE_INSTANCE` | 0x00000004 | File Access Rights Constants; Named Pipe Security |
| `SYNCHRONIZE` | 0x00100000 | ACCESS_MASK |

**D7.1 — Maschera ACE del server (PROPOSED FOR DISPOSABLE TEST ONLY).** `0x00100007` = `FILE_READ_DATA` | `FILE_WRITE_DATA` | `FILE_CREATE_PIPE_INSTANCE` | `SYNCHRONIZE`. Non include `GENERIC_ALL`, `WRITE_DAC`, `WRITE_OWNER`, `DELETE`, `READ_CONTROL`, `FILE_READ_EA`, `FILE_WRITE_EA`, `FILE_READ_ATTRIBUTES`, `FILE_WRITE_ATTRIBUTES`. Il server non richiede modifica del DACL né dell'owner, per cui `WRITE_DAC`, `WRITE_OWNER` e `ACCESS_SYSTEM_SECURITY` non vanno indicati nella modalità di apertura. Non è una maschera verificata nativamente né approvata per produzione.

**D7.2 — Maschera di richiesta del client (PROPOSED).** `0x00100003` = `FILE_READ_DATA` | `FILE_WRITE_DATA` | `SYNCHRONIZE`. Il client richiede diritti specifici, non `GENERIC_READ`, `GENERIC_WRITE` o `GENERIC_ALL`: `GENERIC_WRITE` include `FILE_APPEND_DATA`, cioè `FILE_CREATE_PIPE_INSTANCE`, oltre a `READ_CONTROL` e attributi, e sarebbe rifiutato dall'ACE minimo. Il client non richiede `FILE_CREATE_PIPE_INSTANCE`. La richiesta è un sottoinsieme dell'ACE (`0x00100003` ⊂ `0x00100007`). Il requisito di `SYNCHRONIZE` per l'I/O sincrono resta NOT VERIFIED; è incluso per coerenza con il mapping generico, non come prova.

**D7.3 — Limitazione dello stesso utente (SECURITY LIMITATION).** Server e client condividono il SID di test: un solo ACE non distingue i due processi. L'ACE include `FILE_CREATE_PIPE_INSTANCE`, quindi un altro processo con lo stesso SID può richiedere quel diritto e creare istanze ulteriori della stessa pipe. Il DACL non autentica il proprietario dell'endpoint e non dimostra isolamento di processo. Il limite è accettato solo per il probe disposable; non si introduce un altro principal e non si indebolisce il DACL. Le conclusioni di produzione restano OPEN.

**D7.4 — Test di collisione della prima istanza (PROPOSED TEST CONTRACT).** `FILE_FLAG_FIRST_PIPE_INSTANCE` è richiesto per il secondo tentativo. Per separare il rifiuto DACL dal rifiuto del flag, si usano controlli che differiscono per un solo fattore, con lo stesso nome di pipe e lo stesso SID:
- C1, controllo positivo: ACE con `FILE_CREATE_PIPE_INSTANCE`, senza flag sul secondo tentativo. Atteso: successo della seconda istanza. Dimostra che il DACL consente la creazione.
- C2, rifiuto dal flag: ACE con `FILE_CREATE_PIPE_INSTANCE`, flag presente. Atteso: fallimento. Confrontato con C1, la sola differenza è il flag: il fallimento è attribuibile al flag.
- C3, rifiuto dal DACL: ACE senza `FILE_CREATE_PIPE_INSTANCE`, senza flag. Atteso: fallimento. Attribuibile al DACL.
- Per ogni caso si registrano: la maschera richiesta; il descrittore applicato, letto con `GetSecurityInfo` in sola lettura prima del secondo tentativo; l'esito nativo e il codice di errore; la prima istanza creata con flag.
- `ERROR_ACCESS_DENIED` da solo non prova la causa: la causa è dedotta dal confronto C1/C2/C3, non dal codice.
- Nessun fallback a un altro endpoint; nessun nuovo tentativo con sicurezza più debole; nessuna adozione di una pipe sconosciuta; un successo della prima istanza non prova proprietà fidata dell'endpoint.
- Il codice di errore di C3 e l'ordine di valutazione tra DACL e flag non sono verificati: NOT VERIFIED.

**D7.5 — Confine di qualificazione (SECURITY CONSTRAINT).** Una maschera documentata non è: un DACL verificato; un peer autenticato; una pipe qualificata; una sessione IPC autorizzata; un broker di produzione. Le maschere restano PROPOSED. N6P-D3 resta OPEN.

**Decisioni OPEN residue (descrittore).** Owner esatto; `TokenOwner` versus `TokenUser`; comportamento del flag `P` su una pipe NPFS; trustee SYSTEM; necessità nativa di `SYNCHRONIZE` per I/O sincrono; qualificazione della prima istanza; resistenza allo squatting; descrittore completo (la stringa `D:P(A;;0x100007;;;<SID_TEST_USER>)` NON è approvata). Restano aperti anche `SeImpersonatePrivilege` e impersonation sul host; N6; IPC-D8; IPC-D9; P4-D3; P4-D5; C3 globale; N1–N15.

**Qualificazione nativa richiesta prima di qualunque stato superiore.** Creazione della prima istanza con DACL esplicito; connessione client con `0x00100003`; rifiuto di `GENERIC_WRITE` dal client; diniego di `WRITE_DAC`, `DELETE` e `READ_CONTROL`; collisione C1/C2/C3; pulizia degli handle; verifica del token secondo N6P-D5; `RevertToSelf` con `ERROR_NO_TOKEN`. Nessuno di questi test è eseguito.

### Contratto condizionato della Phase A dell'endpoint disposable N6 v1.42 (fase 2B-P6-L4-D9): CONDITIONAL, non eseguibile

**Stato e ambito.** Registra le condizioni di sicurezza per un esperimento disposable di verifica del descrittore dell'endpoint named pipe (Phase A). Non è implementazione, esecuzione, qualificazione nativa né autorizzazione di produzione. Nessuna pipe, ACL, token impersonato, privilegio, account, gruppo o servizio è creato o modificato. N6 NOT NATIVE QUALIFIED; N6P-D3 OPEN; IPC-D8 e IPC-D9 OPEN; P4-D3 e P4-D5 OPEN; C3 globale incompleta; produzione BLOCKED.

**Compatibilità (verificata prima della registrazione).** Nessun conflitto materiale con N6P-D1–D9 e D7.1–D7.5 (v1.39–v1.41), PEER-D1–D9 (v1.38), IPC-T1–T8 (v1.37), B1, B4, W1–W7 e N1–N15. Il timeout di 20 s coincide con N6P-D7 (v1.40). La maschera ACE e la richiesta client coincidono con D7.1–D7.2 (v1.41). La sequenza C1/C2/C3 coincide con D7.4 (v1.41). Non sono riscritti i contratti storici.

**PHASEA-D1 — Ambito (PROPOSED FOR CONDITIONAL APPROVAL).** Un solo esperimento disposable di endpoint named pipe locale, solo test. Nessun servizio di produzione, endpoint di produzione o identità di produzione. Nessuna autorità di mutazione. Nessun accesso a F008, SQLite, registro durevole, manifest di produzione o enrollment.

**PHASEA-D2 — Nome dell'endpoint (PROPOSED).** Nome di test generato a runtime con suffisso casuale crittograficamente sicuro. Nessun nome fisso di produzione, nessuna configurazione persistente, nessun endpoint di ricaduta, nessun nuovo tentativo con sicurezza più debole.

**PHASEA-D3 — Candidato DACL (PROPOSED, NOT APPROVED).** Candidato: `D:P(A;;0x100007;;;<SID_TEST_USER>)`. Il SID del trustee è letto dal `TokenUser` del processo di test stesso; mai fornito dal chiamante. Nessun Everyone, Anonymous Logon, Authenticated Users o Builtin Administrators come concessione implicita. N6P-D3 resta OPEN: il descrittore non è verificato nativamente e non è approvato. SYSTEM non è aggiunto come trustee.

**PHASEA-D4 — Owner (OPEN / TO BE OBSERVED).** Nell'esperimento iniziale non si specifica `O:`. Dopo la creazione si legge l'owner effettivo e si registrano: `TokenUser`, `TokenOwner`, owner effettivo della pipe e flag di owner predefinito (`SE_OWNER_DEFAULTED`). L'uguaglianza tra `TokenUser` e `TokenOwner` non è assunta: è stata osservata solo sul token corrente di un processo non elevato. Il token non viene modificato.

**PHASEA-D5 — Readback del descrittore (PROPOSED TEST REQUIREMENT).** Dopo la creazione il descrittore è letto con una API documentata (`GetSecurityInfo` in sola lettura). Si verifica: DACL presente; DACL non NULL; trustee esatto dell'ACE; maschera esatta; nessun ACE inatteso o ampio; owner effettivo; stato di `SE_DACL_PROTECTED`; flag predefiniti disponibili. Ogni proprietà non disponibile o ambigua è registrata come NOT VERIFIED, mai accettata in silenzio.

**PHASEA-D6 — Diritti di accesso (PROPOSED TEST REQUIREMENT).** Candidato ACE `0x00100007` (FILE_READ_DATA, FILE_WRITE_DATA, FILE_CREATE_PIPE_INSTANCE, SYNCHRONIZE); candidato richiesta client `0x00100003` (FILE_READ_DATA, FILE_WRITE_DATA, SYNCHRONIZE). Test richiesti: creazione del server; connessione del client; lettura e scrittura; rifiuto di `GENERIC_WRITE`; rifiuto di `WRITE_DAC`, `DELETE` e `READ_CONTROL`. Non si allarga alcun diritto per far passare un test. Un diritto aggiuntivo richiede un contratto separato. Il diritto `SYNCHRONIZE` per I/O sincrono resta NOT VERIFIED.

**PHASEA-D7 — Collisione (PROPOSED TEST REQUIREMENT).** C1, C2 e C3 sono eseguiti solo dopo una revisione implementativa separata. C1: ACE con `FILE_CREATE_PIPE_INSTANCE`, senza flag sul secondo tentativo, atteso successo. C2: stesso DACL e accesso, con `FILE_FLAG_FIRST_PIPE_INSTANCE` sul secondo tentativo, atteso rifiuto. C3: senza `FILE_CREATE_PIPE_INSTANCE` e senza flag, atteso rifiuto da DACL. Per ogni caso si registrano: descrittore applicato; maschere richieste; esiti nativi; codici di errore; differenze controllate. `ERROR_ACCESS_DENIED` da solo non prova la causa. Nessun fallback, nessun retry più debole, nessuna adozione di una pipe sconosciuta.

**PHASEA-D8 — Timeout e cleanup (CONDITIONALLY APPROVED FOR TEST).** Massimo 20 secondi di tempo di parete, misurati dal processo padre. Uso di `multiprocessing` con contesto `spawn`. Richiesti: ciclo di vita del figlio controllato dal padre; `join` limitato; terminazione allo scadere; nessun worker orfano; chiusura di tutti gli handle; nessuna pipe persistente; fallimento chiuso in caso di incertezza di cleanup. Nessun timeout di produzione è implicato.

**PHASEA-D9 — Nessuna impersonation (SECURITY CONSTRAINT).** La Phase A non invoca `ImpersonateNamedPipeClient`, non apre il token del thread per identità del peer e non invoca `RevertToSelf`. Nessuna autenticazione del SID del peer, nessun binding di sessione, nessuna autorizzazione. La Phase B resta separata e NON AUTORIZZATA.

**PHASEA-D10 — Qualificazione (SECURITY CONSTRAINT).** `HOST TESTED` per la Phase A non significa N6 NATIVE QUALIFIED, né broker di produzione autenticato, né produzione abilitata. N6P-D3, IPC-D8, IPC-D9, P4-D3, P4-D5 e C3 globale restano come indicato; N1–N15 restano NOT NATIVE QUALIFIED.

**Gate di esecuzione (SECURITY CONSTRAINT).** Questa registrazione autorizza solo la documentazione. Prima di qualunque esecuzione sono richiesti: (1) implementazione solo di test; (2) revisione di codice in sola lettura; (3) percorsi di cleanup verificati; (4) approvazione esplicita dell'utente per il test nativo limitato. Fino ad allora non sono autorizzati: implementazione della probe, esecuzione, creazione di pipe, applicazione di ACL, impersonation nativa, installazione di servizi o mutazione di produzione.

**Contratti OPEN residui.** N6P-D3 (descrittore esatto, owner effettivo, `P` su NPFS, SYSTEM, `SYNCHRONIZE` nativo, diritti aggiuntivi del `CreateFileW`); owner (PHASEA-D4); prima istanza nativa e squatting; collisione C1/C2/C3 non eseguita; Phase B e `SeImpersonatePrivilege`; classe `TokenImpersonationLevel`; N6; IPC-D8; IPC-D9; nome e namespace della pipe di produzione; gruppo client; sessione; replay; principal; P4-D3; P4-D5; C3 globale; N1–N15.

### Decisioni di gate per l'esecuzione nativa Phase A v1.43 (fase 2B-P6-L4-I1-B-D1): PROPOSED / SECURITY CONSTRAINT, non eseguibile

**Stato.** IMPLEMENTED: solo il harness statico `src/monthasdevmind/tests/test_incremental_indexing_pipe_phase_a.py` (commit `522cb8f`), non eseguito. HOST TESTED: NO. NATIVE QUALIFIED: NO. PRODUCTION ENABLED: NO. Questa sezione non autorizza esecuzione, pipe, ACL, servizi, account, gruppi o impersonation.

**EXEC-D1 — Allocazione del timeout (PROPOSED FOR CONDITIONAL APPROVAL, solo test).** Raffinamento di PHASEA-D8: 17 s di esecuzione normale, 3 s di riserva per terminazione e pulizia, 20 s di tempo di parete totale. Un solo deadline monotono, fissato prima della creazione del processo. Nessun budget di attesa aggiuntivo, incluso il percorso di interruzione. Nessun successo dopo timeout. Il totale di PHASEA-D8 non cambia. Pianificazione Windows e reaping non sono NATIVE QUALIFIED: NOT VERIFIED.

**EXEC-D2 — Politica di terminazione (PROPOSED SECURITY DIRECTION).** Su Windows `multiprocessing` `terminate()` usa `TerminateProcess`. Nessun `kill()` come secondo livello di escalation senza evidenza di un meccanismo indipendente. Nessuna terminazione per PID; solo handle di processo posseduti dal padre. Nessun nuovo privilegio. Un fallimento di `terminate()` è pulizia incerta (EXEC-D3).

**EXEC-D3 — Pulizia (SECURITY CONSTRAINT).** Fail-closed in caso di incertezza su: avvio del processo; liveness; terminazione; reaping; chiusura dell'handle di processo; chiusura dell'handle di pipe; pulizia del descrittore di sicurezza. Nessun successo riportato in questi casi. `KeyboardInterrupt` e `SystemExit` devono essere preservati dopo il tentativo di pulizia best-effort. La chiusura è consentita solo con uscita confermata. Un'incertezza di pulizia non viene registrata come risultato verificato. Punti OPEN da allineare: (a) un'interruzione annidata durante la pulizia viene assorbita senza segnalazione; (b) un'interruzione durante `start()` può chiudere un figlio con stato confermato non vivo, mentre l'avvio parziale ordinario non chiude mai.

**EXEC-D4 — Rischio di orfani (OPEN).** Non si dichiara alcun comportamento privo di orfani. Rischi: (a) avvio parziale prima che Python registri l'handle, non terminabile dal codice; (b) crash o terminazione forzata del padre; (c) figlio ancora vivo dopo `terminate()`; (d) nessun Job Object; (e) `daemon=True` non basta contro la terminazione forzata del padre, perché il codice standard termina i figli daemon solo alla normale uscita dell'interprete. Il rischio non è accettato implicitamente: serve una mitigazione separata (ad esempio un Job Object con chiusura che termina i processi, come contratto nativo distinto) oppure una decisione di sicurezza esplicita prima di qualunque esecuzione nativa.

**EXEC-D5 — Descrittore dell'endpoint (OPEN).** Candidato: `D:P(A;;0x100007;;;<SID_TEST_USER>)`, un solo ACE, senza SYSTEM ed Everyone. N6P-D3 resta OPEN. Owner effettivo OPEN (PHASEA-D4). Secondo Microsoft Learn ("Owner of a New Object") l'owner ha implicitamente `WRITE_DAC`: il DACL protetto non mitiga il limite same-user. Trustee SYSTEM: OPEN, NOT VERIFIED. `SYNCHRONIZE`: necessità nativa NOT VERIFIED. Readback con `READ_CONTROL` escluso dall'ACE: NOT VERIFIED, dipende dai diritti impliciti dell'owner. Limite same-user (D7.3): accettabile solo per il probe disposable se approvato; il DACL non rifiuta token elevati dello stesso SID. Nessuna approvazione per DACL di produzione.

**EXEC-D6 — Prima istanza (NOT VERIFIED).** `FILE_FLAG_FIRST_PIPE_INSTANCE` = `0x00080000`, valore del parametro open mode di `CreateNamedPipe`. `WRITE_OWNER` = `0x00080000`, diritto di accesso standard. La sovrapposizione è numerica tra parametri diversi e non stabilisce diritti effettivi concessi: non si afferma né che `WRITE_OWNER` sia presente né che sia assente. La maschera `0x100007` non contiene quel bit. Lo squatting dell'endpoint resta OPEN. Nessuna adozione di endpoint sconosciuti, nessun fallback a sicurezza più debole, flag non modificato. Il parametro `_MAX_INSTANCES = 2` del harness non è registrato in specifica: OPEN.

**EXEC-D7 — Confine Phase B (SECURITY CONSTRAINT).** La Phase A non esegue: `ImpersonateNamedPipeClient`; `OpenThreadToken` per l'identità del peer; `RevertToSelf`; autenticazione del peer; binding di sessione; autorizzazione di operazioni. Il harness verifica l'assenza di questi identificatori con `test_module_source_has_no_forbidden_identifiers_or_imports`. Phase B NON AUTORIZZATA.

**EXEC-D8 — Gate di esecuzione nativa (SECURITY CONSTRAINT).**
- G1 Test-only code revisionato: SATISFIED (revisione statica; 112 test statici).
- G2 Timeout 17/3 registrato: OPEN (registrato come EXEC-D1; approvazione condizionata non concessa).
- G3 Politica di pulizia approvata: OPEN (EXEC-D2 e EXEC-D3 non approvate; punti (a)–(b) aperti).
- G4 Rischio di orfani mitigato o accettato: OPEN (EXEC-D4).
- G5 Descrittore candidato limitato: OPEN (EXEC-D5).
- G6 Rischio di prima istanza limitato: OPEN (EXEC-D6; squatting non qualificato).
- G7 Nessuna impersonation: SATISFIED (statico; EXEC-D7).
- G8 Nessun accesso a produzione: SATISFIED (statico).
- G9 Autorizzazione esplicita dell'utente per il test nativo limitato: BLOCKED. Questa registrazione documentale non soddisfa G9 e non autorizza l'esecuzione.

### Contratto condizionato di containment Job Object per la Phase A v1.44 (fase 2B-P6-L4-I1-B-D2): PROPOSED / SECURITY CONSTRAINT, non implementato, non eseguibile

**Stato.** Nessun Job Object creato, nessun processo avviato, nessuna API nativa invocata. IMPLEMENTED: NO per il containment Job Object (solo harness Phase A statico non eseguito, `522cb8f`). HOST TESTED: NO. NATIVE QUALIFIED: NO. PRODUCTION ENABLED: NO.

**Compatibilità.** Nessun conflitto materiale con EXEC-D1–D8, PHASEA-D1–D10 o N6P-D1–D9. JOB-D2 non introduce `kill()` e non modifica EXEC-D2. EXEC-D4 resta OPEN: JOB-D registra la mitigazione proposta, senza chiuderla.

**JOB-D1 — Perimetro (PROPOSED FOR CONDITIONAL APPROVAL).** Job Object Windows disposable, solo test; un padre e un figlio disposable. Nessun servizio di produzione, principal di produzione, accesso a F008, SQLite, registro durevole o manifest di produzione. Nessuna autorità di mutazione.

**JOB-D2 — Terminazione del job (PROPOSED SECURITY REQUIREMENT).** Richiesto `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`: la chiusura dell'ultimo handle del job deve terminare i processi associati (Microsoft Learn, "Job Objects"). È un meccanismo di containment distinto da `kill()` e da EXEC-D2, da qualificare nativamente prima dell'uso. La chiusura del job non prova il reaping: serve l'attesa sull'handle del processo (JOB-D7). Il crash del padre non è dichiarato gestito in sicurezza finché non verificato.

**JOB-D3 — Containment allo spawn (SECURITY CONSTRAINT).** Il figlio non deve eseguire codice utente non contenuto. È vietata la sequenza `CreateProcess` → `AssignProcessToJobObject` → continuazione, perché il figlio può eseguire o creare discendenti non contenuti nella finestra intermedia. Lo spawn di `multiprocessing` non è race-free e non è un meccanismo di containment: `popen_spawn_win32.py` chiama `CreateProcess` con flag `0`, senza sospendere il figlio. Un meccanismo di creazione race-free va stabilito prima di qualunque esecuzione nativa.

**JOB-D4 — `PROC_THREAD_ATTRIBUTE_JOB_LIST` (PROPOSED, NOT QUALIFIED).** Candidato: `PROC_THREAD_ATTRIBUTE_JOB_LIST` con `STARTUPINFOEX`, `EXTENDED_STARTUPINFO_PRESENT` e `CreateProcessW`. Microsoft Learn documenta l'attributo come supportato da Windows 10 e Windows Server 2016 in poi, con assegnazione dei job al figlio nell'ordine della lista. L'array degli handle di job deve restare valido finché la lista di attributi non è distrutta. Non è dimostrato che il figlio sia associato al job prima di eseguire codice utente: NOT VERIFIED. L'atomicità della chiamata se il padre scompare durante `CreateProcessW`: OPEN, NOT VERIFIED. JOB_LIST non chiude G4.

**JOB-D5 — Ownership degli handle (SECURITY CONSTRAINT).** Il padre possiede l'handle del Job Object: non ereditabile, non duplicato nel figlio, non incluso in `HANDLE_LIST`, chiuso esattamente una volta, mai perso. L'handle del processo figlio è posseduto dal padre e usato per terminazione e attesa; non è mai recuperato tramite PID. L'handle del thread è chiuso secondo le regole di ownership documentate di `CreateProcess`. Se la proprietà è incerta: fail-closed.

**JOB-D6 — Nessuna adozione per PID (SECURITY CONSTRAINT).** Vietati: il PID come prova di proprietà; `OpenProcess(PID)` come recupero automatico; adozione di processi sconosciuti; sostituzione non verificata di processi. Solo gli handle restituiti dal percorso di creazione controllato stabiliscono la custodia del processo.

**JOB-D7 — Timeout (PROPOSED TEST CONSTRAINT).** Restano 17 s di esecuzione normale, 3 s di riserva di terminazione e 20 s di tempo totale di parete (EXEC-D1). Creazione del job, configurazione, creazione del processo, esecuzione, terminazione e pulizia condividono lo stesso deadline monotono. Nessun budget aggiuntivo. La chiusura del job non prova il reaping del figlio.

**JOB-D8 — Pulizia (SECURITY CONSTRAINT).** Richiesti: chiusura di tutti gli handle posseduti; nessun handle duplicato o ereditato del job; attesa limitata dell'uscita del figlio; nessun successo dopo timeout; nessun successo dopo pulizia incerta; interruzione originale preservata dopo pulizia best-effort (EXEC-D3). Un fallimento della pulizia non è prova di containment riuscito.

**JOB-D9 — Prerequisiti host (OPEN).** Restano OPEN: compatibilità con nested job; appartenenza preesistente a un job; diritti di handle richiesti fino a qualificazione; compatibilità con token non elevato (NOT VERIFIED); atomicità di `JOB_LIST`; comportamento al crash del padre durante la creazione (NOT VERIFIED). Non si assume che l'elevazione sia richiesta né sufficiente.

**JOB-D10 — Confine di qualificazione (SECURITY CONSTRAINT).** Questa documentazione non significa IMPLEMENTED, HOST TESTED, NATIVE QUALIFIED né PRODUCTION ENABLED. G4, G5 e G6 restano OPEN; G9 resta BLOCKED. N6P-D3 resta OPEN; N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; produzione BLOCKED.

### Contratto di sicurezza del trasporto di output della CLI Alpha v1.45 (fase 2B-ALPHA-D3): PROPOSED / SECURITY CONSTRAINT, non implementato

**Stato.** Registrazione documentale. Nessuna implementazione, nessuna esecuzione, nessun test. IMPLEMENTED: NO. HOST TESTED: NO. NATIVE QUALIFIED: NO. PRODUCTION ENABLED: NO.

**Compatibilità.** Nessun conflitto materiale. OUT-D1–D5 non modificano F038 §15.2, la raggiungibilità di CLI-D6 (12 resta riservato e non raggiungibile in CLI v1), le mappature 0–14, né lo schema JSON versione 1. Il percorso attuale di `main()` (`except Exception` → `_emit_error`) può emettere un secondo documento dopo un errore di trasporto: il contratto lo vieta per l'implementazione futura. Questo è un vincolo sul codice, non una modifica di un contratto storico.

**OUT-D1 — Stati di output (PROPOSED SECURITY CONSTRAINT).**
- `NOT_STARTED`: nessun tentativo di emissione su stdout dalla CLI.
- `EMITTING`: la CLI è entrata nel boundary di scrittura/flush su stdout.
- `COMPLETED`: `write` e flush esplicito sono ritornati senza errore.
- `COMPLETED` non prova che il consumatore abbia ricevuto ogni byte.

**OUT-D2 — Documento unico (PROPOSED SECURITY CONSTRAINT).** Dopo l'ingresso in `EMITTING`: nessun altro envelope JSON; nessun documento di errore appeso; nessun nuovo tentativo con garanzie più deboli; nessuna affermazione che un JSON parziale sia un documento completo valido. Il gestore d'errore deve rispettare lo stato di output.

**OUT-D3 — Errore di trasporto (PROPOSED).** Se `OSError` o un'altra `Exception` ordinaria si verifica in `EMITTING`: exit 1 (`internal`, secondo F038 §11.5); nessun secondo JSON; diagnostica fissa e privata su stderr; nessun traceback; nessun percorso assoluto del repository; nessun dettaglio nativo; nessuna affermazione di successo.

**OUT-D4 — Flush (PROPOSED).** Flush esplicito di stdout dentro il boundary di emissione. `COMPLETED` solo dopo che `write` e flush sono ritornati senza errore. Non assumere che il flush sia atomico. Se il flush fallisce, nessun altro envelope.

**OUT-D5 — Limite di atomicità (SECURITY LIMITATION).** Una singola chiamata `sys.stdout.write` non garantisce trasporto atomico. Un flush può consegnare dati parzialmente. Non si promettono: atomicità universale; consegna completa garantita; rollback dei byte; consegna exactly-once al consumatore. Il contratto garantisce solo che la CLI non emetta intenzionalmente un secondo documento JSON dopo l'ingresso in `EMITTING`.

**OUT-D6 — KeyboardInterrupt (ACCEPTED — Option A).** Decisione accettata dall'utente (fase 2B-ALPHA-D7). Per la CLI Alpha v1:
- `KeyboardInterrupt` si propaga in modo nativo. Non viene introdotto alcun mapping di eccezioni nuovo.
- `ExitCode.CANCELLED` (12) resta riservato e non raggiungibile in CLI v1; F038 §15.2 è invariato.
- Nessun secondo documento JSON viene emesso dopo un'interruzione durante l'emissione (OUT-D2).
- Il codice di uscita del processo nativo può dipendere da piattaforma e runtime. Non si promette un valore numerico specifico per Windows o POSIX.
- Un `KeyboardInterrupt` nativo può produrre un traceback Python su stderr. Tale output può contenere percorsi interni o dettagli di implementazione: la riservatezza di stderr non può essere garantita per le interruzioni native. Questo limite è accettato per Alpha e non va generalizzato a una qualificazione di produzione.
- Interruzioni ripetute possono impedire una pulizia completa. Non si rivendica sicurezza dell'interruzione oltre l'implementazione esistente.
- `SystemExit` non è convertito.

**OUT-D7 — Successo e stato COMPLETED (ACCEPTED — Option B).** Decisione accettata dall'utente (fase 2B-ALPHA-D7). Il successo di `write` e flush su stdout non costituisce, da solo, il completamento riuscito del comando. `COMPLETED` è uno stato interno di trasporto dell'output e non autorizza exit code 0. Un consumatore deve richiedere entrambe le condizioni: (a) completamento normale del processo con exit code 0; (b) un documento di output completo e parsabile che soddisfi lo schema atteso del comando. Un documento completo seguito da un exit code diverso da zero è un comando non riuscito. Non si introducono marker di completamento; lo schema JSON versione 1 non cambia.

**Limite SQLite/output (SECURITY LIMITATION, 2B-ALPHA-D7).** Per `changes`, il commit della baseline SQLite può completarsi prima dell'emissione del JSON. Un'interruzione dopo il commit e prima del completamento riuscito del processo può lasciare stato committato senza un risultato CLI riuscito. Non esiste una transazione atomica tra commit SQLite e consegna su stdout. Non si promette rollback di un commit già completato. L'implementazione SQLite non è modificata da questa revisione.

**OUT-D8 — Test puri (PROPOSED).** Con stream finti, senza indicizzazione reale, senza API native, senza mutazione del repository:
- T1 emissione JSON normale;
- T2 `write` solleva `OSError` prima di registrare byte;
- T3 `write` parziale poi `OSError`;
- T4 `flush` solleva `OSError`;
- T5 `write` completa e `flush` interrotto (esito del codice di uscita sotto OUT-D6/OUT-D7: il test asserisce solo l'assenza di un secondo documento e l'assenza di successo dichiarato);
- T6 nessun secondo JSON dopo `EMITTING`;
- T7 diagnostica fissa su stderr;
- T8 nessun traceback;
- T9 codici di uscita esistenti invariati;
- T10 `SystemExit` invariato;
- T11 nessuna mutazione del repository;
- T12 nessuna esecuzione di API native.
I test non vanno eseguiti in questa revisione.

**OUT-D9 — Confine di sicurezza (SECURITY CONSTRAINT).** Nessuna mutazione F008; nessuna scrittura SQLite o nel registro durevole; nessuna iscrizione fidata; nessun `PublicationReceipt`; nessuna readiness; nessuna attivazione del broker; nessun IPC nativo; nessuna esecuzione di Job Object. JOB-D3 invariato. G4, G5, G6 OPEN; G9 BLOCKED. N6P-D3 OPEN; N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; P4-D3 e P4-D5 OPEN; C3 globale incompleta; N1–N15 NOT NATIVE QUALIFIED; produzione BLOCKED.

**Decisioni aperte.** Nessuna per OUT-D6 e OUT-D7 (ACCEPTED in 1.46). Restano NOT VERIFIED: consegna reale del buffer; codice di uscita nativo per `KeyboardInterrupt` (non promesso); comportamento su console Windows, pipe e redirect.

### Registrazione condizionata P4 v1.24 (fase 2B-P4-L4A)

**Terminologia vincolante.** Le direzioni sotto sono **CONDITIONALLY APPROVED DIRECTION**: non sono **IMPLEMENTED**, non sono **NATIVE QUALIFIED** e non sono **PRODUCTION ENABLED**. Questi quattro stati non sono equivalenti. Nessuna direzione in questa sezione è implementata, qualificata nativamente o abilitata in produzione. Il broker di produzione resta **BLOCKED** pendente la qualificazione nativa Windows.

**P4-D1 — `PublicationReceipt` in-process (CONDITIONALLY APPROVED DIRECTION).** La ricevuta è un valore derivato, in-process e non serializzabile, con durata limitata al contesto di gate fidato. È invalidata al rilascio del gate, alla terminazione del processo, al riavvio, a un cambio di policy, a un cambio di revisione dello store, a `invalidate` e in presenza di pubblicazione pendente o ignota. Dopo un riavvio una nuova ricevuta può essere emessa solo dopo verifica indipendente dello stato di pubblicazione confermato e durevole: la fonte di fiducia è quel record, non la ricevuta. Un `RepositorySnapshot` fornito dal chiamante non stabilisce mai provenienza fidata. Emissione e verifica della ricevuta restano non implementate e non autorizzate; il backend durevole non è definito in questa sezione.

**P4-D2 — Identità canonica del repository (CONDITIONALLY APPROVED DIRECTION).** L'algoritmo F005 `compute_repository_identity()` è l'unica autorità dell'identità logica del repository per F012; F012 consuma il valore verificato di F005. L'identità presente in un manifest è una dichiarazione da verificare contro l'enrollment fidato; F012 non ricalcola l'identità con `ntpath.normcase`. Nessuna modifica dell'algoritmo F005 e nessuna migrazione dell'identità. L'identità fisica della root è separata e resta soggetta a P4-D3. Il comportamento nativo Windows della risoluzione dei percorsi resta NOT VERIFIED.

**P4-D4 — Autorità di mutazione e isolamento OS (CONDITIONALLY APPROVED DIRECTION).** La composizione fidata F012 possiede: gli handle di store abilitati alla mutazione, il `MutationAuthorizer`, l'insieme approvato dei target di mutazione, l'evidenza di grant e il contesto di gate. Ogni grant è limitato a operazione, azione, target, revisione attesa e istanza di gate. Nessun grant costituisce autorizzazione senza verifiche indipendenti della composizione. Un oggetto privato Python non è un confine di sicurezza. La produzione richiede isolamento OS qualificato in modo indipendente; se l'isolamento non può essere stabilito, mutazione, emissione di ricevute e readiness restano disabilitate. Questa sezione non modifica F008, non implementa grant e non attiva il broker.

**P4-D6 — Fail-closed (CONDITIONALLY APPROVED DIRECTION).** Ogni prerequisito di fiducia non verificabile impedisce pianificazione fidata, mutazione, emissione di ricevute e readiness. Non sono ammessi fallback best-effort, promozione silenziosa di fiducia, autorizzazione parziale o riuso di provenienza obsoleta o estranea. Si riutilizzano le categorie esistenti dove contrattualmente appropriate e non si introducono errori pubblici nuovi. Restano OPEN le mappature di: inventario fidato mancante; ricevuta scaduta; revisione obsoleta prima dell'apply; pipeline fingerprint mancante; spazio di embedding non verificato; fallimento di qualificazione nativa a runtime.

**P4-D3 — Radice fisica (REQUIRES ADDITIONAL EVIDENCE, OPEN).** Non approvato. L'identità logica del repository non prova la continuità della root fisica. Le osservazioni FileIdInfo da sole non eliminano il TOCTOU. Pinning della root e accesso relativo a handle sono requisiti candidati, non approvati. Le letture sorgente di F008 sono oggi basate su percorso e la continuità della root attraverso `apply_batch()` non è garantita. Qualificazione nativa Windows richiesta. Produzione BLOCKED.

**P4-D5 — Replay e rollback (REQUIRES ADDITIONAL EVIDENCE, OPEN).** Non approvato. Epoca e revisione dello store rilevano lo stato obsoleto solo all'interno di uno store attivo. Uno stato ripristinato o copiato può riprodurre identificatori già validi. Un'ancora indipendente contro il rollback non è ancora progettata né qualificata; il restore completo dello stato resta non risolto. Nonce e MAC non sono approvati. Registro durevole e consistenza in caso di crash restano OPEN.

### Decisioni contestuali sull'identità v1.25 (fase 2B-P4-L5-D1)

**Terminologia vincolante.** Le decisioni sotto sono **APPROVED CONTRACT DIRECTION** (direzioni contrattuali approvate, non implementate). Non sono **IMPLEMENTED**, non sono **NATIVE QUALIFIED** e non sono **PRODUCTION ENABLED**. Questi quattro stati non sono equivalenti. Nessuna di queste decisioni modifica il codice runtime, le firme pubbliche, F005, F008, E02 o i test.

**D1 — Semantica contestuale dei fallimenti di identità (APPROVED CONTRACT DIRECTION).** La categoria dipende dal contesto di fiducia stabilito indipendentemente. Regole:
- A. Argomento malformato fornito dal chiamante: `configuration` (§5 mapping, riga "Argomento o configurazione non validi").
- B. Piano con repository estraneo: `invalid_plan` (§5 mapping, riga "Piano dry-run, estraneo…").
- C. Manifest strutturalmente malformato durante la decodifica: `corrupt` (categoria `corruption` esistente, §5 mapping "corruzione accertata").
- D. Manifest strutturalmente valido senza enrollment fidato: nessuna provenienza fidata può essere dedotta. La validità strutturale non produce fiducia; la categoria dipende dal contesto di consumo (vedi F).
- E. Identità del manifest incompatibile con un enrollment fidato verificato indipendentemente: `corrupt` (§5 mapping, riga "Identità di ownership … incompatibile con il registro fidato").
- F. Enrollment fidato mancante in un contesto di readiness o di verifica dell'ownership: `not_ready` (§5 mapping, riga "ownership/esclusività non dimostrabili"; §4 D05 "Nessuna provenienza fidata"). Non si applica automaticamente a ogni contesto di pianificazione.
- G. Stato durevole contraddittorio durante il recovery: **OPEN**. Vanno distinti: corruzione confermata (`corrupt`), readiness non verificabile (`not_ready`) e quarantena di recovery (`not_ready` secondo D02). Non si sceglie tra `corrupt` e `not_ready` senza ulteriori evidenze.

Il controllo di equivalenza strutturale non assegna categorie: la categoria è responsabilità del componente che detiene il contesto di fiducia verificato.

**D2 — Claim di identità nel manifest (APPROVED CONTRACT DIRECTION).** Il manifest porta claim di identità strutturali, non evidenza di ownership fidata. La ricalcolazione basata su `ntpath.normcase` può restare temporaneamente come controllo di auto-coerenza strutturale. Non va descritta come autorità canonica dell'identità. Non stabilisce: enrollment fidato, ownership del repository, identità fisica della root, provenienza della pubblicazione, autorizzazione alla mutazione. Non si modificano il costruttore del manifest, il codec né la serializzazione; non si approva alcuna migrazione silenziosa. La futura verifica fidata confronterà il claim del manifest con un enrollment verificato indipendentemente.

**D3 — F005 come autorità canonica dell'identità (CONDITIONAL DIRECTION RECONFIRMED).** `compute_repository_identity()` di F005 resta l'unica autorità canonica dell'identità logica del repository. F012 deve consumare il valore F005 verificato. Non si introduce alcun nuovo algoritmo di identità, non si modifica F005 e non si normalizza l'identità indipendentemente. L'identità fisica della root resta separata e OPEN sotto P4-D3.

**D4 — Allineamento del binding delle evidenze (APPROVED IMPLEMENTATION DIRECTION ONLY).** Direzione futura, non approvazione di una specifica implementazione né di una garanzia di sicurezza: la raccolta delle evidenze F012 deve consumare l'identità prodotta da F005 invece di ricalcolarla con `ntpath.normcase`. Prerequisiti per una futura implementazione:
1. usare la stessa root verificata dal walker strict-source;
2. preservare la provenienza strict-source;
3. garantire identità osservate coerenti nella finestra di osservazione rilevante;
4. fallire chiusi in caso di mismatch;
5. non introdurre I/O su filesystem nel confronto puro dello snapshot;
6. non modificare F005;
7. non modificare la forma pubblica di `_Binding`;
8. non dichiarare qualificazione nativa Windows sulla base di test puri.
Questa sezione non modifica `_evidence.py`. La qualificazione nativa Windows resta NOT VERIFIED.

**D5 — Mapping esplicitamente OPEN.** Restano OPEN, senza approvazione implicita del comportamento esistente:
1. Stato durevole contraddittorio durante il recovery (D1 G).
2. Trusted previous inventory mancante al momento della pianificazione (P4-D6 #1).
3. `PublicationReceipt` scaduto (P4-D6 #2).
4. Revisione obsoleta prima dell'apply (P4-D6 #3).
5. Pipeline fingerprint mancante (P4-D6 #4).
6. Spazio di embedding non verificato (P4-D6 #5).
7. Fallimento di qualificazione nativa a runtime (P4-D6 #6).
8. Identità estranea fornita dal chiamante fuori da un contesto di pianificazione o di enrollment stabilito.
9. Categoria di fallimento del costruttore del manifest quando non esiste un contesto fidato.
P4-D3 (radice fisica) e P4-D5 (replay e rollback) restano OPEN. Il comportamento di implementazione esistente (ad esempio `invalid_plan` in `_initial_planning` o nel costruttore del manifest) non è approvato come contratto per questi casi.

Nessuna nuova categoria pubblica è introdotta da questa sezione.

### Chiarimento dei fallimenti di osservazione dell'identità v1.26 (fase 2B-P4-L5-D2)

**Terminologia vincolante.** Il mapping sotto è **APPROVED CONTRACT DIRECTION** limitatamente al confine di raccolta delle evidenze F012. Non è **IMPLEMENTED**, non è **NATIVE QUALIFIED** e non è **PRODUCTION ENABLED**. Nessun codice runtime, test, firma pubblica, F005 o F008 cambia con questa sezione.

**Ambito.** Il mapping riguarda solo il calcolo dell'identità repository F005 (`compute_repository_identity()`) eseguito durante la raccolta delle evidenze F012, dopo che la validazione strict-source è iniziata o completata. Non definisce la semantica generale degli errori di ogni consumatore di F005 e non autorizza alcun comportamento di produzione.

**Mapping approvato.**
- **A. Configurazione del chiamante provata non valida** (ad esempio argomento root provatamente non valido o configurazione provatamente non codificabile) → `configuration`. Non si deduce una configurazione errata dal solo `ConfigurationError`.
- **B. Diniego di accesso alla sorgente positivamente accertato** → `source_denied`. Si usa solo quando il diniego è accertato; non si deduce da un generico errore del filesystem.
- **C. Cambio di root o sorgente positivamente accertato** da evidenze di osservazione già esistenti (ad esempio l'identità divergente rilevata dalla verifica finale strict-source) → `source_changed`. Non si deduce una sostituzione della root dal solo `ConfigurationError`.
- **D. Fallimento di osservazione dell'identità non classificabile sotto A, B o C** → `incomplete`. Si applica quando il calcolo non può completarsi, la causa non è classificabile sotto A, B o C, e l'osservazione non può essere accettata come completa. Esempi ambigui, non sufficienti a determinare la causa: `ConfigurationError`, `OSError`, `RuntimeError`, `ValueError`. Il solo tipo di eccezione non determina la causa.

**Natura di D.** `incomplete` per D è un fallimento terminale e fail-closed. Non stabilisce che la root sia cambiata, che l'ownership sia fallita o che la configurazione del chiamante sia invalida. Non converte un'incertezza in un'asserzione positiva di identità.

**Requisiti fail-closed per ogni fallimento di identità in raccolta.**
1. Il batch di evidenze completo viene rifiutato.
2. Non viene restituita alcuna evidenza accettata.
3. Non viene emesso alcun inventario fidato.
4. Non viene emessa alcuna `PublicationReceipt`.
5. Non viene autorizzata alcuna cancellazione.
6. Non viene autorizzata alcuna pubblicazione.
7. Non viene eseguita alcuna mutazione F008.
8. Non viene emessa alcuna readiness.
9. Non si ritenta con `ntpath`.
10. Non si usa alcun algoritmo di identità di fallback.
11. Non si espongono percorsi sensibili, messaggi d'eccezione, metadati o contesto di traceback.
12. Un'incertezza non viene convertita in un'identità positiva.

Nessun batch di evidenze parziale può diventare una fonte di autorizzazione.

**Relazione con il mapping esistente.** La regola esistente "Prova di assenza non verificabile, senza diniego o variazione accertata → `incomplete`" (§5, Mapping errori v1.4) resta invariata. L'uso di `incomplete` per D è un'estensione approvata solo per questo confine di raccolta dell'identità; non reinterpreta `incomplete` per altre prove o altri consumatori.

**Stato delle decisioni OPEN (non modificati).** Restano OPEN: trusted previous inventory mancante al momento della pianificazione; `PublicationReceipt` scaduto; revisione obsoleta prima dell'apply; pipeline fingerprint mancante; spazio di embedding non verificato; fallimento di qualificazione nativa a runtime; stato durevole contraddittorio durante il recovery; identità estranea fornita dal chiamante fuori da un contesto stabilito; categoria del costruttore del manifest senza contesto fidato. P4-D3 (continuità fisica della root) e P4-D5 (replay e rollback) restano OPEN.

### Registrazione condizionata del contratto di enrollment fidato v1.27 (fase 2B-P4-L6-D1)

**Terminologia vincolante.** Le decisioni sotto hanno stati distinti e non equivalenti: **APPROVED CONTRACT DIRECTION**, **CONDITIONALLY APPROVED DIRECTION**, **REQUIRES ADDITIONAL EVIDENCE** (OPEN), **IMPLEMENTED**, **NATIVE QUALIFIED**, **PRODUCTION ENABLED**. Nessuna di queste decisioni è implementata, qualificata nativamente o abilitata in produzione. Il broker di produzione resta **BLOCKED** pendente la qualificazione nativa Windows.

**O1 — Autorità di enrollment (CONDITIONALLY APPROVED DIRECTION).** La composizione fidata F012, operante sotto un broker qualificato, possiede l'emissione e la verifica dell'enrollment fidato. Solo il broker autorizzato può creare o verificare lo stato di enrollment fidato. Un'identità, uno snapshot, un manifest o un token F008 forniti dal chiamante non bastano a stabilire l'autorità di enrollment. In produzione sono richiesti: principal OS distinto; identità del broker qualificata; custodia dello storage qualificata; controlli di accesso qualificati; input di fiducia verificati indipendentemente. Un oggetto privato Python non è un confine di sicurezza. Se queste condizioni non sono disponibili: nessun enrollment fidato, nessuna emissione di `PublicationReceipt`, nessuna autorizzazione di mutazione e nessuna readiness. Questa sezione non definisce un principal del broker e non implementa l'emissione dell'enrollment.

**O2 — Registro durevole (CONDITIONALLY APPROVED DIRECTION).** Direzione preferita: una busta protetta separata, esterna allo store F008, per enrollment e stato di pubblicazione, come indicato da P2-L03. Il registro distingue: A. identità e binding dell'enrollment; B. stato di pubblicazione confermato; C. intento di pubblicazione pendente; D. stato di quarantena e recovery. Evitare campi duplicati non necessari. L'esistenza di un file non è prova di custodia fidata. La produzione richiede persistenza atomica, durabilità, consistenza in caso di crash, ownership OS, enforcement DACL e confini di sidecar e journal ove applicabili, tutti qualificati nativamente. Non si approva alcun protocollo di scrittura specifico senza evidenza nativa. F008 non è modificato.

**O3 — Integrità del manifest (APPROVED CONTRACT DIRECTION PER V1).** La serializzazione canonica esistente e il SHA-256 senza chiave restano il controllo di integrità strutturale. Il digest rileva solo modifiche accidentali e non stabilisce: autenticità; ownership; enrollment fidato; provenienza della pubblicazione; autorità di mutazione; resistenza al rollback. Nessun MAC o firma è introdotto senza un modello separato di custodia della chiave e delle minacce. La provenienza fidata è stabilita solo dall'enrollment verificato indipendentemente e dalla custodia OS. Il codec del manifest non è modificato.

**O4 — Protezione dal rollback (REQUIRES ADDITIONAL EVIDENCE, OPEN).** Non si approva alcuna ancora di rollback. Epoca e revisione dello store rilevano la staleness solo nel contesto dello store attivo applicabile. Un database o un registro copiati o ripristinati possono riprodurre identificatori validi. Un ripristino completo dello stato non può essere dichiarato rilevabile senza un'ancora indipendente. Restano OPEN: autorità, storage, durata, resistenza al rollback, comportamento di recovery e qualificazione nativa dell'ancora. Nessun nonce, MAC o affermazione crittografica è introdotto. Produzione BLOCKED.

**O5 — Continuità della root fisica (REQUIRES ADDITIONAL EVIDENCE, OPEN).** L'identità logica del repository non prova la continuità della root fisica. FileIdInfo NTFS è una fonte candidata di identità, non una soluzione TOCTOU completa. Root pinnate e accesso relativo a handle sono requisiti candidati. Le letture sorgente F008 correnti sono basate su percorso; la continuità attraverso `apply_batch()` non è garantita. Non si approva alcuna implementazione di continuità. Qualificazione nativa Windows richiesta. Produzione BLOCKED.

**O6 — Semantica dei fallimenti (PARTIALLY APPROVED CONTRACT DIRECTION).** Restano validi i mapping contestuali già approvati in v1.25 e v1.26: configurazione provata → `configuration`; piano con repository estraneo → `invalid_plan`; corruzione strutturale confermata → `corrupt`; ownership fidata mancante nel contesto di readiness → `not_ready`; fallimento non classificato di osservazione dell'identità in raccolta delle evidenze → `incomplete`. Questi mapping non si generalizzano fuori dai contesti approvati. Restano OPEN, dove non esplicitamente approvati: enrollment mancante al momento della pianificazione; enrollment malformato; repository estraneo fuori da un piano; mismatch della root fisica; mismatch di policy durante l'enrollment; mismatch dell'epoca dello store; mismatch della revisione dello store; intento pendente; rollback del registro sospettato; recovery incompleto. Nessun nuovo errore pubblico è introdotto. Il comportamento di implementazione esistente non è approvato come contratto per questi casi.

**O7 — Auto-coerenza temporanea del manifest (APPROVED TEMPORARY COMPATIBILITY DIRECTION).** Il ricalcolo dell'identità con `ntpath.normcase` in `_ManifestBinding` può restare temporaneamente come controllo di auto-coerenza strutturale. Non è l'autorità canonica dell'identità: l'unica autorità resta F005 `compute_repository_identity()` (P4-D2). L'identità nel manifest è un claim; la verifica fidata futura deve confrontarlo con un enrollment verificato indipendentemente. Questa eccezione temporanea è esplicita rispetto al divieto di ricalcolo con `ntpath.normcase` descritto in P4-D2, che resta invariato e non è riscritto. Non è una migrazione silenziosa. Costruttore, codec, formato di serializzazione, fixture esistenti e algoritmo F005 non sono modificati.

**Preservazione.** P4-D1 (ricevuta in-process), P4-D2 (identità F005 come unica autorità), P4-D3 (OPEN), P4-D4 (autorità di mutazione composta), P4-D5 (OPEN), P4-D6 (fail-closed) e le decisioni contestuali v1.25 e v1.26 restano invariate. P3 non è modificato. Questa registrazione non introduce implementazione, qualificazione nativa, readiness, `PublicationReceipt`, autorizzazione di mutazione o autorizzazione di produzione.

### Registrazione decisioni Alpha Stable Limited v1.49 (fase 2B-ALPHA-STABLE-CONTRACT-REGISTRATION-R4-A): USER-APPROVED, scope limitato

**Stato.** Le decisioni D1, D2, D3, D4, D7, D9 e D11, approvate dall'utente nel registro R2 e nella registrazione R3, sono registrate come **USER-APPROVED** entro lo scope, le esclusioni e le condizioni qui sotto. **ALPHA STABLE LIMITED NOT DECLARED.** Questa registrazione non dichiara Alpha Stable, non chiude G9, non accetta il rischio residuo P4-D3, non qualifica il backend nativo, non autorizza test né produzione. Nessun codice, test o evidenza è modificato.

**D1 — Candidato contrattuale Alpha Stable Limited.** Approvato solo come candidato contrattuale. Interfaccia candidata stabile: `index --dry-run --json`. Il JSON di `index --dry-run --json` contiene `label` = `ALPHA_DRY_RUN_NON_AUTHORITATIVE`. L'uscita testuale `index --dry-run` (senza `--json`) resta raggiungibile ma sperimentale e dichiara in modo esplicito che il risultato è non autoritativo (avvertenza: «Dry-run Alpha sperimentale: risultato non autoritativo.»); non espone dettagli nativi e non scrive nulla. Il letterale `ALPHA_DRY_RUN_NON_AUTHORITATIVE` non è richiesto nel testo umano. Perimetro: solo `index`, solo modalità iniziale, solo dry-run, solo Windows NTFS locale. Esclusi: `--previous`, `--incremental`, `--publish`, `--recover`, `--enroll`, `--apply`; `scan`, `changes`, `chunk`; scritture persistenti; accesso SQLite o F008; broker; IPC su named pipe; produzione.

**D2 — Mappatura dei codici di uscita (F038 §15.2–§15.6).** Approvata:

- 0: dry-run iniziale non autoritativo completato.
- 4: `configuration`, incluso `platform_unsupported` (vedi D7).
- 8 `source_denied`; 9 `source_changed`; 10 `policy_changed`; 11 `limit`; 12 `cancelled` (riservato, non raggiungibile dalla CLI); 13 `timeout`; 14 `planning_failure`.
- Categorie non mappate: exit 1 `internal`, messaggio fisso, nessun dettaglio nativo.
- Nessun successo parziale: nessun `partial` (7) e nessun documento di successo dopo un errore terminale.
- Condizioni invariate: i test richiesti in R2 restano richiesti; il comportamento fail-closed è preservato.

**D3 — Import privato.** Un'unica eccezione approvata: `cli.py` → `knowledge.indexing._alpha_pipeline._run_alpha_dry_run`. Nessun altro import privato; nessun export pubblico di indicizzazione aggiunto.

**D4 — Profilo limiti Alpha (CLI-D4).** Approvato il profilo di quindici valori già registrato nella tabella «Limiti Alpha (CLI-D4)» di questa specifica (v1.34): `max_eligible_files`, `max_visited_entries`, `max_changed_files`, `max_deleted_files`, `max_mutation_targets`, `max_source_bytes`, `max_chunks`, `max_symbols`, `max_chunk_utf8_bytes`, `max_embedding_inputs`, `max_provider_batches`, `max_embedding_input_bytes`, `max_embedding_coordinates`, `max_verification_pages`, `max_elapsed_seconds`. I valori numerici non sono modificati. `max_elapsed_seconds` = 30.0 è **cooperativo**, non un timeout rigido sull'I/O nativo. Nessun override da CLI; nessun default pubblico di `IndexingLimits`; `_MAXIMA` non è usato come default.

**D7 — Piattaforma non supportata.** Su piattaforme diverse da Windows, `index` esce con codice 4, categoria `configuration`, tipo `platform_unsupported`, prima di qualunque accesso al repository. Nessun fallback POSIX.

**D9 — Confine di `changes`.** Le modifiche F038 (`changes`) e la relativa baseline SQLite restano fuori da F012 Alpha Stable Limited. Questa registrazione non altera stato o implementazione di `changes`.

**D11 — Storia delle esecuzioni native autorizzate individualmente.** Registrate per le sole esecuzioni indicate:

- E4 — `test_index_budget_over_24_targets_is_limit_without_partial_plan`: **REPORTED**, evidenza fornita dall'utente (Evidence-03); nessun record a livello di comando; commit e timestamp di esecuzione non registrati.
- E6-R7 — `test_strict_source_denial_is_terminal`: **OBSERVED** in un log di sessione mutabile e non firmato (Evidence-04); `1 passed in 0.48s`; exit 0.
- E6-R10 — `test_incremental_dry_run_classifies_modified_deleted_and_added`: **OBSERVED** nello stesso tipo di log (Evidence-04); `1 passed in 0.33s`; exit 0.

Non è dichiarata alcuna verifica indipendente o crittografica di questi record. **G9 resta BLOCCATO globalmente.** Nessuna esecuzione nativa futura è autorizzata da questa registrazione.

**Condizioni ancora aperte.** Questa registrazione non soddisfa le condizioni di R2/R3: test non nativi per D1, D2, D3, D7; test nativi per exit 9 e per l'uscita umana; test di raggiungibilità (AS-2 §7); correzioni D10 (autorizzazione documentale separata).

**Decisioni differite (non approvate).** D5 — REQUIRES ADDITIONAL TECHNICAL REVIEW. D6 — CONDITIONAL, NATIVE EVIDENCE MISSING. D8 — HOLD (P4-D3 OPEN; rischio residuo non accettato). D10 — SEPARATE DOCUMENTATION AUTHORIZATION.

**Preservazione dei gate.** G4/G5/G6 OPEN; G9 BLOCKED; N6P-D3 OPEN; IPC-D8/D9 OPEN; P4-D3/D5 OPEN; C3 globale incompleta; N1–N15 NOT NATIVE QUALIFIED; Windows Broker HOLD; Production BLOCKED.

### Registrazione decisioni Alpha Stable Limited v1.50 (fase 2B-ALPHA-STABLE-AS4-R6): USER-APPROVED, scope limitato

**Stato.** Le decisioni seguenti, approvate dall'utente nella fase AS4-R4 e registrate in questa versione, sono **USER-APPROVED** entro lo scope indicato. **ALPHA STABLE LIMITED NOT DECLARED.** Questa registrazione non soddisfa EC3 né EC5, non chiude G9, non accetta il rischio residuo P4-D3, non qualifica il backend nativo e non autorizza test né produzione. Nessun codice, test o evidenza è modificato.

**D1 — chiarimento (USER-APPROVED).** Il JSON di `index --dry-run --json` deve contenere `label` = `ALPHA_DRY_RUN_NON_AUTHORITATIVE`. L'uscita testuale di `index --dry-run` resta raggiungibile ma sperimentale e deve dichiarare in modo esplicito che il risultato è non autoritativo; è accettato il testo «Dry-run Alpha sperimentale: risultato non autoritativo.». Il letterale dell'etichetta JSON non è richiesto nel testo umano. Nessuna modifica di codice sorgente è autorizzata da questa registrazione.

**EC3 — criterio candidato (USER-APPROVED AS CANDIDATE CRITERION; NOT SATISFIED).** Test non nativi richiesti per D1, D2, D3 e D7 devono avere evidenza di esecuzione registrata che identifichi: nodi di test esatti; commit di esecuzione; ambiente; exit code; esiti dei test; provenienza; limitazioni. La batteria di 90 test passati registrata in Evidence-01 mantiene **COLLECTION MISMATCH** e non è classificata PASS retroattivamente. EC3 non è soddisfatto.

**EC5 — criterio candidato (USER-APPROVED AS CANDIDATE CRITERION; NOT SATISFIED).** Sono richieste asserzioni automatiche di raggiungibilità delle operazioni pericolose per entrambi i percorsi `index --dry-run --json` e `index --dry-run`, con copertura di: connessioni SQLite; operazioni persistenti sulla baseline; creazione della directory di stato; accesso F008; attivazione del broker; IPC su named pipe; creazione di processi; accesso di rete; mutazione del registro; recupero o replay. L'evidenza deve distinguere: (1) percorsi di runtime effettivamente testati; (2) risultati statici del grafo delle chiamate; (3) qualificazione nativa Windows. T1/T2 da soli non soddisfano EC5. EC5 non è soddisfatto.

**T2 — opzione A (USER-APPROVED).** Una sola funzione di test parametrizzata con aspettative specifiche per piattaforma; quattro casi T1/T2 complessivi. Windows: sentinel `_Windows` raggiunto una sola volta; exit 1 INTERNAL; output di errore fisso; nessuna operazione pericolosa invocata; nessuna qualificazione nativa dichiarata. Non Windows con gate di piattaforma simulato: sentinel `_Windows` non raggiunto; backend fail-closed; exit 4 `configuration_error`; nessuna qualificazione nativa dichiarata. Il controllo reale di piattaforma non supportata (`platform_unsupported`) resta coperto dal suo test esistente. Nessuna implementazione né esecuzione di test è autorizzata da questa registrazione.

**Condizioni ancora aperte.** Invariate rispetto alla registrazione v1.49 («Condizioni ancora aperte»: test non nativi per D1, D2, D3, D7; test nativi per exit 9 e per l'uscita umana; test di raggiungibilità (AS-2 §7); correzioni D10), salvo la precisazione di EC3 ed EC5 sopra. Il riferimento AS-2 §7 non è definito nel repository e resta irrisolto.

**Preservazione.** G4/G5/G6 OPEN; G9 BLOCKED; N6P-D3 OPEN; IPC-D8/D9 OPEN; P4-D3/D5 OPEN; C3 globale incompleta; N1–N15 NOT NATIVE QUALIFIED; Windows Broker HOLD; D5 e D6 non risolte; D8 HOLD; D10 differita; produzione BLOCKED.

## 6. Piano di test

### Test unitari e di integrazione obbligatori

- [ ] Bootstrap a delta F005 vuoto, repository vuoto, dry-run su stato assente senza creare file né invocare provider/store mutante, no-op e ripetizione con piano fresco.
- [ ] Aggiunta, modifica, cancellazione e batch con più file; rename ordinario, case-only e path Unicode con collisioni/NFD, inclusi rifiuti verificabili; esclusione e assenza incerta non diventano cancellazioni.
- [ ] Cambio sorgente ad ammissione e rilettura; revoca policy, symlink/reparse point e hard link dove applicabile; nessun accesso a file sensibili o egress.
- [ ] Reuse esatto e rigetto per digest, pipeline, generazione, copertura, autorità o spazio errati; provider guasto al primo/ultimo batch; niente fallback, riuso cross-repository o report parziale.
- [ ] CAS presente/assente e scrittura estranea, rollback batch, store corrotto, commit ambiguo, crash prima/dopo commit e restart senza inventario; nessun replay automatico né avanzamento F005.
- [ ] Ready-empty con documento a zero chunk, ready-populated, copertura incompleta, record extra e conteggio uguale con ID errati, scope esatto e filtrato, readiness obsoleta dopo scrittura/revoca o drift solo filesystem.
- [ ] Ogni limite al valore esatto e un'unità oltre; cancellazione a ogni confine, stima conservativa payload e nessuna mutazione su eccedenza.
- [ ] Privacy di `repr`, export, log e traceback, cause/context anche dentro `except` attivo; assenza di testo, path, digest, vettori e payload provider.
- [ ] SQLite reale con directory temporanee protette e mutazioni di test; fixture e fake controllati per guasti. Regressioni F001–F011 e Alpha CLI; Python 3.13 su Windows, Linux e macOS con skip motivati e controlli locali su case/Unicode, ACL o mode, link e sidecar. Nessuna piattaforma dichiarata verificata senza esecuzione.
- [ ] D07: ogni contatore esatto e uno oltre, combinazioni 24+8/32, visite su directory quasi tutte escluse, passaggi ripetuti e overlap, coordinate anche con reuse, chiamata/hook 64/65 e payload canonico con escaping/Base64; verificare assenza di scritture indice sul rifiuto. Timer cooperativo con lavoro o commit in volo; nessuna affermazione di preemption.
- [ ] Ownership: root/identità/policy/epoca/pipeline/spazio diversi, store arbitrario e record estranei; documento atteso a zero chunk mancante, extra con chunk osservabile e rifiuto di provenienza non dimostrabile per extra a zero chunk. Nessun test deve simulare un enumeratore documenti F008 inesistente.
- [ ] Coordinamento con processi distinti e SQLite reale: contesa non bloccante, release a crash senza rimozione lock, ordine gate/SQLite, diniego a client non mediati, invalidazione sotto gate e mutazione estranea rilevata o composizione rifiutata. Variare token per CAS presente/assente e prima/dopo verifica.
- [ ] Fault injection prima/durante provider, prima/durante SQLite, dopo commit, prima/durante emissione. Restart con intento valido pre/post, intento perso o alterato, ripresa negata e recovery autorizzato; verificare nessuna nuova pubblicazione o baseline e nessuna readiness incerta.
- [ ] F010/F011 reali: `ready_empty`, `ready_populated`, vettore mancante/spazio errato, filtro esatto, token obsoleto e modifica solo filesystem. Attestazione monouso, nessun refresh dopo stale o errore e nessun riutilizzo dopo rilascio gate/restart.

### Qualità dei test

- Usare `tmp_path`, fake e monkeypatch mirati; i test non dipendono dalla rete, dall’orologio reale o dal repository dello sviluppatore.
- Nomi dei test descrittivi in forma `test_<unit>_<scenario>_<expected>`.
- Coprire happy path, limiti, input invalidi, errori infrastrutturali e proprietà di sicurezza.
- Evitare assert generici; verificare output, side effect, reason code e stato persistito.

## 7. Criteri di accettazione e Definition of Done

### Criteri di accettazione

- [ ] Una modifica singola non reindicizza file invariati.
- [ ] Transazione F008 tutto-o-niente per il singolo batch; dopo errore lo stato è classificato senza avanzare F005, e nessuna readiness se non verificabile.
- [ ] Un'attestazione nasce solo da inventario indipendente, proiezioni esatte e token verificato; pronta-vuota distinta da copertura incompleta.
- [ ] Nessun job mutante o attestazione se isolamento, ownership, discovery a budget o prova di recovery non risultano dimostrabili. Scritture non mediate non sono trattate come cooperanti.
- [ ] Prima di abilitare produzione su una piattaforma, convalidare l'integrazione di autorità F023/F036, la persistenza locale dell'intento e il gate nativo; fino ad allora solo fixture autorizzate. Il rifiuto macOS V1 resta obbligatorio secondo l'opzione C.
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

## 8. Verifiche obbligatorie dopo l'implementazione

Eseguire dalla root del repository:

```powershell
uv run pytest -q
uv run ruff check src
uv run ruff format --check src
git status --short
git diff --check
```

Se la suite completa non è eseguibile, eseguire almeno i test mirati e dichiarare esplicitamente cosa non è stato verificato. Non scrivere “tutto passa” senza riportare i comandi eseguiti e i relativi exit code.

## 9. Prompt operativo originario (storico)

Testo v1.0 preservato per tracciabilità. Non prevale sui requisiti v1.3 e non autorizza implementazione; checkpoint, retry, best-effort e avanzamento baseline restano rinviati.

```text
Implementa la feature F012 — Incremental Indexing di MonthasDevMind.

CONTESTO
- Epic: E02 — Knowledge Engine
- Modulo primario: monthasdevmind.knowledge.indexing
- Dipendenze funzionali: F005, F007, F008, F009, F011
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
1. Aggiunti/modificati: policy, read, chunk, embed, store.
2. Eliminati: rimuovere documento, chunk, embedding e indici correlati.
3. Content hash invariato -> nessun target di mutazione anche se mtime cambia; lo skip di pubblicazione richiede le condizioni di §2 In scope (P3-M3).
4. Commit baseline F005 solo dopo successo secondo policy `all_or_nothing` o `best_effort` esplicita.
5. Idempotenza: ripetere lo stesso job non duplica record.
6. Checkpoint e retry limitati per batch grandi.
7. Dry-run non modifica store né baseline.

TEST MINIMI
- Add/modify/delete end-to-end.
- Nessun target per hash invariato; skip di pubblicazione solo con le condizioni complete di §2 In scope.
- Idempotenza.
- Rollback per errore embedding/store.
- Dry-run.
- Best-effort vs all-or-nothing.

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
| 2026-12-11 | 1.1 | Freeze architetturale, PROPOSED | D01–D07, firme proposte, readiness osservata, limiti upstream e decisioni aperte. F012 non implementata né approvata. |
| 2026-12-11 | 1.2 | Risoluzione gap architetturali, PROPOSED | Massimi job numerici, ownership esclusiva, gate locale, recovery per intenti, readiness monouso, rimozioni supportate e confini di autorizzazione. Restano approvazioni e verifiche operative. |
| 2026-12-11 | 1.3 | Registrazione approvazione architetturale, APPROVED | Hervé approva D01–D07, massimi V1 e freeze delle firme v1.2. Nessuna implementazione o verifica runtime; autorizzazione produttiva differita. |
| 2026-12-11 | 1.4 | Chiarimento 2A-C1, PROPOSED | Vocabolario dei motivi, invarianti del report e mapping degli errori. Nessuna modifica alle firme, ai budget o alle decisioni approvate; emissione fidata non disponibile in 2A. |
| 2026-12-11 | 1.5 | Registrazione approvazione 2A-C2, APPROVED | Hervé approva i chiarimenti v1.4 su limiti, job, motivi, report ed errori. Firme e massimi invariati; emissione fidata differita oltre 2A. Nessuna implementazione. |
| 2026-12-11 | 1.6 | Chiarimento accesso protetto 2B-C1, PROPOSED | Guardia sull'oggetto aperto prima del probe, visita/assenza confinate, limiti e regressioni per piattaforma. Nessuna modifica upstream o approvazione implicita; 2B resta bloccata. |
| 2026-12-11 | 1.7 | Registrazione approvazione 2B-C2, APPROVED | Hervé approva guardia pre-read, visita confinata, assenza verificata, compatibilità, limiti e test per piattaforma. Hardening non implementato né verificato; 2B resta bloccata. |
| 2026-12-11 | 1.8 | Registrazione approvazione 2B-H1B, APPROVED | Opzione C: discovery rigorosa macOS disabilitata senza fallback; regressioni legacy preservate. Windows/Linux non implementati né verificati; opzione B differita. Nessuna implementazione o verifica runtime. |
| 2026-12-11 | 1.9 | Contratto delle evidenze 2B-E1, PROPOSED | Osservazione rigorosa con metadati verificati, esiti distinti, handoff privato dell'inventario e proiezione F005. Emissione differita; nessuna implementazione o verifica runtime di questa proposta. |
| 2026-12-12 | 1.10 | Registrazione approvazione 2B-E1A, APPROVED | Hervé approva il contratto v1.9: provenienza dei metadati, categorie di evidenza, handoff fidato, riuso F005 e test obbligatori. Emissione differita, gate invariati; nessuna implementazione o verifica runtime del contratto. |
| 2026-12-12 | 1.11 | Freeze documentale 2B-P2A, PROPOSED | P2-L01–P2-L08: ownership, handoff, manifest durevole, broker, provisioning, recovery, readiness e budget. Documentati limiti di rollback e bloccanti delle riletture F008. Nessuna approvazione, implementazione o verifica runtime del lifecycle. |
| 2026-12-12 | 1.12 | Risoluzione gap 2B-P2B, PROPOSED | Conserva v1.11; specifica codec/commitment, proposta additiva rigorosa F008 soggetta ad approvazione, gate/durabilità, macchina a stati, restore e budget. Nessuna implementazione, approvazione o qualificazione nativa. |
| 2026-12-12 | 1.13 | Registrazione approvazione 2B-P2C, APPROVED | Hervé approva P2-L01–P2-L08, budget, confine rigoroso privato F008, manifest/intento e policy fail-closed per recovery e rollback. Nessuna implementazione o qualificazione nativa; autorizzazione produttiva e commit non concessi. |
| 2026-12-12 | 1.14 | Registrazione approvazione 2B-L1-C1, APPROVED | Hervé approva il formato UUID canonico privato di `pending.job_id` e la validazione stretta. Nessuna semantica di autorità, modifica pubblica o implementazione L1; generazione ed emissione fidata differite. |
| 2026-12-12 | 1.15 | Contratto storage e durabilità NTFS 2B-L2-C1, PROPOSED | Handoff privato monouso, installazione NT candidata, stati A–H e fail-closed. Osservazioni su fixture locali soltanto; barriera metadata, qualificazione deployment e persistenza produttiva ancora aperte. |
| 2026-12-12 | 1.16 | Registrazione approvazione storage 2B-L2-C2, APPROVED | Handoff privato, invalidazione, stati A–H e fail-closed approvati; protocollo NTFS ammesso alla sola qualificazione isolata. Barriera, durabilità e custodia restano aperte; nessuna implementazione L2, scrittura produttiva o autorizzazione al commit. |
| 2026-12-12 | 1.17 | Isolamento broker e gate OS 2B-L3-A, PROPOSED | Servizio a principal dedicato, custodia OS, `LockFileEx` non bloccante, esclusione dei writer e handoff v1.16, riavvio/recovery e test richiesti. Rischio replace L2-Q trattato come precondizione di deployment; nessuna approvazione, implementazione o qualificazione produttiva. |
| 2026-12-12 | 1.18 | Registrazione approvazione broker e gate 2B-L3-B, APPROVED | Hervé approva i requisiti L3-A01–L3-A08 e il candidato `LockFileEx`, non la qualificazione. Custodia ed esclusione dimostrabili, handoff v1.16, recovery e prove obbligatorie; nuovi budget aperti. Nessuna implementazione, scrittura produttiva o autorizzazione al commit. |
| 2026-12-12 | 1.19 | Proposta custodia sidecar SQLite e identità del broker 2B-L3-F, PROPOSED | Propone identità del virtual service account, contratto di custodia, confine hot-journal, opzioni SQLite e integrazione F008. Le contraddizioni C1–C3 con v1.18 sono REQUIRES APPROVAL; nessuna decisione è approvata, implementata o qualificata. |
| 2026-12-12 | 1.20 | Risoluzione proposta C1–C3 della custodia sidecar 2B-L3-F2, PROPOSED | Propone DACL di directory come confine di esclusione dei client, identità broker con TokenOwner allineato, controllo pre-open dei journal e integrazione F008 minima. Nessuna decisione approvata; la race di sostituzione del journal e il comportamento con lo stesso principal restano OPEN. |
| 2026-12-12 | 1.21 | Registrazione condizionata C1–C3 della custodia sidecar 2B-L3-G | C1 CONDITIONALLY APPROVED come candidato; C2 APPROVED DIRECTION; C3 CONDITIONALLY APPROVED come misura parziale fail-closed. Race del journal OPEN; integrazioni F008 DEFERRED / REQUIRES SEPARATE APPROVAL; requisito di file protetto di v1.18 resta in vigore; F012 non pronta per la produzione. |
| 2026-12-12 | 1.22 | Formalizzazione decisioni P3 2B-P3-R4, APPROVED come decisione documentale | P3-D1: rename solo case rifiutato in V1 come restrizione di F012 (`conflict`), E02 invariato. P3-D2: `undetermined` non eseguibile; una prova non verificabile blocca l'intero piano con `incomplete`. P3-M1–M4: confini di provenienza, policy/repository, unchanged/skip, dry-run e completezza. Nessuna firma, motivo o budget nuovo; planner P3 non committato e non accettato; nessuna implementazione, qualificazione o autorizzazione produttiva. |
| 2026-12-12 | 1.23 | Correzioni documentali P3 2B-P3-R6, APPROVED come correzione documentale | Citazione M3 corretta a §4 D03. P3-D2: diniego (`source_denied`) distinto da incertezza (`incomplete`), entrambi bloccanti. P3-D3: ambito alias su unione previous/current, collisioni non case incluse, restrizione conservativa V1. P3-D4: fonte pubblicata esclusa → `policy_changed` terminale, senza implicare cambio di fingerprint né autorizzare cancellazione. M3: `replaced` non prodotto da P3, rinviato alla composizione. Nessuna firma, decisione approvata, implementazione o qualificazione nuova; planner e F005 invariati. |
| 2026-12-12 | 1.24 | Registrazione condizionata P4 2B-P4-L4A, CONDITIONALLY APPROVED DIRECTION | P4-D1 (ricevuta in-process derivata, durata nel gate), P4-D2 (identità F005 unica autorità), P4-D4 (autorità di mutazione composta, isolamento OS obbligatorio per produzione) e P4-D6 (fail-closed) registrate come direzioni condizionate, non implementate né qualificate né abilitate. P4-D3 (radice fisica) e P4-D5 (replay/rollback) restano OPEN. Nessuna firma, implementazione, qualificazione nativa o autorità di produzione; F005, F008 e codice invariati. |
| 2026-12-13 | 1.25 | Decisioni contestuali sull'identità 2B-P4-L5-D1, APPROVED CONTRACT DIRECTION | D1: semantica contestuale dei fallimenti (configuration, invalid_plan, corrupt, not_ready secondo il contesto; recovery OPEN). D2: manifest come claim strutturale; ntpath temporaneo solo come auto-coerenza. D3: F005 autorità canonica, riconfermata. D4: binding delle evidenze da F005 come direzione futura, senza implementazione. D5: mapping OPEN esplicitati. Nessuna firma pubblica, implementazione, qualificazione nativa o autorità di produzione; codice e test invariati. |
| 2026-12-13 | 1.26 | Chiarimento dei fallimenti di osservazione dell'identità 2B-P4-L5-D2, APPROVED CONTRACT DIRECTION (solo confine di raccolta evidenze) | Il calcolo F005 fallito in raccolta mantiene `configuration`, `source_denied` o `source_changed` solo quando positivamente accertato; il fallimento non classificabile è `incomplete`, terminale e fail-closed, senza inferenza dal tipo di eccezione. Nessun batch parziale diventa fonte di autorizzazione. Nessuna firma pubblica, implementazione, qualificazione nativa o autorità di produzione; codice e test invariati; OPEN invariati. |
| 2026-12-13 | 1.27 | Registrazione condizionata del contratto di enrollment fidato 2B-P4-L6-D1 | O1–O2 CONDITIONALLY APPROVED DIRECTION; O3 APPROVED CONTRACT DIRECTION PER V1 (solo integrità strutturale); O4–O5 REQUIRES ADDITIONAL EVIDENCE (OPEN); O6 PARTIALLY APPROVED CONTRACT DIRECTION; O7 APPROVED TEMPORARY COMPATIBILITY DIRECTION (eccezione esplicita a P4-D2, testo non riscritto). Nessuna implementazione, qualificazione nativa, readiness, `PublicationReceipt` o autorizzazione di produzione; codice, test, F005, F008 e P3 invariati. |
| 2026-12-13 | 1.28 | Decisione condizionata E7-D1 2B-P4-L9-E7-D1, CONDITIONALLY APPROVED come mitigazione parziale create-only | Rifiuto pre-connessione di `-journal` preesistente nel solo percorso `create()` di F008 (D1–D10). C3 globale NON soddisfatta; `open()`, `_operation()` e concorrenza invariati; `-wal`/`-shm` invariati; nessuna categoria pubblica nuova; test richiesti documentati, non implementati. Nessuna modifica a F008, codice o test; nessuna autorizzazione a produzione, readiness o commit; P4-D3 e P4-D5 OPEN. |
| 2026-12-13 | 1.29 | Registrazione condizionata del contratto di sicurezza del broker Windows 2B-P4-L10-D1 | B1–B6 CONDITIONALLY APPROVED DIRECTION; B7 APPROVED CONTRACT DIRECTION (preserva P2-L06 e P4-D1); B8 (P4-D5) e B9 (P4-D3) OPEN. Nessun servizio, account, ACL, broker, IPC, gate o codice creato o modificato; nessuna qualificazione nativa; produzione BLOCKED; F008 e F005 invariati; nessun commit. |
| 2026-12-13 | 1.30 | Registrazione strutturale minima IPC V1 2B-P4-L11-D1 | IPC-D1, IPC-D3, IPC-D5 CONDITIONALLY APPROVED DIRECTION; IPC-D2, IPC-D4 APPROVED STRUCTURAL DIRECTION; IPC-D6, IPC-D7 APPROVED SECURITY CONSTRAINT; IPC-D8, IPC-D9 OPEN. Nessun IPC, broker, servizio, account, ACL, sessione o handler implementato; nessuna qualificazione nativa; N7 non qualificata; nessuna operazione di mutazione; produzione BLOCKED; nessun commit. |
| 2026-12-13 | 1.31 | Schemi operativi minimi IPC V1 per health e capabilities 2B-P4-L11-D2 | Richiesta: campi esatti `protocol_version`, `request_id`, `operation`, `body` = `{}`. `health`: `handler_status` = `responding` (PROPOSED; `service_status: available` non approvato per ambiguità con readiness). `capabilities`: `operations` = [`capabilities`, `health`] (lista chiusa). Risposte d'errore OPEN (IPC-D8, contract gap). Nessun IPC, handler, sessione, autenticazione, replay, categoria nuova, mutazione F008, enrollment, PublicationReceipt, readiness o produzione; IPC-D8 e IPC-D9 OPEN; N7 non qualificata; nessun commit. |
| 2026-12-13 | 1.32 | Contratto CLI Alpha sperimentale 2B-P5-L2-D1 | CLI-D1, D2, D3, D5, D7, D8 CONDITIONALLY APPROVED DIRECTION o APPROVED (secondo la tabella); CLI-D4 e CLI-D6 OPEN per le categorie non approvate; CLI-D9 APPROVED SECURITY CONSTRAINT; CLI-D10 BLOCKED. Registrato in F038 v1.5 §13. Nessuna implementazione CLI, codice, test, F005, F008, né autorità di produzione; nessun commit. |
| 2026-12-14 | 1.33 | Contratto operativo Alpha CLI 2B-P5-L2-D2 | PROPOSED per approvazione condizionata: profilo di 15 limiti entro i massimi F012 (CLI-D4), codici di uscita 8–13 e fallback per categorie non mappate (CLI-D6), confine privato CLI-D7 limitato a `_run_alpha_dry_run()`, piattaforma Windows NTFS exit 4 (CLI-D8). Exit 0–7 invariati; nessuna modifica a `ExitCode`, `IndexingLimits`, `_MAXIMA` o codice. Registrato in F038 v1.6 §14. Nessuna implementazione, qualificazione nativa, readiness o autorità di produzione; nessun commit. |
| 2026-12-14 | 1.34 | Decisioni finali Alpha CLI 2B-P5-L2-D3A | CONDITIONALLY APPROVED FOR ALPHA: profilo di 15 limiti privato (CLI-D4); budget iniziale di 24 target con `LIMIT`; codici 8–14 (CLI-D6, non in `ExitCode`); gruppo `PLANNING_FAILURE` 14 per incomplete, invalid_plan, stale, conflict; contenimento exit 1 delle sette categorie inattese; successo exit 0 non autoritativo; import privato solo di `_run_alpha_dry_run()` (CLI-D7); Windows NTFS con exit 4 `platform_unsupported`. Registrato in F038 v1.7 §15. Nessuna implementazione, modifica a `ExitCode`, `IndexingLimits`, `_MAXIMA` o codice; nessuna autorità di produzione; nessun commit. |
| 2026-12-14 | 1.35 | Modello Windows V1 di installazione e identità del broker 2B-P6-L2-D1 | W1–W5 CONDITIONALLY APPROVED DIRECTION (installazione per macchina, principal dedicato, identità client legata tramite meccanismo verificato, boundary IPC con DACL esplicita e nessuna mutazione prima della qualificazione, installer); W6 ciclo di vita e W7 disinstallazione REQUIRES CONTRACT DECISION. Nomi, SID, gruppi, pipe, tecnologia dell'installer e configurazione SCM restano OPEN. Nessuna implementazione, provisioning, account, gruppo, servizio, pipe o modifica ACL; nessuna qualificazione nativa; nessuna autorizzazione di produzione; F038 invariata; nessun commit. |
| 2026-12-14 | 1.36 | Vincoli di sicurezza del ciclo di vita e della disinstallazione Windows V1 2B-P6-L2-D2A | CONDITIONALLY APPROVED come vincoli: W6-S1–S6 (avvio fail-closed, nessuna readiness prima della verifica completa, invalidazione al riavvio, nessuna adozione automatica, nessun rollback implicito, rilascio controllato del gate) e W7-S1–S2 (preservazione per default, rimozione solo con verifica e autorizzazione esplicita); classificazione della disinstallazione con PRESERVE, REMOVE ONLY AFTER VERIFICATION e REQUIRES EXPLICIT DECISION. Contratti eseguibili W6/W7, nomi, SID, gruppi, pipe, upgrade, migrazione, sostituzione utente, conservazione dati e audit restano OPEN. Nessuna implementazione, provisioning, servizio, account, gruppo, pipe o ACL; nessuna qualificazione nativa; nessuna autorizzazione di produzione; F005, F008 e F038 invariate; nessun commit. |
| 2026-12-14 | 1.37 | Decisione di trasporto IPC Windows V1 2B-P6-L4-D1 | IPC-T1 PROPOSED FOR CONDITIONAL APPROVAL: named pipe Windows locale per V1 (un broker per macchina, un utente interattivo autorizzato, nessuna ammissione remota). IPC-T2 registra `ncalrpc` v1.17 come candidato storico non approvato, sostituito per V1 solo se IPC-T1 è approvata; testo storico non riscritto. IPC-T3–T7 SECURITY CONSTRAINT o PROPOSED SECURITY REQUIREMENT (identità del peer da contesto autenticato, endpoint con DACL esplicita, prima istanza, separazione sessione/autorizzazione, confine delle mutazioni). IPC-T8, IPC-D8, IPC-D9, N1–N15 OPEN o NOT NATIVE QUALIFIED. Nessuna implementazione, pipe, endpoint, account, gruppo, ACL, token, servizio, F008 o F038 modificati; nessuna ricevuta, readiness, enrollment fidato o autorizzazione di produzione; nessun commit. |
| 2026-12-14 | 1.38 | Verifica dell'identità del peer IPC Windows V1 2B-P6-L4-D3 | PEER-D1 (verifica per richiesta), PEER-D2 (nessuna cache come evidenza in V1), PEER-D3 (rifiuto dei client elevati in V1; verifica nativa dell'elevazione da qualificare), PEER-D4 (SecurityImpersonation minimo candidato; Anonymous e Identification rifiutati; livello verificato nativamente), PEER-D5–D6 (riversione verificata; nessun thread residuo nel pool; pulizia terminale), PEER-D7–D8 (nessun fallback d'identità; nessuna autorità di mutazione dalla sola verifica del peer) PROPOSED FOR CONDITIONAL APPROVAL o SECURITY CONSTRAINT; PEER-D9 e N6 OPEN o NOT NATIVE QUALIFIED. B4, v1.17 e IPC-T1–T8 non riscritti. Nessuna implementazione, qualificazione nativa, pipe, endpoint, account, gruppo, ACL, token, servizio, F008 o F038 modificati; nessuna ricevuta, readiness o autorizzazione di produzione; nessun commit. |
| 2026-12-14 | 1.39 | Contratto di sicurezza della probe disposable N6 2B-P6-L4-D4 | N6P-D1 (perimetro same-user non elevato; nessun accesso a produzione), N6P-D2 (nome di test a runtime), N6P-D4 (prima istanza come requisito, squatting non qualificato), N6P-D5 (sequenza di ispezione del token), N6P-D6 (riversione e pulizia terminali), N6P-D8 (matrice dei casi), N6P-D9 (confine di qualificazione) PROPOSED o SECURITY CONSTRAINT. N6P-D3 (DACL) e N6P-D7 (timeout) OPEN; il contratto non è eseguibile finché non sono chiusi. N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN. Nessuna probe implementata o eseguita, nessuna pipe, token impersonato, ACL o privilegio modificato; nessuna ricevuta, readiness o autorizzazione di produzione; F038 invariata; nessun commit. |
| 2026-12-14 | 1.40 | Decisioni DACL e timeout della probe disposable N6 2B-P6-L4-D5 | N6P-D3: trustee vincolato al SID letto dal token del processo di test (SECURITY CONSTRAINT), DACL protetto con un solo ACE, nessun SID noto ad ampia concessione; maschera esatta (candidato `GA`, più ampia del necessario) OPEN; nessun SID inventato, nessun descrittore creato. N6P-D7: timeout di 20 s di parete misurato dal padre, solo test, CONDITIONALLY APPROVED DIRECTION (precedente `_PROCESS_TIMEOUT = 20`; non è un timeout di produzione, sessione, recovery o autorizzazione). Cleanup fail-closed, nessun worker orfano, nessuna pipe persistente (SECURITY CONSTRAINT). Endpoint: prima istanza come requisito, squatting NON QUALIFICATO e OPEN. Matrice dei casi A–L classificata senza simulare esiti nativi. N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; produzione BLOCKED; F038 invariata; nessuna ACL, pipe, token impersonato o privilegio modificato; nessun commit. |
| 2026-12-14 | 1.41 | Maschere di accesso minime della probe disposable N6 2B-P6-L4-D7 | D7.1 ACE server `0x00100007` (FILE_READ_DATA, FILE_WRITE_DATA, FILE_CREATE_PIPE_INSTANCE, SYNCHRONIZE) PROPOSED FOR DISPOSABLE TEST ONLY; D7.2 richiesta client `0x00100003` (FILE_READ_DATA, FILE_WRITE_DATA, SYNCHRONIZE) PROPOSED, senza GENERIC_* e senza FILE_CREATE_PIPE_INSTANCE; D7.3 limitazione dello stesso utente (SECURITY LIMITATION, nessun isolamento di processo dichiarato); D7.4 collisione della prima istanza PROPOSED TEST CONTRACT con controlli C1/C2/C3 a singolo fattore; D7.5 confine di qualificazione. N6P-D3 resta OPEN: descrittore completo, owner, TokenOwner/TokenUser, flag P, SYSTEM, necessità nativa di SYNCHRONIZE, qualificazione della prima istanza e squatting OPEN. Costanti verificate contro Winnt.h e le pagine Microsoft consultate; nessuna maschera inventata. Nessuna pipe, ACL, token impersonato o privilegio creato/modificato; nessuna probe eseguita; N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; produzione BLOCKED; F038 invariata; nessun commit. |
| 2026-12-14 | 1.42 | Contratto condizionato della Phase A dell'endpoint disposable N6 2B-P6-L4-D9 | PHASEA-D1 (ambito di test locale, nessuna autorità di produzione) PROPOSED FOR CONDITIONAL APPROVAL; PHASEA-D8 (20 s misurati dal padre, spawn, cleanup fail-closed) CONDITIONALLY APPROVED FOR TEST; PHASEA-D2 e PHASEA-D4–D7 PROPOSED o TEST REQUIREMENT; PHASEA-D3 (`D:P(A;;0x100007;;;<SID_TEST_USER>)`) PROPOSED, NOT APPROVED; PHASEA-D4 owner OPEN/TO BE OBSERVED; PHASEA-D9 nessuna impersonation né autenticazione del peer (SECURITY CONSTRAINT); PHASEA-D10 HOST TESTED non equivale a N6 NATIVE QUALIFIED (SECURITY CONSTRAINT). Gate di esecuzione: implementazione solo test, revisione in sola lettura, cleanup verificato, approvazione esplicita dell'utente. N6P-D3 OPEN; Phase B NON AUTORIZZATA; N6 NOT NATIVE QUALIFIED; IPC-D8 e IPC-D9 OPEN; P4-D3 e P4-D5 OPEN; C3 globale incompleta; nessuna pipe, ACL, impersonation o probe eseguita; nessuna autorizzazione di produzione; F038 invariata; nessun commit. |
| 2026-12-15 | 1.43 | Decisioni di gate per l'esecuzione nativa Phase A 2B-P6-L4-I1-B-D1 | EXEC-D1 (17 s + 3 s dentro i 20 s di PHASEA-D8, solo test) PROPOSED FOR CONDITIONAL APPROVAL; EXEC-D2 PROPOSED SECURITY DIRECTION; EXEC-D3 e EXEC-D7 SECURITY CONSTRAINT; EXEC-D4 e EXEC-D5 OPEN; EXEC-D6 NOT VERIFIED; EXEC-D8: G1, G7, G8 SATISFIED (statico), G2–G6 OPEN, G9 BLOCKED. Contratti storici non riscritti; N6P-D3, PHASEA-D4, IPC-D8, IPC-D9, P4-D3, P4-D5 OPEN; C3 globale incompleta; N1–N15 NOT NATIVE QUALIFIED. Nessuna esecuzione, pipe, ACL, servizio, account, gruppo, impersonation o autorizzazione di produzione; F038 invariata; nessun commit. |
| 2026-12-15 | 1.44 | Contratto condizionato di containment Job Object per la Phase A 2B-P6-L4-I1-B-D2 | JOB-D1 PROPOSED FOR CONDITIONAL APPROVAL; JOB-D2 PROPOSED SECURITY REQUIREMENT (kill-on-close, non `kill()`); JOB-D4 PROPOSED, NOT QUALIFIED (`PROC_THREAD_ATTRIBUTE_JOB_LIST`; atomicità e crash durante la creazione NOT VERIFIED); JOB-D3, D5, D6, D8, D10 SECURITY CONSTRAINT; JOB-D7 PROPOSED TEST CONSTRAINT; JOB-D9 OPEN. G4, G5, G6 OPEN; G9 BLOCKED. Contratti storici non riscritti; EXEC-D4 OPEN; N6P-D3, PHASEA-D4, IPC-D8, IPC-D9, P4-D3, P4-D5 OPEN; C3 globale incompleta; N1–N15 NOT NATIVE QUALIFIED. Nessun Job Object creato, nessun processo avviato, nessuna API nativa invocata; nessuna autorizzazione di produzione; F038 invariata; nessun commit. |
| 2026-12-16 | 1.45 | Contratto di sicurezza del trasporto di output della CLI Alpha 2B-ALPHA-D3 | OUT-D1 (stati NOT_STARTED, EMITTING, COMPLETED) e OUT-D2 (un solo JSON dopo EMITTING) PROPOSED SECURITY CONSTRAINT; OUT-D3 (errore di trasporto: exit 1, nessun secondo JSON, diagnostica fissa) e OUT-D4 (flush esplicito) PROPOSED; OUT-D5 SECURITY LIMITATION (nessuna atomicità universale né exactly-once); OUT-D6 (`KeyboardInterrupt` → 12) OPEN / NOT APPROVED; OUT-D7 (COMPLETED e interruzione dopo il flush) REQUIRES CONTRACT DECISION; OUT-D8 PROPOSED (test puri); OUT-D9 SECURITY CONSTRAINT. Compatibilità verificata: F038 §15.2, reachability di 12, mappature 0–14 e schema JSON versione 1 invariati. Contratti storici non riscritti; JOB-D3, G4, G5, G6, G9, N6P-D3, IPC-D8, IPC-D9, P4-D3, P4-D5, C3 globale e N1–N15 invariati; nessuna implementazione, nessun test eseguito, nessuna modifica a F038; produzione BLOCKED; nessun commit. |
| 2026-12-17 | 1.46 | Accettazione documentale di OUT-D6 e OUT-D7 della CLI Alpha 2B-ALPHA-D7 | OUT-D6 ACCEPTED (Option A: propagazione nativa di `KeyboardInterrupt`; nessun nuovo mapping; 12 riservato e non raggiungibile; nessun secondo JSON; codice di uscita nativo non promesso; traceback e riservatezza di stderr non garantiti per interruzioni native; interruzioni ripetute: pulizia non garantita). OUT-D7 ACCEPTED (Option B: successo solo con exit 0 e documento completo e parsabile; `COMPLETED` non autorizza exit 0; nessun marker di completamento). Limite SQLite/output documentato (commit baseline possibile prima dell'output; nessuna atomicità; nessun rollback). OUT-D1–D5, OUT-D8, OUT-D9, F038 §15.2, CLI-D1–D10 e schema JSON v1 invariati. Nessun codice, test, F038 o dipendenza modificati; JOB-D3, G4–G6 OPEN, G9 BLOCKED, N6P-D3 OPEN, N6 NOT NATIVE QUALIFIED, IPC-D8/IPC-D9 OPEN, P4-D3/P4-D5 OPEN, C3 globale incompleta, N1–N15 NOT NATIVE QUALIFIED; nessuna qualificazione nativa né autorizzazione di produzione; nessun commit. |
| 2026-12-18 | 1.47 | Accettazione documentale dell'applicabilità CI della CLI Alpha `index` 2B-ALPHA-D10 | Decisione 2B-ALPHA-D9, Option A ACCEPTED: B4 di F038 (CI Linux e macOS, fase A6 di Alpha 0.1) non vincola automaticamente la CLI sperimentale `index --dry-run`; nessun gate CI obbligatorio per `index` nel contratto corrente; registrazione dell'evidenza utente (26 node ID pytest distinti, 5 esecuzioni, Ruff PASSED su `src` incluso `src/monthasdevmind/tests`) come USER-PROVIDED WINDOWS HOST EVIDENCE, non CI VERIFIED, non FULL SUITE VERIFIED, non NATIVE QUALIFIED. Suite Windows completa non approvata nella configurazione attuale (R10). Nessuna esecuzione CI autorizzata; Alpha Stable NOT DECLARED. Nessun codice, test, dipendenza, evidenza, F038 o contratto storico modificato; nessun nuovo gate CI; nessun comando, exit code o schema modificato. |
| 2026-12-19 | 1.48 | Documentazione dei conteggi Alpha E6 (2B-ALPHA-E6-R17) | Registrati i conteggi documentati: 27 node ID pytest distinti da 6 invocazioni attraverso E4 (Evidence-01, -02, -03), da evidenza riportata dall'utente (USER-PROVIDED WINDOWS HOST EVIDENCE, non verificata indipendentemente). E6-R7 ed E6-R10 aggiungono 2 nodi distinti e 2 invocazioni osservate nel log di sessione mutabile (OBSERVED; non verificabili crittograficamente; 1 passed ciascuno, exit 0). Il totale 29 nodi / 8 invocazioni è PROVVISORIO: somma aritmetica dei record documentati, non esaustiva, non verificata indipendentemente, esclude il tentativo del launcher delle 2026-12-18 13:31 UTC. E5-R1 resta UNRESOLVED: nessun record di esecuzione ne stabilisce l'identità. Il tentativo del launcher delle 13:31 UTC ha avvio di pytest UNRESOLVED, nessun risultato o riepilogo pytest e nessun nodo aggiuntivo; non è contato come invocazione verificata. Nessuna qualificazione nativa o globale F012 (G4/G5/G6 OPEN, G9 BLOCKED, N1–N15 NOT NATIVE QUALIFIED, C3 globale incompleta); nessuna abilitazione di produzione (produzione BLOCKED); Alpha Stable NOT DECLARED. Modifica solo documentale: nessun codice, test, dipendenza, workflow, contratto tecnico o di sicurezza modificato; storico v1.47 e precedenti preservato; manifest non modificato (HOLD). |
| 2026-12-19 | 1.49 | Registrazione delle decisioni Alpha Stable Limited D1, D2, D3, D4, D7, D9, D11 (2B-ALPHA-STABLE-CONTRACT-REGISTRATION-R4-A) | Registrate come USER-APPROVED entro lo scope R2/R3: candidato contrattuale D1 (interfaccia `index --dry-run --json`; testo sperimentale; ALPHA STABLE LIMITED NOT DECLARED); mappatura codici D2 (0, 4, 8–14; 1 interno; nessun successo parziale); eccezione privata unica D3; profilo CLI-D4 di quindici valori invariato, con `max_elapsed_seconds` 30.0 cooperativo; exit 4 `platform_unsupported` prima dell'accesso D7; `changes` e baseline SQLite fuori dal perimetro D9; storia native D11 (E4 REPORTED; E6-R7 e E6-R10 OBSERVED in log mutabili e non firmati; G9 BLOCKED globalmente). D5, D6, D8, D10 restano differite. Nessun codice, test, dipendenza, workflow, evidenza, manifest o contratto tecnico modificato; nessuna qualificazione nativa; nessuna dichiarazione Alpha Stable; nessuna abilitazione di produzione; storico precedente preservato. |
| 2026-12-19 | 1.50 | Allineamento documentale D1 e registrazione EC3/EC5 (candidati, NOT SATISFIED) e opzione T2 A (2B-ALPHA-STABLE-AS4-R6) | Sostituita la frase D1 sull'etichetta: JSON con `label` = `ALPHA_DRY_RUN_NON_AUTHORITATIVE`; testo umano con avvertenza esplicita non autoritativa, senza letterale richiesto (approvazione utente, AS4-R4). Registrati EC3 (esecuzione registrata di test non nativi per D1, D2, D3, D7) ed EC5 (asserzioni di raggiungibilità per i due percorsi `index`) come criteri candidati USER-APPROVED e NOT SATISFIED; T2 opzione A: una funzione parametrizzata, quattro casi T1/T2 complessivi, nessuna implementazione autorizzata. Riferimento AS-2 §7 non definito nel repository, lasciato irrisolto. Nessun codice, test, evidenza, manifest o D10 modificato; nessuna qualificazione nativa; nessuna dichiarazione Alpha Stable; nessuna abilitazione di produzione; G9 BLOCKED. |

### Esito implementazione

A `26f64ca` sono presenti i modelli passivi, la produzione privata di evidenze rigorose e il dry-run iniziale non eseguibile; non attestano ownership, pubblicazione o readiness. La v1.11 formalizza solo una proposta di lifecycle. Persistenza e recovery, emissione di inventario fidato, pianificazione incrementale, integrazione rigorosa F008, esecuzione e readiness restano non implementate. Prima di procedere servono approvazione di Hervé, risoluzione dei punti OPEN e autorizzazione separata per ogni fase; l'approvazione della proposta non autorizza il commit.

Aggiornamento v1.13: approvazione architetturale registrata, nessuna variazione allo stato di implementazione riscontrato a `26f64ca`. Qualificazione nativa e integrazione produttiva non dimostrate; servono autorizzazioni separate per implementazione e commit.
