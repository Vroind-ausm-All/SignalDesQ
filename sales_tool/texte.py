"""Mehrzahl in Texten des Servers (AP26) – Gegenstück zu uiCount in public/uikit.js."""


def mehrzahl(n, eins, viele):
    """mehrzahl(1, 'Firma', 'Firmen') → „1 Firma“, mehrzahl(3, …) → „3 Firmen“. Verb und Beiwort gehören mit in die Formen."""
    return f"{f'{n:g}' if isinstance(n, float) else n} {eins if n == 1 else viele}"
