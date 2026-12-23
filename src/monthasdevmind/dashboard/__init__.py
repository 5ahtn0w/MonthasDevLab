"""F041 — dashboard locale in sola lettura.

``service`` aggrega i dati che il motore ha già (indice, storico delle raccomandazioni,
qualità, registri) in un ``DashboardSnapshot``; ``server`` lo espone su ``127.0.0.1`` con soli
``GET`` e serve i file statici dell'interfaccia. Niente qui è necessario a CLI e MCP: il
pacchetto viene importato solo dal comando ``dashboard``.

Formato dei dati: ``docs/dashboard-snapshot-contract.md``.
"""

from monthasdevmind.dashboard.server import DashboardServerError, LocalDashboardServer
from monthasdevmind.dashboard.service import (
    DashboardRequestError,
    DashboardService,
    DashboardSnapshot,
    DashboardSources,
    Section,
    SourceUnavailable,
    local_sources,
)

__all__ = [
    "DashboardRequestError",
    "DashboardServerError",
    "DashboardService",
    "DashboardSnapshot",
    "DashboardSources",
    "LocalDashboardServer",
    "Section",
    "SourceUnavailable",
    "local_sources",
]
