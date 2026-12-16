"""Lectura d'espectres UV-visible en format CSV, XLS i XLSX."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np


class SpectrumParseError(ValueError):
    """Error en llegir o interpretar un fitxer d'espectre."""


@dataclass(frozen=True)
class Spectrum:
    """Un espectre amb el seu nom opcional i les dades (x, y)."""

    name: str | None
    x: np.ndarray
    y: np.ndarray


_DELIMITERS = (",", ";", "\t")
_SPREADSHEET_SUFFIXES = {".xls", ".xlsx"}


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


def _cell_number(value: Any) -> float | None:
    """Converteix el valor d'una cel·la d'Excel a float, o None si no és numèric."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str):
        number = _parse_number(value, decimal_comma=False)
        if number is None and "," in value and "." not in value:
            number = _parse_number(value, decimal_comma=True)
        return number
    return None


def _build_spectrum(
    name: str | None,
    xs: list[float],
    ys: list[float],
    source: str | Path,
) -> Spectrum:
    """Valida i ordena els punts d'un espectre."""
    if len(xs) < 3:
        raise SpectrumParseError(
            f"Calen com a mínim 3 punts numèrics a dues columnes a {source}; "
            f"se n'han trobat {len(xs)}."
        )

    x_arr = np.asarray(xs, dtype=float)
    y_arr = np.asarray(ys, dtype=float)
    order = np.argsort(x_arr, kind="stable")
    x_arr = x_arr[order]
    y_arr = y_arr[order]

    if np.ptp(x_arr) == 0:
        raise SpectrumParseError("Tots els punts tenen la mateixa longitud d'ona.")

    return Spectrum(name=name, x=x_arr, y=y_arr)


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


def _read_text_spectrum(path: Path) -> Spectrum:
    """Llegeix un fitxer de text (CSV/TSV) amb un sol espectre."""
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

    return _build_spectrum(None, xs, ys, path)


def _read_xlsx_rows(path: Path) -> list[list[Any]]:
    """Llegeix les files de la primera fulla d'un fitxer XLSX."""
    try:
        from openpyxl import load_workbook
    except ImportError as exc:  # pragma: no cover - dependència obligatòria
        raise SpectrumParseError(
            "Falta la dependència 'openpyxl' per llegir fitxers XLSX."
        ) from exc

    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        raise SpectrumParseError(f"No s'ha pogut obrir el fitxer XLSX {path}: {exc}") from exc

    try:
        if not workbook.worksheets:
            raise SpectrumParseError(f"El fitxer XLSX no conté cap fulla: {path}")
        worksheet = workbook.worksheets[0]
        return [list(row) for row in worksheet.iter_rows(values_only=True)]
    finally:
        workbook.close()


def _read_xls_rows(path: Path) -> list[list[Any]]:
    """Llegeix les files de la primera fulla d'un fitxer XLS."""
    try:
        import xlrd
    except ImportError as exc:  # pragma: no cover - dependència obligatòria
        raise SpectrumParseError("Falta la dependència 'xlrd' per llegir fitxers XLS.") from exc

    try:
        workbook = xlrd.open_workbook(str(path), on_demand=True)
    except Exception as exc:
        raise SpectrumParseError(f"No s'ha pogut obrir el fitxer XLS {path}: {exc}") from exc

    try:
        if workbook.nsheets == 0:
            raise SpectrumParseError(f"El fitxer XLS no conté cap fulla: {path}")
        sheet = workbook.sheet_by_index(0)
        return [sheet.row_values(row_index) for row_index in range(sheet.nrows)]
    finally:
        workbook.release_resources()


