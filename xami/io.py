"""Lectura d'espectres UV-visible en format CSV."""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np


class SpectrumParseError(ValueError):
    """Error en llegir o interpretar un fitxer d'espectre."""


_DELIMITERS = (",", ";", "\t")


def _parse_number(cell: str, decimal_comma: bool) -> float | None:
    """Converteix una cel·la a float, o retorna None si no és un nombre."""
    text = cell.strip().strip('"').strip("'")
    if not text:
        return None
    text = text.replace("\u2212", "-")  # signe menys tipogràfic
    if decimal_comma:
        text = text.replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _parse_lines(lines: list[str], delimiter: str) -> tuple[list[float], list[float]]:
    """Extreu les dues primeres columnes numèriques amb un delimitador donat."""
    decimal_comma = delimiter != ","
    xs: list[float] = []
    ys: list[float] = []
    for row in csv.reader(lines, delimiter=delimiter):
        if not row or all(not cell.strip() for cell in row):
            continue
        if row[0].lstrip().startswith("#"):
            continue
        if len(row) < 2:
            continue
        x = _parse_number(row[0], decimal_comma)
        y = _parse_number(row[1], decimal_comma)
        if x is None or y is None:
            continue  # capçalera o fila no numèrica
        xs.append(x)
        ys.append(y)
    return xs, ys


def read_spectrum(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    """Llegeix un CSV d'espectre i retorna (longitud d'ona, absorbància).

    - Detecta el separador (coma, punt i coma o tabulador).
    - Admet capçaleres, línies de comentari amb ``#`` i línies buides.
    - Admet decimals amb coma quan el separador no és la coma.
    - Agafa la primera i la segona columna numèriques de cada fila.
    - Ordena els punts per longitud d'ona.
    """
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise SpectrumParseError(f"No existeix el fitxer: {path}") from exc
    except IsADirectoryError as exc:
        raise SpectrumParseError(f"El camí és un directori, no un fitxer: {path}") from exc
    except UnicodeDecodeError:
        try:
            text = path.read_text(encoding="latin-1")
        except OSError as exc:
            raise SpectrumParseError(f"No s'ha pogut llegir el fitxer: {path}") from exc
    except OSError as exc:
        raise SpectrumParseError(f"No s'ha pogut llegir el fitxer: {path}") from exc

    lines = text.splitlines()
    # Prova cada delimitador i queda't el que produeix més files numèriques
    # vàlides. Així un CSV amb punt i coma i decimals amb coma no es confon.
    xs: list[float] = []
    ys: list[float] = []
    for delimiter in _DELIMITERS:
        candidate_xs, candidate_ys = _parse_lines(lines, delimiter)
        if len(candidate_xs) > len(xs):
            xs, ys = candidate_xs, candidate_ys

    if len(xs) < 3:
        raise SpectrumParseError(
            f"Calen com a mínim 3 punts numèrics a dues columnes a {path}; "
            f"se n'han trobat {len(xs)}."
        )

    x_arr = np.asarray(xs, dtype=float)
    y_arr = np.asarray(ys, dtype=float)
    order = np.argsort(x_arr, kind="stable")
    x_arr = x_arr[order]
    y_arr = y_arr[order]

    if np.ptp(x_arr) == 0:
        raise SpectrumParseError("Tots els punts tenen la mateixa longitud d'ona.")

    return x_arr, y_arr
