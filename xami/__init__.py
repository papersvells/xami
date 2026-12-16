"""XAMI: anàlisi d'espectres UV-visible mitjançant l'ajust d'un pic gaussià."""

from .fitting import FitError, FitResult, fit_gaussian_peak, gaussian
from .io import Spectrum, SpectrumParseError, read_spectra, read_spectrum

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "FitError",
    "FitResult",
    "Spectrum",
    "SpectrumParseError",
    "fit_gaussian_peak",
    "gaussian",
    "read_spectra",
    "read_spectrum",
]