def _column_letters(index: int) -> str:
    """Converteix un índex de columna 0-based en lletres d'Excel (A, B, ..., AA)."""
    letters = ""
    number = index + 1
    while number:
        number, remainder = divmod(number - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _grid_cell(row: list[Any], column: int) -> Any:
    return row[column] if column < len(row) else None


def _find_block_label(rows: list[list[Any]], start_col: int, first_data_row: int) -> str | None:
    """Busca el nom de la mostra a la primera columna del bloc, sobre de les dades.

    Al format habitual, la fila de capçalera té text a les dues columnes
    (``Long.de onda (nm)`` i ``Abs``) i el nom de la mostra és l'última fila
    anterior amb text a la primera columna i la segona buida.
    """
    label: str | None = None
    for row_index in range(first_data_row):
        row = rows[row_index]
        value = _grid_cell(row, start_col)
        if not isinstance(value, str):
            continue
        text = value.strip()
        if not text:
            continue
        neighbour = _grid_cell(row, start_col + 1)
        neighbour_blank = neighbour is None or (
            isinstance(neighbour, str) and not neighbour.strip()
        )
        if neighbour_blank:
            label = text
    return label


def _spectra_from_grid(rows: list[list[Any]], path: Path) -> list[Spectrum]:
    """Extreu els blocs d'espectre (parelles de columnes) d'una graella Excel."""
    width = max((len(row) for row in rows), default=0)
    spectra: list[Spectrum] = []

    for start_col in range(0, width - 1, 2):
        column_pair = (
            f"{_column_letters(start_col)}:{_column_letters(start_col + 1)}"
        )
        xs: list[float] = []
        ys: list[float] = []
        first_data_row: int | None = None
        has_numeric_cells = False

        for row_index, row in enumerate(rows):
            raw_x = _grid_cell(row, start_col)
            raw_y = _grid_cell(row, start_col + 1)
            x = _cell_number(raw_x)
            y = _cell_number(raw_y)
            if x is not None or y is not None:
                has_numeric_cells = True
            if x is None or y is None:
                continue
            if first_data_row is None:
                first_data_row = row_index
            xs.append(x)
            ys.append(y)

        if not has_numeric_cells:
            continue  # parell de columnes buit

        if len(xs) < 3 or first_data_row is None:
            raise SpectrumParseError(
                f"El bloc de columnes {column_pair} a {path} només té {len(xs)} "
                "punts numèrics a dues columnes; calen com a mínim 3."
            )

        label = _find_block_label(rows, start_col, first_data_row)
        name = label if label is not None else column_pair
        spectra.append(_build_spectrum(name, xs, ys, path))

    if not spectra:
        raise SpectrumParseError(
            f"No s'ha trobat cap espectre vàlid (dues columnes numèriques amb com a "
            f"mínim 3 punts) a la primera fulla de {path}."
        )

    return spectra


def read_spectra(path: str | Path) -> list[Spectrum]:
    """Llegeix tots els espectres d'un fitxer CSV, XLS o XLSX.

    - Per a CSV/TSV, retorna un únic espectre sense nom (mateix comportament
      que ``read_spectrum``).
    - Per a XLS/XLSX, llegeix la primera fulla i detecta els blocs de dues
      columnes (longitud d'ona i absorbància). El nom de cada mostra es pren de
      la cel·la de text situada a sobre de les dades; si no n'hi ha, s'usa el
      parell de columnes (p. ex. ``A:B``).
    """
    path = Path(path)
    if path.suffix.lower() in _SPREADSHEET_SUFFIXES:
        if not path.exists():
            raise SpectrumParseError(f"No existeix el fitxer: {path}")
        if path.is_dir():
            raise SpectrumParseError(f"El camí és un directori, no un fitxer: {path}")
        if path.suffix.lower() == ".xlsx":
            rows = _read_xlsx_rows(path)
        else:
            rows = _read_xls_rows(path)
        return _spectra_from_grid(rows, path)

    return [_read_text_spectrum(path)]


def read_spectrum(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    """Llegeix un fitxer d'espectre i retorna (longitud d'ona, absorbància).

    Per a CSV/TSV admet separador coma, punt i coma o tabulador, capçaleres,
    comentaris amb ``#``, línies buides i decimals amb coma quan el separador no
    és la coma. Per a fulls XLS/XLSX retorna el primer espectre trobat; per
    obtenir-los tots, cal fer servir ``read_spectra``.
    """
    spectrum = read_spectra(path)[0]
    return spectrum.x, spectrum.y
