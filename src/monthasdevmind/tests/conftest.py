"""Fixture comuni della suite."""

import logging

import pytest


@pytest.fixture(autouse=True)
def _restore_monthasdevmind_logger():
    """La CLI configura il logger ``monthasdevmind`` (F043): ogni test riparte dallo stato iniziale,
    così ``caplog`` e l'ordine dei test non dipendono da chi ha chiamato ``main()`` prima."""
    logger = logging.getLogger("monthasdevmind")
    level, propagate = logger.level, logger.propagate
    yield
    for handler in list(logger.handlers):
        if getattr(handler, "_monthasdevmind_handler", False):
            logger.removeHandler(handler)
            handler.close()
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
    yield
    os.umask(precedente)


@pytest.fixture(autouse=True, scope="session")
def _proprietario_windows():
    """Su Windows, da un prompt elevato, i file nuovi nascono di proprietà degli amministratori.

    Il deposito di conoscenza li rifiuta: vuole come proprietario l'utente del processo. Le
    macchine di CI girano elevate, quindi per la durata della suite il proprietario predefinito
    del processo diventa l'utente, e alla fine torna com'era. Il prodotto non lo fa mai da solo.
    """
    import os

    if os.name != "nt":
        yield
        return
    import ctypes as ct
    from ctypes import wintypes as wt

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    advapi = ct.WinDLL("advapi32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wt.HANDLE
    kernel.CloseHandle.argtypes = (wt.HANDLE,)
    advapi.OpenProcessToken.argtypes = (wt.HANDLE, wt.DWORD, ct.POINTER(wt.HANDLE))
    advapi.GetTokenInformation.argtypes = (
        wt.HANDLE,
        ct.c_int,
        ct.c_void_p,
        wt.DWORD,
        ct.POINTER(wt.DWORD),
    )
    advapi.SetTokenInformation.argtypes = (wt.HANDLE, ct.c_int, ct.c_void_p, wt.DWORD)
    advapi.EqualSid.argtypes = (ct.c_void_p, ct.c_void_p)
    token = wt.HANDLE()
    # TOKEN_QUERY | TOKEN_ADJUST_DEFAULT
    if not advapi.OpenProcessToken(
        kernel.GetCurrentProcess(), 0x08 | 0x80, ct.byref(token)
    ):
        yield
        return

    def read(kind):
        size = wt.DWORD()
        advapi.GetTokenInformation(token, kind, None, 0, ct.byref(size))
        data = ct.create_string_buffer(size.value)
        if not advapi.GetTokenInformation(token, kind, data, size, ct.byref(size)):
            return None
        return data

    try:
        user, owner = read(1), read(4)  # TokenUser, TokenOwner
        if user is None or owner is None:
            yield
            return
        user_sid = ct.c_void_p.from_buffer(user)
        owner_sid = ct.c_void_p.from_buffer(owner)
        size = ct.sizeof(ct.c_void_p)
        if advapi.EqualSid(user_sid, owner_sid) or not advapi.SetTokenInformation(
            token, 4, ct.byref(user_sid), size
        ):
            yield
            return
        try:
            yield
        finally:
            advapi.SetTokenInformation(token, 4, ct.byref(owner_sid), size)
    finally:
        kernel.CloseHandle(token)
