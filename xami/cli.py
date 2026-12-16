"""Interfície de línia d'ordres de XAMI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .fitting import FitError, FitResult, fit_gaussian_peak
from .io import Spectrum, SpectrumParseError, read_spectra
from .plot import plot_fit, plot_fits


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="xami",
        description=(
            "Ajusta una gaussiana al pic principal d'un espectre UV-visible "
            "en CSV, XLS o XLSX."
        ),
    )
    parser.add_argument("--version", action="version", version=f"xami {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)
    fit_parser = subparsers.add_parser(
        "fit",
        help="Llegeix un espectre (CSV, XLS o XLSX), ajusta el pic principal i en mostra els resultats.",
        description=(
            "Llegeix un espectre UV-visible (longitud d'ona, absorbància) en CSV, "
            "XLS o XLSX, ajusta una gaussiana amb línia base al pic principal i "
            "retorna el màxim de la funció ajustada."
        ),
    )
    fit_parser.add_argument(
        "spectrum",
        type=Path,
        help="Fitxer de l'espectre (CSV, TXT, XLS o XLSX).",
    )
    fit_parser.add_argument(
        "--sample",
        action="extend",
        nargs="+",
        default=None,
        metavar="MOSTRA",
        help=(
            "Mostra o mostres a analitzar, per número (1, 2, ...) o pel nom "
            "(p. ex. --sample 1 3 o --sample '1_dil1:4'). Per defecte "
            "s'analitzen totes les mostres del fitxer. Només s'aplica a fitxers "
            "amb diverses mostres."
        ),
    )
    fit_parser.add_argument(
        "--window",
        type=float,
        default=None,
        metavar="AMPLADA",
        help=(
            "Amplada total de la finestra d'ajust centrada al pic detectat, en les mateixes "
            "unitats que la longitud d'ona. Per defecte la finestra es determina "
            "automàticament a partir de la regió del pic."
        ),
    )
    fit_parser.add_argument(
        "--no-plot",
        action="store_true",
        help="No genera ni mostra el gràfic.",
    )
    fit_parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        metavar="FITXER",
        help=(
            "Desa el gràfic en aquest fitxer (PNG, PDF, SVG... segons l'extensió). "
            "Amb diverses mostres es desa un únic gràfic combinat."
        ),
    )
    fit_parser.add_argument(
        "--no-show",
        action="store_true",
        help="No obre la finestra del gràfic (útil juntament amb --output).",
    )
    return parser


def _format_result(result: FitResult) -> str:
    return "\n".join(
        [
            "Resultat de l'ajust gaussià",
            f"  Longitud d'ona del pic (mu): {result.mu:.4f}",
            f"  Alçada del pic (y0 + A):     {result.peak_height:.6f}",
            f"  Línia base al pic (y0):      {result.y0:.6f}",
            f"  Pendent de la base (b):      {result.baseline_slope:.6f}",
            f"  Amplitud (A):                {result.amplitude:.6f}",
            f"  Sigma:                       {result.sigma:.4f}",
            f"  FWHM:                        {result.fwhm:.4f}",
            f"  R²:                          {result.r_squared:.6f}",
        ]
    )


def _print_result(result: FitResult) -> None:
    print(_format_result(result))


def _available_samples(spectra: list[Spectrum]) -> str:
    return ", ".join(f"{index + 1}: {spectrum.name}" for index, spectrum in enumerate(spectra))


def _select_spectra(spectra: list[Spectrum], requested: list[str]) -> list[Spectrum]:
    """Selecciona espectres pel número (1-based) o pel nom exacte."""
    if len(spectra) == 1 and spectra[0].name is None:
        raise ValueError(
            "--sample només es pot utilitzar amb fitxers que continguin diverses mostres."
        )

    selected: list[Spectrum] = []
    for token in requested:
        token = token.strip()
        if not token:
            continue
        if token.isdigit():
            index = int(token)
            if not 1 <= index <= len(spectra):
                raise ValueError(
                    f"La mostra {token} no existeix; el fitxer en té {len(spectra)}. "
                    f"Mostres disponibles: {_available_samples(spectra)}."
                )
            chosen = spectra[index - 1]
        else:
            chosen = next(
                (spectrum for spectrum in spectra if spectrum.name == token), None
            )
            if chosen is None:
                raise ValueError(
                    f"No s'ha trobat cap mostra amb el nom '{token}'. "
                    f"Mostres disponibles: {_available_samples(spectra)}."
                )
        if all(chosen is not existing for existing in selected):
            selected.append(chosen)

    if not selected:
        raise ValueError("Cal indicar com a mínim una mostra amb --sample.")
    return selected


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "fit":
        if args.no_plot and args.output is not None:
            parser.error("--output no es pot combinar amb --no-plot.")

        try:
            spectra = read_spectra(args.spectrum)
        except SpectrumParseError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if args.sample is not None:
            try:
                selected = _select_spectra(spectra, args.sample)
            except ValueError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
        else:
            selected = spectra

        results: list[tuple[Spectrum, FitResult]] = []
        had_error = False
        for spectrum in selected:
            try:
                result = fit_gaussian_peak(
                    spectrum.x, spectrum.y, window=args.window
                )
            except FitError as exc:
                if spectrum.name is None:
                    print(f"Error: {exc}", file=sys.stderr)
                else:
                    print(
                        f"Error a la mostra '{spectrum.name}': {exc}",
                        file=sys.stderr,
                    )
                had_error = True
                continue
            results.append((spectrum, result))

        blocks: list[str] = []
        for spectrum, result in results:
            block = _format_result(result)
            if spectrum.name is not None:
                block = f"Mostra: {spectrum.name}\n{block}"
            blocks.append(block)
        if blocks:
            print("\n\n".join(blocks))

        if not args.no_plot and results:
            try:
                if len(results) == 1 and results[0][0].name is None:
                    spectrum, result = results[0]
                    plot_fit(
                        spectrum.x,
                        spectrum.y,
                        result,
                        output=args.output,
                        show=not args.no_show,
                    )
                else:
                    plot_fits(
                        [
                            (spectrum.name, spectrum.x, spectrum.y, result)
                            for spectrum, result in results
                        ],
                        output=args.output,
                        show=not args.no_show,
                    )
            except OSError as exc:
                print(f"Error en desar el gràfic: {exc}", file=sys.stderr)
                return 1
            if args.output is not None:
                print(f"Gràfic desat a: {args.output}")

        return 1 if had_error else 0

    parser.error(f"Ordre desconeguda: {args.command}")
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
