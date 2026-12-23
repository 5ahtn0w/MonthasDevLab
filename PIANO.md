# Stato di avanzamento — MonthasDevMind

Stato al 23/12/2026. Le funzionalità sono le **52** schede in `docs/specifications/`
(F001–F052, nove epiche).

**Fatta** significa: rispetta i criteri di accettazione della sua scheda, si raggiunge da CLI
(o MCP / interfaccia quando la scheda lo chiede), ha una prova end-to-end su una repo reale
con almeno un caso negativo, e la CI (`pytest` + `ruff`) è verde su Linux e su Windows.
**Parziale** significa: libreria o percorso presente ma con un pezzo del contratto mancante.

Conteggio oggi: **49 fatte, 3 parziali, 0 da fare.**

## Fette di sviluppo

| Fetta | Contenuto | Stato |
|---|---|---|
| M0 | Base di F012 verde su Linux (3 test ABI Windows, permessi journal, percorsi Windows rifiutati su POSIX) | fatta |
| M1 | Primo uso vero: `index` e `search` reali su Linux, provider Ollama locale (F009), indice incrementale (F012 Linux V1) | fatta |
| M2 | Intelligenza del codice: simboli, dipendenze, grafo, impatto di una modifica (F013–F016), comandi `symbols` e `impact`; JS/TS in M4 | fatta |
| M3 | Server MCP stdio (F039): strumenti `search`, `symbols`, `impact`, `index_status` sopra le API di M1/M2 | fatta |
| M4 | Configurazione (F042), log e osservabilità (F043), qualità del codice (F017); adapter JS/TS | fatta |
| M5 | Framework agenti (F018–F023): agente base, registro, orchestratore, messaggi, memoria, politiche di esecuzione; comandi `agents` e `memory` | fatta |
| M6 | Monitoraggio continuo (F024–F027): watcher git **a intervalli, senza hook** (direzione 6A), analisi pianificate, analisi fra due ref, storico; comando `monitor` | fatta |
| M7 | Raccomandazioni (F028–F031): generazione, punteggio, storico, feedback; comando `recommendations` | fatta |
| M8 | Sviluppo autonomo (F032–F037): proposta di modifica, workspace isolato, test automatici, validazione, **fermo all'approvazione umana** (direzione 5B), preparazione locale della pull request; comando `autonomy` | fatta |
| M9 | Sviluppo guidato dalle specifiche (F044–F052), dopo M8 (direzione 8B); comando `specs import|extract|validate|design|plan|trace|diff|accept|bootstrap` | F044–F049, F051 e F052 fatte; F050 parziale |
| M10 | Dashboard web locale (F041) per prima (direzione 7B), poi integrazione VS Code (F040) | F041 fatta; F040 parziale, manca la prova dentro l'editor |

## Direzioni decise dall'autore (22/12)

Risposte di Hervé alle dieci domande di direzione: 1D, 2B, 3C, 4C+A, 5B, 6A, 7B, 8B, 9A, 10D.

