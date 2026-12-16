"""Ajust d'un pic gaussià amb línia base lineal."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import curve_fit
from scipy.signal import find_peaks, peak_widths, savgol_filter

# FWHM = 2 * sqrt(2 * ln 2) * sigma
FWHM_FACTOR = 2.0 * float(np.sqrt(2.0 * np.log(2.0)))

# Objectiu de qualitat (R²) per a l'ajust automàtic.
R2_TARGET = 0.9999
# Cerca d'amplada de finestra: de 0.3 a 2 vegades l'amplada a mitja prominència.
_WINDOW_MIN_FACTOR = 0.3
_WINDOW_MAX_FACTOR = 2.0
_WINDOW_STEPS = 25
# Nombre mínim de punts que ha de contenir una finestra automàtica.
_MIN_WINDOW_POINTS = 10


class FitError(RuntimeError):
    """Error en l'ajust gaussià del pic."""


@dataclass(frozen=True)
class FitResult:
    """Resultat de l'ajust ``y0 + slope*(x - mu) + A*exp(-(x - mu)^2 / (2*sigma^2))``.

    ``y0`` és el valor de la línia base a la longitud d'ona del pic (``mu``) i
    ``baseline_slope`` és el pendent d'aquesta línia base.
    """

    y0: float
    amplitude: float
    mu: float
    sigma: float
    r_squared: float
    baseline_slope: float = 0.0

    @property
    def peak_height(self) -> float:
        """Alçada del màxim de la funció ajustada (y0 + amplitud)."""
        return self.y0 + self.amplitude

    @property
    def fwhm(self) -> float:
        """Amplada a mitja alçada del pic ajustat."""
        return FWHM_FACTOR * abs(self.sigma)


def gaussian(
    x: np.ndarray,
    y0: float,
    amplitude: float,
    mu: float,
    sigma: float,
    slope: float = 0.0,
) -> np.ndarray:
    """Gaussiana amb línia base lineal (constant si ``slope`` és 0)."""
    x = np.asarray(x, dtype=float)
    centered = x - mu
    baseline = y0 + slope * centered
    return baseline + amplitude * np.exp(-(centered**2) / (2.0 * sigma**2))


def _smooth(y: np.ndarray) -> np.ndarray:
    """Suavitza lleugerament la corba per detectar pics sense confondre el soroll."""
    n = y.size
    if n < 5:
        return y
    window = min(11, n if n % 2 == 1 else n - 1)
    if window < 5:
        return y
    return savgol_filter(y, window_length=window, polyorder=2)


def _detect_main_peak(x: np.ndarray, y: np.ndarray) -> tuple[float, float | None]:
    """Troba el pic local més prominent i estima l'amplada a mitja prominència.

    Retorna ``(x_pic, amplada)``. Si no hi ha cap màxim local, pren el màxim
    brut de les dades com a pic i retorna l'amplada com a ``None``.
    """
    smoothed = _smooth(y)
    peaks, properties = find_peaks(smoothed, prominence=0.0)
    if peaks.size == 0:
        return float(x[int(np.argmax(y))]), None

    main_index = int(np.argmax(properties["prominences"]))
    peak_index = int(peaks[main_index])
    peak_x = float(x[peak_index])

    width: float | None = None
    try:
        widths, _, left_ips, right_ips = peak_widths(
            smoothed, [peak_index], rel_height=0.5
        )
        left_x = float(np.interp(left_ips[0], np.arange(x.size), x))
        right_x = float(np.interp(right_ips[0], np.arange(x.size), x))
        width = right_x - left_x
    except (ValueError, IndexError):
        width = None

    if width is not None and (not np.isfinite(width) or width <= 0):
        width = None
    return peak_x, width


def _initial_sigma(
    x: np.ndarray,
    y: np.ndarray,
    y0: float,
    amplitude: float,
    sigma_hint: float | None,
) -> float:
    """Estima sigma a partir de l'amplada a mitja prominència o de la corba."""
    span = float(np.ptp(x))
    if sigma_hint is not None and np.isfinite(sigma_hint) and sigma_hint > 0:
        sigma = float(sigma_hint)
    else:
        half_height = y0 + 0.5 * amplitude
        above = x[y >= half_height]
        if above.size >= 2:
            sigma = float(np.ptp(above)) / FWHM_FACTOR
        else:
            sigma = span / 6.0
    # Evita valors inicials extrems que desestabilitzen l'optimitzador.
    return float(np.clip(sigma, span / 100.0, span / 2.0))


