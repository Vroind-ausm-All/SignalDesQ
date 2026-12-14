"""Gemeinsames Aufräumen für Tests mit temporärer Datenbank.

Recherche-Worker fragen ihre Datenbank noch einige Sekunden nach dem letzten Auftrag ab. Unter Windows lässt sich eine
geöffnete Datei nicht löschen – der Test scheitert dann beim Aufräumen, je nach Zeitpunkt mal hier, mal dort.
Deshalb: erst alle Worker beenden, dann löschen; eine eben geschlossene Datei gibt Windows manchmal erst kurz darauf frei.

Unter Linux zeigt sich derselbe Wettlauf anders: Ein Anfrage- oder Hintergrund-Thread öffnet die Datenbank noch einmal,
während gelöscht wird, und legt dabei die SQLite-Begleitdateien (-wal/-shm) neu an – das Löschen endet dann mit
„Directory not empty“ (gesehen im CI-Lauf von 2.0.0-dev20). Auch das wird kurz abgewartet und wiederholt.
"""
import errno
import gc
import time

# ENOTDIR: Python 3.10 unter Windows – ist die Datei noch gesperrt, versucht tempfile sie wie einen Ordner zu löschen und
# meldet „NotADirectoryError: [WinError 267]“ statt PermissionError (gesehen im CI-Lauf von 2.0.0-dev38, test_sprintB_sweep).
RETRY_ERRNOS = {errno.ENOTEMPTY, errno.EEXIST, errno.ENOTDIR}


def cleanup_tmp(tmp, attempts=40, pause=0.25):
    from sales_tool.research import jobs
    if not jobs.stop_all_workers():  # langsamer Windows-Runner: ein Schritt läuft noch – zu Ende laufen lassen statt mitlöschen
        jobs.stop_all_workers(timeout=30)
    for attempt in range(attempts):
        try:
            tmp.cleanup()
            return
        except OSError as exc:  # PermissionError (Windows) oder ENOTEMPTY (Linux/macOS)
            if not isinstance(exc, PermissionError) and exc.errno not in RETRY_ERRNOS:
                raise
            if attempt == attempts - 1:
                raise
            # Windows gibt eine Datei erst frei, wenn das letzte Handle zu ist. Verbindungen, die nur noch in einem
            # Referenzzyklus hängen (z. B. über einen gefangenen Fehler), schließt erst die Speicherbereinigung.
            gc.collect()
            time.sleep(pause)
