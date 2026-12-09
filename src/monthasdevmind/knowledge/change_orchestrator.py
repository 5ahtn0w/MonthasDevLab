"""Orchestratore end-to-end del rilevamento delle modifiche del repository (F005).

``RepositoryChangeOrchestrator.detect_changes`` collega i componenti esistenti:
``collect_snapshot`` -> ``collect_change_evidence`` -> ``compare_snapshots`` ->
``RepositoryStateStore.commit_baseline``. Non introduce stato proprio:

* lo store appartiene al chiamante e non viene mai chiuso qui (O3);
* nessun retry (un ``BaselineConflictError`` e' sempre propagato, R5);
* nessuna seconda scansione completa (R6): la stabilita' dei file e' quella di
  ``collect_snapshot``;
* nessuna sostituzione del baseline (``replace_baseline`` non e' mai invocata:
  il cambio di policy richiede un'operazione esplicita, futura e autorizzata da
  un umano al confine applicativo, R4);
* nessuna lettura o scrittura diretta di file: tutto passa dai componenti
  F004/F005.

Rischio residuo: tra la scansione, la verifica dell'assenza e il commit il
filesystem puo' cambiare (TOCTOU); modifiche concorrenti tra file diversi non
sono rilevate in V1 (R6). La correttezza del baseline e' garantita dal
compare-and-swap dello store, non da un lock tra lettura e commit.
"""

from collections.abc import Callable
from datetime import datetime

from monthasdevmind.knowledge.changes import (
    ChangeSet,
    RepositoryIdentityMismatchError,
)
from monthasdevmind.knowledge.comparison import compare_snapshots
from monthasdevmind.knowledge.evidence import collect_change_evidence
from monthasdevmind.knowledge.policy import FileAccessPolicy
from monthasdevmind.knowledge.policy_fingerprint import policy_fingerprint
from monthasdevmind.knowledge.snapshot import RepositorySnapshot, collect_snapshot
from monthasdevmind.knowledge.state_store import (
    RepositoryStateStore,
    compute_repository_identity,
)


class RepositoryChangeOrchestrator:
    """Rileva le modifiche del repository rispetto al baseline persistito.

    L'istanza non apre il database, non scansiona e non scrive alla
    costruzione. Va usata dal thread che ha creato lo store.
    """

    def __init__(
        self,
        policy: FileAccessPolicy,
        store: RepositoryStateStore,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """Memorizza le dipendenze iniettate.

        Raises:
            TypeError: ``policy``, ``store`` o ``clock`` di tipo non valido.
        """
        if not isinstance(policy, FileAccessPolicy):
            raise TypeError("policy deve essere un FileAccessPolicy")
        if not isinstance(store, RepositoryStateStore):
            raise TypeError("store deve essere un RepositoryStateStore")
        if clock is not None and not callable(clock):
            raise TypeError("clock deve essere None o un callable")
        self._policy = policy
        self._store = store
        self._clock = clock

    def detect_changes(self) -> ChangeSet:
        """Rileva le modifiche e avanza il baseline con compare-and-swap.

        Il ``ChangeSet`` e' restituito solo dopo che ``commit_baseline`` e'
        riuscito. Con un repository invariato ``has_changes`` e' falso, i file
        invariati restano in ``unchanged`` e il commit (con CAS) avviene
        comunque, riusando il record esistente se ``snapshot_id`` coincide.

        Raises:
            RepositoryIdentityMismatchError: policy e store identificano
                repository diversi (prima di qualsiasi scansione o scrittura).
            PolicyFingerprintMismatchError: la policy differisce da quella del
                baseline; il baseline non viene sostituito.
            IncompleteSnapshotError: scansione incompleta o instabile, oppure
                assenza/esclusione non verificabile.
            BaselineConflictError: il baseline e' avanzato nel frattempo
                (nessun retry).
            StateStoreBusyError: lock del database oltre ``busy_timeout``.
            CorruptedStateStoreError: database non coerente.
            UnsupportedSchemaError: schema del database non supportato.
            StateStoreError: store chiuso o usato da un altro thread.
            ConfigurationError: radice della policy non valida.
        """
        self._require_same_repository()

        fingerprint = policy_fingerprint(self._policy)
        previous = self._store.load_baseline(policy_fingerprint=fingerprint)

        current = self._collect_current()

        if previous is None:
            changes = compare_snapshots(None, current)
            expected_baseline_id = None
        else:
            evidence = collect_change_evidence(previous, current, self._policy)
            changes = compare_snapshots(
                previous,
                current,
                exclusions=evidence.exclusions,
                verified_absent=evidence.verified_absent,
            )
            expected_baseline_id = previous.snapshot_id

        self._store.commit_baseline(current, expected_baseline_id=expected_baseline_id)
        return changes

    def _require_same_repository(self) -> None:
        identity = compute_repository_identity(self._policy.config.root)
        if identity != self._store.repository_identity:
            raise RepositoryIdentityMismatchError(
                "la radice della policy e lo store identificano repository diversi"
            )

    def _collect_current(self) -> RepositorySnapshot:
        if self._clock is None:
            return collect_snapshot(self._policy)
        return collect_snapshot(self._policy, clock=self._clock)