| # | Domanda | Risposta | Effetto sul piano |
|---|---|---|---|
| 1 | Primo utente | D: agenti via MCP, poi l'autore sul suo PC, poi sviluppatori esterni | subito `symbols` e `impact` nel server MCP (provati dal vivo via stdio il 23/12); la confezione per esterni viene per ultima |
| 2 | Piattaforme | B: Linux e Windows, con Windows provato davvero | la parte Windows di F012 (broker, ciclo di vita) rientra nel perimetro; serve una CI su Windows o una prova sul PC dell'autore: finora lo sviluppo è stato provato solo su Linux |
| 3 | Modello | C: locale di default, modello via API solo se attivato | provider a scelta in configurazione (F042): Ollama resta il default, il provider via API è spento finché l'utente non lo accende; entra con M8, primo punto che genera testo |
| 4 | Embedding lenti | C+A: indice incrementale, e un modello più piccolo | l'incrementale c'è (M1); banco fatto il 23/12 (`docs/benchmarks/embedding-small-models/`): tre modelli piccoli contro `nomic-embed-text`, criterio scritto prima, **nessuno lo passa e il predefinito resta**. La lentezza su una macchina occupata veniva dai thread di Ollama, non dalla taglia del modello: nuova chiave `knowledge.ollama_threads` (spenta di default) |
| 5 | Autonomia | B: applica in copia isolata, fa girare i test, si ferma per l'approvazione | M8 = F032–F036; F037 prepara la pull request solo in locale, dopo l'approvazione |
| 6 | Monitoraggio | A: controllo a intervalli, nessun hook | conferma la forma di M6 già in lavorazione |
| 7 | Interfaccia | B: dashboard web locale | in M10 F041 passa davanti a F040 |
| 8 | Specifiche | B: dopo lo sviluppo autonomo | ordine M8 → M9 |
| 9 | Consegna | A: una PR per fetta | una PR per ciascuna fetta chiusa, in ordine da M0 |
| 10 | Linguaggi | D: in base alle repository d'uso | nessun adapter nuovo adesso; si sceglie dall'elenco delle repo su cui verrà usato (da chiedere all'autore) |

## Risposte sulla dashboard (23/12)

Risposte alle ventisei domande sulla dashboard (F041), arrivate il 23/12 nella numerazione del
questionario per l'autore: 1B, 2C, 3B+C, 4A, 5A+B, 6A, 7B, 8C, 9B, 10C, 11B, 12D, 13B, 14D, 15C,
16A, 17D, 18B, 19A, 20B, 21B, 22D, 23C, 24C, 25A, 26A. «Oggi» è il codice in
`src/monthasdevmind/dashboard/static/`.

| # | Domanda | Risposta | Effetto | Oggi |
|---|---|---|---|---|
| 1 | Quanto resta aperta | B: solo mentre lavora su quella repository | l'aggiornamento automatico serve per ore, non per giorni: nessuna gestione di sessioni lunghissime | conforme |
| 2 | Tempo di lettura | C: sguardo breve e revisione lunga | prima schermata per lo sguardo, dettaglio un livello sotto | conforme |
| 3 | Sistema operativo | B+C: Windows e macOS | macOS entra fra le piattaforme da provare; la direzione 2B diceva Linux e Windows | **nuovo**: nessuna prova su macOS |
| 4 | Browser | A: Chromium recente | minimo dichiarabile: Chrome/Edge recenti; Firefox e Safari non garantiti | scritto in F041: Chromium 123 |
| 5 | Dove sta la finestra | A+B: mezza finestra da 700 px e scheda a tutto schermo | due casi d'uso reali, stretto e largo | conforme |
| 6 | Larghezze garantite | A: 1000 e 1440 px garantite, 700 px degrada su una colonna | due larghezze da provare a ogni modifica; a 700 px basta l'ordine | verificato il 23/12 a 1000 e 1440 px su due motori; una colonna sotto i 900 px |
| 7 | Ruolo dopo l'estensione | B: secondaria, vista d'insieme | niente funzioni operative nuove in dashboard oltre la prima versione | conforme |
| 8 | Prima cosa da sapere | C: cosa fare, dopo una riga sull'affidabilità del dato | lo stato dell'indice si riduce a una riga in testa | fatto il 23/12: una riga in testa |
| 9 | Primo dato | B: le raccomandazioni più importanti | le raccomandazioni sono l'elemento più in vista | conforme dopo il punto 8 |
| 10 | Dopo le raccomandazioni | C: lo stato dell'analisi | «Analisi recenti» sale al secondo posto | fatto il 23/12 |
| 11 | Ordine di F041 | B: è solo un elenco | l'ordine lo decide il progetto dell'interfaccia | conforme |
| 12 | Sezioni in più | D: nessuna, restano alla riga di comando | niente sezioni per E05 ed E09; vedi letture assunte | conforme |
| 13 | Dove stanno le proposte | B: avviso in alto che rimanda alla loro sezione | l'avviso si aggiunge al riquadro in sola lettura che c'è già | fatto il 23/12 |
| 14 | Ogni quanto rifà l'indice | D: lo lascia al controllo a intervalli | M6 (F024, F025) è l'unico meccanismo che tiene fresco l'indice | fatto con M6: 30 secondi di default |
| 15 | Repository e ritmo | C: più repository | numero non indicato; lo storico (F027) va tenuto per repository | **dato mancante** |
| 16 | Analisi in corso nello storico | A: solo le concluse | F027 registra la conclusione, non l'avvio | conforme |
| 17 | Raccomandazioni per seduta | D: si misura dopo le prime settimane | nessun taglio fisso dell'elenco; resta la paginazione | conforme |
| 18 | Diff di una proposta | B: intero | pagina di dettaglio con il diff completo, senza tetto di righe | fatto il 23/12 (`/api/proposal`) |
| 19 | Intervallo di lettura | A: 30 secondi, dato attenuato dopo tre mancati | conferma `POLL_MS` | conforme |
| 20 | Rallentamento dopo errore | B: raddoppia fino a 4 minuti | conferma `POLL_MAX_MS` | conforme |
| 21 | Avviso di backend spento | B: al secondo fallimento consecutivo | l'avviso arriva a 2, l'attenuazione del dato resta a 3: due soglie distinte | fatto il 23/12: `FAILS_ALERT = 2`, `FAILS_STALE = 3` |
| 22 | Soglia «più lento del solito» | D: dopo la prima misura sul backend vero | `SLOW_MS = 4000` resta provvisorio finché non c'è la misura | misura da fare |
| 23 | Lingua | C: italiano e inglese, a scelta | selettore di lingua; i testi dell'interfaccia sono già separati, quelli delle raccomandazioni escono dal motore solo in italiano | fatto il 23/12 per l'interfaccia; resta il pezzo nel motore |
| 24 | Tema | C: chiaro e scuro secondo il sistema | nessuna | conforme |
| 25 | Memoria del browser | A: solo preferenze di interfaccia | filtri, tema e lingua possono restare fra le sessioni; mai testo della repository | fatto il 23/12 |
| 26 | Dimostrazione | A: sulla repository del prodotto | nessun dato di esempio distribuito | conforme |

Letture assunte, da correggere se l'autore intendeva altro:

- **12D con 13B e 18B.** «Nessuna sezione in più» e «avviso in alto che rimanda alla loro sezione»
  stanno insieme così: non nascono sezioni per le analisi di E05 né per le specifiche di E09; le
  proposte in attesa tengono il riquadro in sola lettura già costruito, con un avviso in
  alto e il diff intero nel dettaglio. Approvare e rifiutare restano alla riga di comando.
- **3B+C.** Letta come «uso Windows e macOS»: macOS si aggiunge a Linux e Windows della direzione 2B,
  non li sostituisce.
- **15C.** Manca il numero di repository: fino al dato, una dashboard per repository e nessun
  dimensionamento dello storico.

## Le 52 funzionalità

| ID | Funzionalità | Stato | Dove / prova | Fetta |
|---|---|---|---|---|
| F001 | Scanner del repository | fatta | `knowledge/scanner.py`, `monthasdevmind scan` | — |
| F002 | Metadati dei file | fatta | `scan_with_metadata`, `scan --json` | — |
| F003 | Lettore di contenuto protetto | fatta | `knowledge/reader.py`, `protected_io.py` | — |
| F004 | Filtri e sicurezza dei file | fatta | `knowledge/policy.py`, `scan --show-denied` | — |
| F005 | Rilevamento modifiche | fatta | `knowledge/changes.py`, `monthasdevmind changes` | — |
| F006 | Chunker di testo | fatta | `chunking/text.py`, `monthasdevmind chunk` | — |
| F007 | Chunker consapevole del codice | fatta | `chunking/code.py` (AST Python, fallback testo) | — |
| F008 | Archivio della conoscenza | fatta | `knowledge/store/` SQLite, permessi 0600/0700 | — |
| F009 | Provider di embedding | fatta (M1) | `embeddings_ollama.py`, Ollama loopback, nomic-embed-text | M1 |
| F010 | Ricerca semantica | fatta (M1) | `search/semantic.py`, `search --mode semantic` | M1 |
| F011 | Ricerca ibrida | fatta (M1) | `search/hybrid.py`, `search` (auto = ibrida) | M1 |
| F012 | Indicizzazione incrementale | parziale | V1 utente singolo in `local_index.py`, su Linux e, dal 23/12, su Windows da utente non elevato; broker Windows e ciclo di vita completo della scheda ancora aperti | M1 → M6 |
| F013 | Estrazione dei simboli | fatta (M2) | `intelligence/symbols.py`, `monthasdevmind symbols FILE`; Python via ast, JS/TS via adapter euristico dichiarato (`intelligence/javascript.py`, archi al massimo probable) | M2 |
| F014 | Analisi delle dipendenze | fatta (M2) | `intelligence/dependencies.py`; repo: 0 import interni non risolti, 596/596 righe di import viste | M2 |
| F015 | Grafo del codice | fatta (M2) | `intelligence/graph.py`, costruito da `index`; incrementale = ricostruzione da zero | M2 |
| F016 | Analisi d'impatto delle modifiche | fatta (M2) | `intelligence/impact.py`, `monthasdevmind impact TARGET`; chiamanti diretti = controllo ast indipendente (15/15) | M2 |
| F017 | Analisi della qualità del codice | fatta (M4) | `intelligence/quality.py`, `monthasdevmind quality`; metriche AST, regole sul grafo (cicli, private senza usi), Ruff se installato; exit 7 se uno strumento manca | M4 |
| F018 | Agente base | fatta (M5) | `agents/base.py`: confine `run_agent` con stati distinti, richiesta validata e congelata, contesto read-only (`tools`/`actions` separati), `Claim` con evidenza obbligatoria | M5 |
| F019 | Registro degli agenti | fatta (M5) | `agents/registry.py`: registrazione esplicita, descrittore congelato, versioni numeriche, tie-break priorità/versione/nome, `freeze`, rifiuto da policy | M5 |
| F020 | Orchestratore degli agenti | fatta (M5) | `agents/orchestrator.py` + `specialists.py` (architect, codereviewer, testing, security, documentation, deterministici e senza LLM) + `tools.py` (strumenti in processo terminabile); `monthasdevmind agents plan|run`; prova sulla repo stessa: 5 step, impronta dell'albero identica prima e dopo, `--ruff` contato come 1 processo; budget di token non previsto perché gli agenti non usano LLM | M5 |
| F021 | Comunicazione tra agenti | fatta (M5) | `agents/messaging.py`: bus in memoria at-most-once, FIFO, ricevuta per ogni messaggio, dead-letter con tetto; usato dall'orchestratore | M5 |
| F022 | Memoria degli agenti | fatta (M5) | `agents/memory.py`: SQLite 0600 versionato, scope legati all'istanza, TTL, dedup, rifiuto di segreti e file negati da F004. Giro completo dal 23/12: il comando `memory add|list|show|delete|purge` scrive (solo la persona al terminale: `write_memory` resta negata agli agenti), lo strumento `memory` degli agenti legge note di progetto e preferenze approvate passando dal cancello F023, e `codereviewer` allega ai file che segnala le note che li citano. Store assente = vuoto valido e non creato; store illeggibile = diagnostica, mai «nessuna nota». Ricerca semantica via E02 non attivata (facoltativa nella scheda) | M5 |
| F023 | Politiche di esecuzione | fatta (M5) | `agents/policy.py`: default deny, privilegiate solo con grant esatto e non scaduto, merge e push su ramo protetto sempre negati, budget, audit; nessun esecutore mutante fino a F033/F036; limiti `agents.*` fidati in F042 | M5 |
| F024 | Watcher delle modifiche git | fatta (M6) | `monitoring/git_watcher.py`: `git status --porcelain -z` e `rev-parse` in sola lettura (`GIT_OPTIONAL_LOCKS=0`, indice di git identico prima e dopo), eventi coalescenti per percorso, lotto unico dopo la quiete, esclusi F004, ripiego dichiarato (`untracked`, `ambiguous`, `overflow`), degrado senza perdita; prova vera: modifica a 2 file su una copia della repo vista e reindicizzata in 3,7 s | M6 |
| F025 | Analisi pianificate | fatta (M6) | `monitoring/scheduler.py`: orologio iniettabile, intervallo o ora fissa con fuso (casi dell'ora legale documentati e provati su Europe/Rome), politiche `skip`, `queue_one`, `cancel_previous`, blocco per job fra processi, nessun recupero dopo un fermo, un record per ogni giro; la cancellazione è cooperativa: l'indice non si interrompe a metà, un giro oltre il tempo massimo è segnato `timed_out` ma finisce | M6 |
| F026 | Analisi delle pull request | fatta (M6) | `monitoring/pr_analysis.py`, `monitor pr --base REF --head REF`: diff fra due commit per SHA, limiti dichiarati, binari marcati, finding legati alle righe del diff (`in_diff`), test e documenti mancanti, cache per coppia di SHA; qualità e impatto solo se la copia di lavoro è il commit di testa, altrimenti lo dichiara; nessun provider remoto incluso, nessun metodo che scrive | M6 |
| F027 | Storico delle analisi | fatta (M6) | `monitoring/history.py`, `monitor history|compare|purge`: SQLite 0600 versionato, append-only con trigger, solo analisi concluse (risposta 16A), doppione identico = nessuna scrittura, diverso = conflitto, pagine con cursore, confronto con misura assente distinta da zero, ritenzione transazionale, scope per progetto, riferimenti rotti segnalati | M6 |
| F028 | Generatore di raccomandazioni | fatta (M7) | `recommendations/generator.py`, `recommendations generate`: regole versionate da qualità, impatto e agenti; evidenza o ipotesi, impronta senza righe, ID per snapshot, adapter opzionale che fallisce senza fermare la baseline; sulla repo stessa 213 raccomandazioni, impronta dell'albero identica prima e dopo anche con gli agenti accesi, affermazione dell'agente e impatto uniti in una sola raccomandazione, impatto troncato = exit 7 | M7 |
| F029 | Punteggio delle raccomandazioni | fatta (M7) | `recommendations/scoring.py`, `recommendations score --profile`: formula `scoring-1` 0–100 ricostruibile dal breakdown, fattori non misurati neutri e marcati, priorità separata dalla severità, profili senza toccare i dati | M7 |
| F030 | Storico delle raccomandazioni | fatta (M7) | `recommendations/history.py`, `recommendations record|list|show|transition|trend`: event store append-only con trigger, transizioni validate, expected_version, ricorrenze per impronta (provato su copia: riga spostata = stesso flusso, file tolto = resta aperto), ritenzione solo esplicita; `correlation_id` condiviso con F027 dal 23/12: `recommendations record` e il job `recommendations` del monitor (`monitoring.recommendations_daily_at`, spento di default) scrivono gli eventi e il record dell'analisi con lo stesso identificativo; `recommendations list --correlation`, `recommendations show` e `monitor history --correlation` risalgono nei due versi | M7 |
| F031 | Feedback sulle raccomandazioni | fatta (M7) | `recommendations/feedback.py`, `recommendations feedback|feedback-summary|feedback-export|feedback-proposals`: revisioni immutabili, aggregati con denominatore, periodo e ID dei record, attore pseudonimo, export senza commenti né attore, proposte mai applicate | M7 |
| F032 | Generatore di proposte di modifica | fatta (M8) | `autonomy/proposals.py`: proposta da una raccomandazione accettata più un diff unificato (scritto da chi propone, anche un agente via MCP; adattatore di modello facoltativo e spento); ogni file con motivazione ed evidenza, piano di test, rischi; identità di contenuto; rifiuta percorsi fuori radice, file vietati e credenziali; senza diff resta un piano, mai eseguibile | M8 |
| F033 | Workspace isolato | fatta (M8) | `autonomy/workspace.py`: `git worktree` su ramo `monthasdevmind/proposal/<id>` fuori dalla repository; la copia principale non cambia (provato a confronto di stato); albero identificato da `git write-tree`, nessun commit; pulizia idempotente che non cancella lavoro a mano senza `--discard` | M8 |
| F034 | Esecuzione automatica dei test | fatta (M8) | `autonomy/testing.py`: solo comandi di un elenco ammesso (`uv run pytest`, `ruff check`, `ruff format --check`), ambiente ripulito, tempo massimo con chiusura del gruppo di processi, uscita troncata e ripulita dai segreti, confronto facoltativo con la base | M8 |
| F035 | Validazione delle modifiche | fatta (M8) | `autonomy/validation.py`: nove controlli con esito pass, fail, warn o ignoto e la loro evidenza; l'ignoto resta visibile e blocca dove conta; la regressione è attribuita alla modifica solo se sulla base il test passava | M8 |
| F036 | Approvazione umana | fatta (M8) | `autonomy/approval.py`: registro di eventi in sola aggiunta; decisione con nome obbligatorio; permesso monouso legato a proposta, base, albero, azione e ramo, con scadenza; senza decisione vale il rifiuto; una validazione bloccata non si approva. Comando `autonomy` (propose, list, show, run, decide, apply, revoke, cleanup): applica alla copia di lavoro senza commit, mai merge né push. Spento di default, impostazioni tutte fidate | M8 |
| F037 | Preparazione della pull request | fatta (M8), nel perimetro 5B | `autonomy/pr_preparation.py`, `autonomy prepare-pr --id`: bozza locale (titolo, descrizione, messaggio suggerito, i nove controlli, prove, rischi, ripristino) dal ramo isolato già validato, **solo dopo l'approvazione umana** di F036 e senza consumarla; rifiuta se validazione, ramo o file sono cambiati. Nessun commit, push o apertura remota: per scelta dell'autore l'ultimo passo resta alla persona. Provato dal vivo il 23/12 sotto `strace`: senza approvazione `no_valid_grant` e repository identica; con approvazione solo `git rev-parse`, `symbolic-ref`, `status`, `diff`, zero socket di rete | M8 |
| F038 | CLI | fatta | `scan`, `changes`, `chunk`, `index`, `search`, `symbols`, `impact`, `quality` (anche come `analyze`), `status`, `config`, `mcp`, `agents`, `recommendations`, `dashboard`, `autonomy`, `monitor`, `memory`, `specs`. Gli otto comandi minimi della scheda ci sono tutti con quei nomi dal 23/12: `analyze` è l'analisi di qualità sotto il nome della scheda (stessa uscita), `status` dice in sola lettura se l'indice c'è, quanto è grande, in che modo lavora e se la freschezza è garantita, con exit 7 quando l'indice manca o è incompleto | tutte |
| F039 | Server MCP | fatta | `integrations/mcp/`, `monthasdevmind mcp`: ricerca, stato, simboli, impatto e raccomandazioni ordinate via stdio, in sola lettura | M3 |
| F040 | Integrazione VS Code | parziale (M10) | fase 1: `integrations/vscode.py` genera `.vscode/mcp.json` (server MCP in sola lettura) e `.vscode/tasks.json` (sei comandi, righe per il pannello Problems) con variabili dell'editor e nessun percorso locale; anteprima, scrittura solo con `install --write`, mai sovrascrittura né `settings.json`; provato il 23/12 su Linux sui comandi veri (installazione ripetibile, file diverso lasciato intatto, i sei comandi eseguiti con le variabili sostituite). **Manca la prova dentro un VS Code vero** (avvio del server dall'editor, autorizzazioni, Problems, Windows): va fatta sul computer dell'autore. Estensione dedicata fuori dalla fase 1 | M10 |
| F041 | Dashboard per lo sviluppatore | fatta | backend: `dashboard/service.py` e `dashboard/server.py`, `monthasdevmind dashboard` (solo GET, solo 127.0.0.1, libreria standard); sezioni status, recommendations, trend, quality, errors, `recent_analyses` dallo storico F027 (anche il tipo `recommendations`, con l'identificativo di correlazione che la lega alle righe del registro) e `pending_approvals` dal registro di F036 (solo lettura: la decisione resta al comando); `GET /api/recommendation` dà la singola raccomandazione per intero (soluzione proposta, passi di verifica, prove) e `GET /api/proposal` il diff intero di una proposta; interfaccia in `dashboard/static/` (pagina unica, italiano e inglese, un file di testi per lingua con parità delle chiavi sotto test); chiusa il 23/12 col confronto criterio per criterio scritto in «Esito implementazione» della scheda; provata sul servizio vero nei tre stati (mai indicizzata, solo indice, completa) nelle due lingue su Chromium e WebKit, console senza errori, con i casi negativi (voce inesistente 404 detta a parole, POST 405, porta occupata exit 4); limiti dichiarati: i testi delle raccomandazioni escono dal motore in italiano (F028, la pagina inglese lo dice), browser minimo Chromium 123 (Chrome o Edge da marzo 2024) per la funzione CSS `light-dark()`, l'istantanea impiega alcuni secondi quando il rapporto di qualità va ricalcolato (al più una volta al minuto) | M10 |
| F042 | Gestore della configurazione | fatta (M4) | `config.py`, `monthasdevmind config validate|explain`; default < utente XDG < progetto < MONTHASDEVMIND_* < CLI; il file di progetto non imposta chiavi fidate | M4 |
| F043 | Log e osservabilità | fatta (M4) | `observability.py`; log JSON/testo su stderr o file 0600 con rotazione, correlazione per operazione, redazione, metriche con tetto, audit separato | M4 |
| F044 | Importatore di specifiche | fatta (M9) | `specs/importer.py` e `specs/models.py`: Markdown, testo e JSON in documenti con sezioni, righe e hash; lettura solo dal lettore protetto con policy radicata nella cartella delle specifiche; ogni file scartato è dichiarato con il motivo e rende l'insieme incompleto; limiti su file, byte e profondità. `specs import`. Provata su `docs/specifications` (58 documenti, il `.docx` rifiutato). Da confermare con l'autore: l'ID del documento dipende dal percorso e non dal contenuto | M9 |
| F045 | Estrattore di requisiti | fatta (M9) | `specs/requirements.py`: requisiti a regole (italiano e inglese) con ID stabili, tipo, priorità dichiarata e provenienza fino alla riga; duplicati esatti fusi, quasi-duplicati segnalati; `specs/assist.py` è il solo protocollo `AssistProvider`, nessun provider concreto: spento di default (`specs.assist`, chiave fidata), le proposte di un modello entrano solo se il testo è nella sorgente. `specs extract`. Provata su `docs/specifications` (880 requisiti) | M9 |
| F046 | Validatore di requisiti | fatta (M9) | `specs/validation.py`: 13 regole con ID stabile (ambiguità, segnaposto, qualità senza misura, contraddizioni candidate, lacune, sigle, duplicati, rinvii), stato `ready`, `needs_clarification`, `blocked` o `unknown`; mai `ready` con ingresso vuoto o validazione incompleta; regole spente e regole eseguite dichiarate nel rapporto. `specs validate` (exit 0 solo se `ready`). Limiti: non copre i vincoli mutuamente esclusivi né la lacuna «errore non specificato» | M9 |
| F047 | Progettista dell'architettura | fatta (M9) | `design/architecture.py`: dai requisiti validati a componenti, relazioni e decisioni, a regole; dipendenza solo con formula esplicita, la menzione resta un riferimento fuori dal controllo dei cicli; cicli e tecnologie vietate danno `invalid`, una tecnologia esterna è sempre `proposed`; Markdown con Mermaid. Comando `specs design`. Sulle 58 schede: 54 componenti, 9 dipendenze, nessun ciclo, 883 requisiti coperti su 884. Limite: i temi seguono la struttura del documento | M9 |
| F048 | Pianificatore di funzionalità | fatta (M9) | `planning/features.py`: una funzionalità per componente, nessun requisito perso, ondate, percorso critico, dimensioni da regole scritte, «da dividere», numerazione solo suggerita, scheda nelle dieci sezioni del modello; con un ciclo nessun ordinamento. Comando `specs plan`. Sulle 58 schede: 55 funzionalità in 2 ondate, 1 requisito non pianificato ed elencato. Limite: l'impatto F016 entra solo se chi chiama lo passa | M9 |
| F049 | Tracciabilità dei requisiti | fatta (M9) | `traceability/`: collegamenti dichiarati, dedotti e verificati mai confusi, `verified` solo da test dichiarato, passato e con lo stesso hash, obsoleti visibili, deposito in sola aggiunta (SQLite fuori dalla repo), CSV senza formule. Comando `specs trace`. Sulle 58 schede: 884 requisiti `untraced`, giusto perché nessun sorgente è annotato. Limiti: criterio legato al singolo requisito solo come candidato (45 su 494 funzionali, circa 6 su 10 giusti) dove la specifica non lo nomina; la CLI non crea collegamenti dedotti dal grafo | M9 |
| F050 | Bootstrap di applicazioni | parziale (M9) | `bootstrap/`: piano puro con hash, scrittura solo con permesso legato a piano, azione e destinazione, mai fuori dalla cartella indicata né sopra un file esistente, errore a metà dichiarato `partial`; `specs bootstrap` in anteprima di default, scrive con `--write --destination --approve HASH`; scheletro che passa davvero pytest e Ruff. Manca l'aggancio a F036 (il servizio accetta una sola azione), F033, F034 e F023: permesso, destinazione ed esecutore sono locali | M9 |
| F051 | Analisi delle modifiche alle specifiche | fatta (M9) | `specs/change.py`: ogni requisito è invariato, spostato, modificato, aggiunto, rimosso o ambiguo, mai in silenzio; gravità a regole, nel dubbio la più alta e dichiarata incerta; impatto `confirmed` solo da collegamenti dichiarati, `unknown` senza matrice; `specs diff --before`. F016 e F005 non collegati alla riga di comando | M9 |
| F052 | Validazione di accettazione | fatta (M9) | `acceptance/`: verdetto per requisito dalle prove, `satisfied` solo con una prova passata e corrente per ogni criterio dichiarato; saltati, errori, prove superate e collegamenti dedotti non contano; `ready_for_review` o `not_ready`, `accepted` non esiste; `specs accept --evidence`. Le prove si passano con un file; la richiesta di approvazione non entra in F036 | M9 |

## Cosa resta

| Funzionalità | Cosa manca |
|---|---|
| F012 | su Windows: uso da prompt elevato, broker e ciclo di vita completo della scheda |
| F040 | la prova dentro un VS Code vero (avvio del server dall'editor, autorizzazioni, pannello Problems, Windows); la fase 1 è provata sui comandi che l'editor lancerebbe |
| F050 | l'aggancio del permesso di scrittura al servizio di approvazione (F036), che oggi accetta una sola azione legata a un commit di base |

## Windows

Stato al 23/12. La suite passa su Windows: 4219 test, nessun fallimento, dalla verifica
automatica su una macchina Windows. Il primo giro ne aveva 56 falliti, per nove cause. Cosa è
cambiato nel prodotto:

- `private_fs.py`: «privato» ha lo stesso significato sui due sistemi. Su Windows una directory
  di stato *nuova* nasce con proprietario l'utente e DACL protetta per utente e SYSTEM, la forma
  che il deposito di conoscenza pretende; una directory che esiste già non viene mai modificata.
  I file dell'utente (registri, memoria, storici) nascono ristretti allo stesso modo.
- `config_writable_by_others` su Windows legge proprietario e DACL invece della modalità.
- `process_tree.py`: la chiusura di un processo con i suoi discendenti usa un job object.
- Il comando di test di `autonomy` accetta i percorsi con la barra rovescia; i percorsi che git
  riporta si confrontano normalizzati; l'uscita di git si legge in UTF-8.
- La dashboard chiede l'uso esclusivo della porta.
- Prima dipendenza di runtime, solo su Windows: `tzdata`, per i fusi orari con nome.

Resta aperto di F012 su Windows: da un prompt elevato `index` si rifiuta, perché il deposito
vuole come proprietario dei file l'utente e non gli amministratori (la suite, che in CI gira
elevata, cambia il proprietario predefinito solo per la durata dei test); il broker e il ciclo
di vita completo della scheda non sono fatti.

## Monitoraggio continuo (M6)

```bash
uv run monthasdevmind monitor run --repository /percorso/repo      # resta acceso: guarda git ogni 30 s
uv run monthasdevmind monitor once --repository /percorso/repo     # un giro solo ed esce
uv run monthasdevmind monitor status --repository /percorso/repo   # cosa ha visto l'ultima volta
uv run monthasdevmind monitor history --repository /percorso/repo  # analisi concluse; poi compare e purge
uv run monthasdevmind monitor pr --base main --head HEAD --repository /percorso/repo
```

Il monitor non installa hook e non resta in vita da solo: gira finché il comando è aperto. Guarda
git ogni `monitoring.watch_interval` secondi (30), aspetta `monitoring.debounce_seconds` (2) di
quiete e poi lancia lo stesso indice incrementale del comando `index`; una rilettura completa ogni
`monitoring.reindex_minutes` (1440) e, se `monitoring.quality_daily_at` è impostato, la qualità a
quell'ora nel fuso `monitoring.timezone`. Allo stesso modo `monitoring.recommendations_daily_at`
registra ogni giorno le raccomandazioni nello storico, legate all'analisi dallo stesso identificativo. Ogni analisi conclusa entra nello storico
(`monitoring.retention_days`, 90).

La dashboard legge lo stato scritto dal monitor: «freschezza verificata» compare solo se il monitor
ha guardato negli ultimi tre intervalli (almeno 90 s) ed è in ascolto; con modifiche non ancora
indicizzate dice `index_stale`; con il monitor fermo torna `freshness_unchecked`. Prova del 23/12
su una copia di questa repo: primo indice lessicale di 269 file in 10,2 s, modifica a 2 file
reindicizzata in 3,7 s, monitor spento → `freshness_unchecked` al controllo successivo.

Limiti noti: il monitor è provato dal vivo solo su Linux (su Windows e macOS passa la suite); nessun provider remoto per le pull request; l'analisi
di una PR non entra da sola nelle raccomandazioni.

## Uso oggi (dopo M1)

```bash
uv run monthasdevmind index /percorso/repo            # lessicale + semantica se Ollama è attivo
uv run monthasdevmind index /percorso/repo --no-embeddings
uv run monthasdevmind search "dove si validano i percorsi" --repository /percorso/repo
uv run monthasdevmind search "parse_config" --repository /percorso/repo --mode lexical --json
uv run monthasdevmind symbols src/pkg/mod.py --repository /percorso/repo
uv run monthasdevmind impact normalize_relative_path --repository /percorso/repo   # dopo `index`
uv run monthasdevmind config explain --repository /percorso/repo   # valori effettivi e origine
uv run monthasdevmind quality --repository /percorso/repo          # dopo `index`; exit 7 = parziale
uv run monthasdevmind analyze --repository /percorso/repo          # lo stesso comando, col nome della scheda F038
uv run monthasdevmind status --repository /percorso/repo --json    # indice presente? quanto, in che modo, quanto fresco; exit 7 = manca o incompleto
uv run monthasdevmind agents list --repository /percorso/repo      # agenti registrati, sola lettura
uv run monthasdevmind agents run --repository /percorso/repo --enable --target NOME   # dopo `index`
uv run monthasdevmind recommendations score --repository /percorso/repo   # dopo `index`; exit 7 = parziale
uv run monthasdevmind recommendations record --repository /percorso/repo  # storico, poi list/show/transition
uv run monthasdevmind specs validate --source /percorso/specifiche       # import, requisiti, validazione; exit 0 = pronta
uv run monthasdevmind specs design --source /percorso/specifiche         # proposta di architettura; --markdown per il diagramma
uv run monthasdevmind specs plan --source /percorso/specifiche           # funzionalità, ondate, percorso critico; --card CHIAVE
uv run monthasdevmind specs trace --source /percorso/specifiche --repository /percorso/repo   # matrice requisiti-codice-test
uv run monthasdevmind specs diff --before /percorso/specifiche-di-prima --source /percorso/specifiche   # cosa è cambiato e cosa tocca
uv run monthasdevmind specs accept --source /percorso/specifiche --repository /percorso/repo --evidence esiti.json   # verdetto per requisito
uv run monthasdevmind specs bootstrap --source /percorso/specifiche --name nome-progetto   # anteprima; con --destination DIR mostra il codice di approvazione; scrive con --write --destination DIR --approve CODICE
```

**Tempi misurati (22/12, macchina a 8 core con carico 17, Ollama condiviso, CPU senza GPU):** circa 0,6
chunk al secondo con nomic-embed-text, quindi questa repo intera (8.775 chunk) richiederebbe circa 4
ore; l'indice solo lessicale della stessa repo si costruisce in 9 s e il giro incrementale senza
modifiche in 4 s. La prova semantica reale è stata fatta sul solo pacchetto `knowledge/search`
(9 file, 127 chunk). Su una macchina con GPU o scarica i tempi vanno rimisurati.

**Macchina occupata (23/12):** se il computer sta facendo altro, `MONTHASDEVMIND_KNOWLEDGE_OLLAMA_THREADS=2`
(o `knowledge.ollama_threads = 2`) evita che i thread di Ollama si contendano la CPU: stesso modello,
stessi chunk, 2,08 chunk al secondo contro 0,47. A macchina scarica conviene lasciare 0, cioè tutti
i core (9,51 contro 7,45). I vettori non cambiano.

Prerequisito per la parte semantica: Ollama locale su `127.0.0.1:11434` con
`ollama pull nomic-embed-text`. Indirizzi non locali sono rifiutati. Dopo aver modificato
file, `search` risponde `index_stale` (exit 9) finché non si rilancia `index`, che ripubblica
solo i file cambiati. Se l'indice ha vettori e Ollama è spento, `index` si ferma con
`ollama_unavailable` invece di cancellarli: `--no-embeddings` è il consenso esplicito a tornare
lessicale. Un giro interrotto lascia `index_incomplete` finché non si rilancia.
