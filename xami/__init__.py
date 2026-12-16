"""XAMI: anàlisi d'espectres UV-visible mitjançant l'ajust d'un pic gaussià."""

from .fitting import FitError, FitResult, fit_gaussian_peak, gaussian
from .io import SpectrumParseError, read_spectrum

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "FitError",
    "FitResult",
    "SpectrumParseError",
    "fit_gaussian_peak",
    "gaussian",
    "read_spectrum",
]
