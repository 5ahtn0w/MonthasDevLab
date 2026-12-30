"""Fixture comuni della suite."""

import logging

import pytest


@pytest.fixture(autouse=True)
def _restore_monthasdevmind_logger():
    """La CLI configura il logger ``monthasdevmind`` (F043): ogni test riparte dallo stato iniziale,
    così ``caplog`` e l'ordine dei test non dipendono da chi ha chiamato ``main()`` prima."""
    logger = logging.getLogger("monthasdevmind")
    level, propagate = logger.level, logger.propagate
    try:
        yield
    finally:
        try:
            for handler in list(logger.handlers):
                if getattr(handler, "_monthasdevmind_handler", False):
                    logger.removeHandler(handler)
                    handler.close()
        finally:
            logger.setLevel(level)
            logger.propagate = propagate


@pytest.fixture(autouse=True, scope="session")
def _umask_di_prova():
    """I file di prova nascono con umask 022, come in CI.

    Con umask 002 (comune sulle shell interattive) i file di configurazione scritti dai test
    risultano scrivibili dal gruppo e il caricatore aggiunge ``config_writable_by_others``:
    cinque test fallivano per l'ambiente e non per il codice.
    """
    import os

    precedente = os.umask(0o022)
    try:
        yield
    finally:
        os.umask(precedente)
