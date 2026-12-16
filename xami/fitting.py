"""Ajust d'un pic gaussià amb línia base constant."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import curve_fit

# FWHM = 2 * sqrt(2 * ln 2) * sigma
FWHM_FACTOR = 2.0 * float(np.sqrt(2.0 * np.log(2.0)))


class FitError(RuntimeError):
    """Error en l'ajust gaussià del pic."""


@dataclass(frozen=True)
class FitResult:
    """Resultat de l'ajust ``y0 + amplitude * exp(-(x - mu)^2 / (2 * sigma^2))``."""

    y0: float
    amplitude: float
    mu: float
    sigma: float
    r_squared: float

    @property
    def peak_height(self) -> float:
        """Alçada del màxim de la funció ajustada (y0 + amplitud)."""
        return self.y0 + self.amplitude

    @property
    def fwhm(self) -> float:
        """Amplada a mitja alçada del pic ajustat."""
        return FWHM_FACTOR * abs(self.sigma)


def gaussian(x: np.ndarray, y0: float, amplitude: float, mu: float, sigma: float) -> np.ndarray:
    """Gaussiana amb línia base constant."""
    x = np.asarray(x, dtype=float)
    return y0 + amplitude * np.exp(-((x - mu) ** 2) / (2.0 * sigma**2))


def _initial_sigma(x: np.ndarray, y: np.ndarray, y0: float, amplitude: float) -> float:
    """Estima sigma a partir de l'amplada dels punts per damunt de mitja alçada."""
    span = float(np.ptp(x))
    half_height = y0 + 0.5 * amplitude
    above = x[y >= half_height]
    if above.size >= 2:
        sigma = float(np.ptp(above)) / FWHM_FACTOR
    else:
        sigma = span / 6.0
    # Evita valors inicials extrems que desestabilitzen l'optimitzador.
    return float(np.clip(sigma, span / 100.0, span / 2.0))


def fit_gaussian_peak(
    x: np.ndarray,
    y: np.ndarray,
    window: float | None = None,
) -> FitResult:
    """Ajusta una gaussiana amb línia base al pic principal de l'espectre.

    El pic es localitza inicialment pel màxim de les dades, però el valor
    retornat és el màxim de la funció ajustada (paràmetre ``mu`` i ``y0 + A``).

    Paràmetres
    ----------
    x, y:
        Longituds d'ona i absorbàncies.
    window:
        Amplada total opcional de la finestra d'ajust centrada al màxim brut.
        Si és ``None``, s'ajusta tot l'espectre.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.ndim != 1 or y.ndim != 1 or x.size != y.size:
        raise FitError("x i y han de ser vectors 1D de la mateixa longitud.")
    if x.size < 4:
        raise FitError("Calen com a mínim 4 punts per ajustar una gaussiana.")
    if not (np.all(np.isfinite(x)) and np.all(np.isfinite(y))):
        raise FitError("Les dades contenen valors no finits (NaN o infinit).")

    if window is not None:
        if not np.isfinite(window) or window <= 0:
            raise FitError("L'amplada de la finestra ha de ser un nombre positiu.")

    raw_index = int(np.argmax(y))
    x_raw_peak = float(x[raw_index])

    if window is None:
        mask = np.ones(x.size, dtype=bool)
    else:
        mask = np.abs(x - x_raw_peak) <= window / 2.0

    xw = x[mask]
    yw = y[mask]
    if xw.size < 4:
        raise FitError(
            f"La finestra de {window:g} conté només {xw.size} punts; calen com a mínim 4."
        )

    span = float(np.ptp(xw))
    if span == 0:
        raise FitError("La finestra d'ajust no té amplada en longitud d'ona.")
    if float(np.ptp(yw)) == 0:
        raise FitError("Les dades de la finestra són constants; no es pot ajustar un pic.")

    mu0 = float(xw[int(np.argmax(yw))])
    y0_0 = float(np.percentile(yw, 10.0))
    amplitude0 = float(yw.max() - y0_0)
    # Si el percentil 10 és per damunt del mínim, assegura una amplitud positiva.
    if amplitude0 <= 0:
        y0_0 = float(yw.min())
        amplitude0 = float(yw.max() - y0_0)
    if amplitude0 <= 0:
        raise FitError("No s'ha pogut estimar un pic positiu a les dades.")
    sigma0 = _initial_sigma(xw, yw, y0_0, amplitude0)

    p0 = [y0_0, amplitude0, mu0, sigma0]
    lower = [-np.inf, 0.0, float(xw.min()), span / 10_000.0]
    upper = [np.inf, np.inf, float(xw.max()), span * 2.0]

    try:
        popt, _ = curve_fit(
            gaussian,
            xw,
            yw,
            p0=p0,
            bounds=(lower, upper),
            maxfev=50_000,
        )
    except (RuntimeError, ValueError) as exc:
        raise FitError(f"No s'ha pogut ajustar la gaussiana: {exc}") from exc

    y0, amplitude, mu, sigma = (float(value) for value in popt)
    if not all(np.isfinite([y0, amplitude, mu, sigma])):
        raise FitError("L'ajust ha produït paràmetres no finits.")

    fitted = gaussian(xw, y0, amplitude, mu, sigma)
    ss_res = float(np.sum((yw - fitted) ** 2))
    ss_tot = float(np.sum((yw - np.mean(yw)) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0

    return FitResult(
        y0=y0,
        amplitude=amplitude,
        mu=mu,
        sigma=sigma,
        r_squared=r_squared,
    )
