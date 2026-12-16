"""Interfície de línia d'ordres de XAMI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .fitting import FitError, fit_gaussian_peak
from .io import SpectrumParseError, read_spectrum
from .plot import plot_fit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="xami",
        description="Ajusta una gaussiana al pic principal d'un espectre UV-visible en CSV.",
    )
    parser.add_argument("--version", action="version", version=f"xami {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)
    fit_parser = subparsers.add_parser(
        "fit",
        help="Llegeix un CSV, ajusta el pic principal i en mostra els resultats.",
        description=(
            "Llegeix un espectre CSV (longitud d'ona, absorbància), ajusta una gaussiana "
            "amb línia base al pic principal i retorna el màxim de la funció ajustada."
        ),
    )
    fit_parser.add_argument("spectrum", type=Path, help="Fitxer CSV de l'espectre.")
    fit_parser.add_argument(
        "--window",
        type=float,
        default=None,
        metavar="AMPLADA",
        help=(
            "Amplada total de la finestra d'ajust centrada al màxim brut, en les mateixes "
            "unitats que la longitud d'ona. Per defecte s'ajusta tot l'espectre."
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
        help="Desa el gràfic en aquest fitxer (PNG, PDF, SVG... segons l'extensió).",
    )
    fit_parser.add_argument(
        "--no-show",
        action="store_true",
        help="No obre la finestra del gràfic (útil juntament amb --output).",
    )
    return parser


def _print_result(result) -> None:
    print("Resultat de l'ajust gaussià")
    print(f"  Longitud d'ona del pic (mu): {result.mu:.4f}")
    print(f"  Alçada del pic (y0 + A):     {result.peak_height:.6f}")
    print(f"  Línia base (y0):             {result.y0:.6f}")
    print(f"  Amplitud (A):                {result.amplitude:.6f}")
    print(f"  Sigma:                       {result.sigma:.4f}")
    print(f"  FWHM:                        {result.fwhm:.4f}")
    print(f"  R²:                          {result.r_squared:.6f}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "fit":
        if args.no_plot and args.output is not None:
            parser.error("--output no es pot combinar amb --no-plot.")
        try:
            x, y = read_spectrum(args.spectrum)
            result = fit_gaussian_peak(x, y, window=args.window)
        except (SpectrumParseError, FitError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        _print_result(result)

        if not args.no_plot:
            try:
                plot_fit(
                    x,
                    y,
                    result,
                    output=args.output,
                    show=not args.no_show,
                )
            except OSError as exc:
                print(f"Error en desar el gràfic: {exc}", file=sys.stderr)
                return 1
            if args.output is not None:
                print(f"Gràfic desat a: {args.output}")
        return 0

    parser.error(f"Ordre desconeguda: {args.command}")
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