def _fit_window(
    xw: np.ndarray,
    yw: np.ndarray,
    sigma_hint: float | None = None,
) -> FitResult | None:
    """Ajusta el model gaussià amb línia base lineal dins d'una finestra."""
    span = float(np.ptp(xw))
    if span == 0 or float(np.ptp(yw)) == 0:
        return None

    peak_index = int(np.argmax(yw))
    peak_y = float(yw[peak_index])
    mu0 = float(xw[peak_index])

    # Línia base inicial: recta per mínims quadrats; si la gaussiana queda
    # negativa, es recorre a una base constant amb el percentil 10.
    try:
        slope0, intercept0 = np.polyfit(xw, yw, 1)
    except (ValueError, np.linalg.LinAlgError):
        slope0, intercept0 = 0.0, float(np.percentile(yw, 10.0))
    slope0 = float(slope0)
    y0_0 = float(intercept0 + slope0 * mu0)
    amplitude0 = peak_y - y0_0
    if amplitude0 <= 0:
        slope0 = 0.0
        y0_0 = float(np.percentile(yw, 10.0))
        amplitude0 = peak_y - y0_0
    if amplitude0 <= 0:
        return None

    sigma0 = _initial_sigma(xw, yw, y0_0, amplitude0, sigma_hint)
    p0 = [y0_0, amplitude0, mu0, sigma0, slope0]
    lower = [-np.inf, 0.0, float(xw.min()), span / 10_000.0, -np.inf]
    upper = [np.inf, np.inf, float(xw.max()), span * 2.0, np.inf]

    try:
        popt, _ = curve_fit(
            gaussian,
            xw,
            yw,
            p0=p0,
            bounds=(lower, upper),
            maxfev=50_000,
        )
    except (RuntimeError, ValueError):
        return None

    y0, amplitude, mu, sigma, slope = (float(value) for value in popt)
    if not all(np.isfinite([y0, amplitude, mu, sigma, slope])):
        return None

    fitted = gaussian(xw, y0, amplitude, mu, sigma, slope)
    ss_res = float(np.sum((yw - fitted) ** 2))
    ss_tot = float(np.sum((yw - np.mean(yw)) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0

    return FitResult(
        y0=y0,
        amplitude=amplitude,
        mu=mu,
        sigma=sigma,
        r_squared=r_squared,
        baseline_slope=slope,
    )


def _fit_auto_window(
    x: np.ndarray,
    y: np.ndarray,
    peak_x: float,
    width: float | None,
) -> FitResult:
    """Ajusta el pic dins la millor finestra automàtica al seu voltant.

    Prova diverses amplades de finestra (de 0.3 a 2 vegades l'amplada a mitja
    prominència del pic) i es queda amb l'ajust de R² més alt. Si algun arriba
    a ``R2_TARGET`` (0.9999) també serà el millor; si cap hi arriba, es pren
    igualment el millor ajust disponible.
    """
    total_span = float(np.ptp(x))
    if width is None or not np.isfinite(width) or width <= 0:
        width = total_span / 6.0

    distances = np.sort(np.abs(x - peak_x))
    # Radi mínim per incloure prou punts per a un ajust estable.
    min_points_half = float(distances[min(_MIN_WINDOW_POINTS - 1, x.size - 1)])
    min_half = max(min_points_half, _WINDOW_MIN_FACTOR * width)
    max_half = min(total_span / 2.0, max(_WINDOW_MAX_FACTOR * width, min_half))
    if max_half < min_half:
        max_half = min_half
    half_widths = np.linspace(min_half, max_half, _WINDOW_STEPS)
    sigma_hint = width / FWHM_FACTOR

    best: FitResult | None = None
    for half_width in half_widths:
        mask = np.abs(x - peak_x) <= half_width
        if int(mask.sum()) < 4:
            continue
        result = _fit_window(x[mask], y[mask], sigma_hint=sigma_hint)
        if result is not None and (
            best is None or result.r_squared > best.r_squared
        ):
            best = result

    if best is None:
        raise FitError("No s'ha pogut ajustar la gaussiana al pic principal.")
    return best


def fit_gaussian_peak(
    x: np.ndarray,
    y: np.ndarray,
    window: float | None = None,
) -> FitResult:
    """Ajusta una gaussiana amb línia base lineal al pic principal de l'espectre.

    El pic es localitza automàticament (màxim local més prominent de la corba
    suavitzada) i l'ajust es fa només a la millor regió que l'envolta, amb
    línia base lineal. El valor retornat és el màxim de la funció ajustada
    (``mu`` i ``y0 + A``).

    Paràmetres
    ----------
    x, y:
        Longituds d'ona i absorbàncies.
    window:
        Amplada total opcional de la finestra d'ajust centrada al pic detectat.
        Si és ``None``, es proven diverses amplades al voltant del pic i es tria
        la que dóna un R² més alt.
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

    # Ordena per longitud d'ona perquè la detecció de pics i les finestres
    # funcionin encara que les dades d'entrada no estiguin ordenades.
    order = np.argsort(x, kind="stable")
    x = x[order]
    y = y[order]

    if np.ptp(x) == 0:
        raise FitError("Tots els punts tenen la mateixa longitud d'ona.")
    if float(np.ptp(y)) == 0:
        raise FitError("Les dades són constants; no es pot ajustar un pic.")

    peak_x, width = _detect_main_peak(x, y)

    if window is None:
        return _fit_auto_window(x, y, peak_x, width)

    mask = np.abs(x - peak_x) <= window / 2.0
    xw = x[mask]
    yw = y[mask]
    if xw.size < 4:
        raise FitError(
            f"La finestra de {window:g} conté només {xw.size} punts; calen com a mínim 4."
        )
    if float(np.ptp(xw)) == 0:
        raise FitError("La finestra d'ajust no té amplada en longitud d'ona.")
    if float(np.ptp(yw)) == 0:
        raise FitError("Les dades de la finestra són constants; no es pot ajustar un pic.")

    sigma_hint = width / FWHM_FACTOR if width is not None else None
    result = _fit_window(xw, yw, sigma_hint=sigma_hint)
    if result is None:
        raise FitError("No s'ha pogut ajustar la gaussiana: el model no convergeix.")
    return result
