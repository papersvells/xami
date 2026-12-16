from __future__ import annotations

import numpy as np
import pytest

matplotlib = pytest.importorskip("matplotlib")
matplotlib.use("Agg")

from xami import FitError, SpectrumParseError, fit_gaussian_peak, gaussian, read_spectrum
from xami.cli import main
from xami.plot import plot_fit


def test_fit_recovers_exact_gaussian():
    x = np.linspace(200.0, 800.0, 601)
    y = gaussian(x, y0=0.05, amplitude=0.8, mu=500.0, sigma=35.0)

    result = fit_gaussian_peak(x, y)

    assert result.mu == pytest.approx(500.0, abs=1e-3)
    assert result.amplitude == pytest.approx(0.8, rel=1e-3)
    assert result.sigma == pytest.approx(35.0, rel=1e-3)
    assert result.y0 == pytest.approx(0.05, abs=1e-3)
    assert result.peak_height == pytest.approx(0.85, abs=1e-3)
    assert result.fwhm == pytest.approx(35.0 * 2.354820045, rel=1e-3)
    assert result.r_squared == pytest.approx(1.0, abs=1e-6)


def test_fit_returns_fitted_peak_not_raw_max_with_noise():
    rng = np.random.default_rng(1234)
    x = np.linspace(200.0, 800.0, 1201)
    y = gaussian(x, y0=0.02, amplitude=0.9, mu=420.0, sigma=25.0)
    y = y + rng.normal(0.0, 0.004, size=x.size)

    raw_peak_x = x[np.argmax(y)]
    result = fit_gaussian_peak(x, y)

    assert result.mu == pytest.approx(420.0, abs=0.5)
    assert result.peak_height == pytest.approx(0.92, abs=0.01)
    assert result.r_squared > 0.995
    # El resultat prové de la funció ajustada, no del punt més alt de les dades.
    assert result.peak_height < float(y.max())
    assert abs(result.mu - 420.0) <= abs(raw_peak_x - 420.0) + 0.5


def test_fit_with_window_isolates_main_peak():
    x = np.linspace(200.0, 800.0, 1201)
    main_peak = gaussian(x, y0=0.03, amplitude=1.0, mu=350.0, sigma=20.0)
    second_peak = gaussian(x, y0=0.0, amplitude=0.7, mu=600.0, sigma=30.0)
    y = main_peak + second_peak

    result = fit_gaussian_peak(x, y, window=150.0)

    assert result.mu == pytest.approx(350.0, abs=0.5)
    assert result.amplitude == pytest.approx(1.0, abs=0.02)
    assert result.sigma == pytest.approx(20.0, abs=1.0)
    assert result.r_squared > 0.999


def test_fit_rejects_bad_input():
    x = np.linspace(200.0, 800.0, 100)
    with pytest.raises(FitError):
        fit_gaussian_peak(x, np.full_like(x, 0.5))
    with pytest.raises(FitError):
        fit_gaussian_peak(x, np.ones(x.size), window=-1.0)
    with pytest.raises(FitError):
        fit_gaussian_peak(x, np.ones(x.size), window=0.1)
    with pytest.raises(FitError):
        fit_gaussian_peak(x[:3], np.ones(3))


def test_read_csv_comma_with_header(tmp_path):
    path = tmp_path / "espectre.csv"
    path.write_text(
        "Wavelength (nm),Absorbance\n"
        "500,0.4\n"
        "300,0.1\n"
        "400,0.8\n",
        encoding="utf-8",
    )

    x, y = read_spectrum(path)

    np.testing.assert_allclose(x, [300.0, 400.0, 500.0])
    np.testing.assert_allclose(y, [0.1, 0.8, 0.4])


def test_read_csv_semicolon_and_decimal_comma(tmp_path):
    path = tmp_path / "espectre.csv"
    path.write_text(
        "Longitud;Absorbància\n"
        "# comentari\n"
        "200,5;0,010\n"
        "250,0;0,250\n"
        "300,5;0,900\n"
        "350,0;0,100\n",
        encoding="utf-8",
    )

    x, y = read_spectrum(path)

    np.testing.assert_allclose(x, [200.5, 250.0, 300.5, 350.0])
    np.testing.assert_allclose(y, [0.01, 0.25, 0.9, 0.1])


def test_read_csv_tab_and_errors(tmp_path):
    path = tmp_path / "espectre.txt"
    path.write_text("400\t0.2\n500\t0.8\n600\t0.3\n", encoding="utf-8")
    x, y = read_spectrum(path)
    np.testing.assert_allclose(x, [400.0, 500.0, 600.0])
    np.testing.assert_allclose(y, [0.2, 0.8, 0.3])

    too_short = tmp_path / "curt.csv"
    too_short.write_text("x,y\n400,0.2\n", encoding="utf-8")
    with pytest.raises(SpectrumParseError):
        read_spectrum(too_short)

    with pytest.raises(SpectrumParseError):
        read_spectrum(tmp_path / "no-existeix.csv")


def test_cli_fit_and_plot_output(tmp_path, capsys):
    x = np.linspace(200.0, 800.0, 601)
    y = gaussian(x, y0=0.04, amplitude=0.75, mu=480.0, sigma=30.0)
    csv_path = tmp_path / "espectre.csv"
    np.savetxt(csv_path, np.column_stack([x, y]), delimiter=",", header="x,y", comments="")

    exit_code = main(["fit", str(csv_path), "--no-plot"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Longitud d'ona del pic (mu): 480.0000" in captured.out
    assert "R²:" in captured.out

    png_path = tmp_path / "plots" / "ajust.png"
    exit_code = main(
        ["fit", str(csv_path), "-o", str(png_path), "--no-show"]
    )
    captured = capsys.readouterr()
    assert exit_code == 0
    assert png_path.exists() and png_path.stat().st_size > 0
    assert "Gràfic desat a:" in captured.out


def test_cli_reports_errors(tmp_path, capsys):
    bad = tmp_path / "dolent.csv"
    bad.write_text("x,y\n", encoding="utf-8")

    exit_code = main(["fit", str(bad), "--no-plot"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Error:" in captured.err


def test_plot_fit_returns_figure(tmp_path):
    x = np.linspace(200.0, 800.0, 301)
    y = gaussian(x, 0.1, 0.8, 500.0, 40.0)
    result = fit_gaussian_peak(x, y)

    output = tmp_path / "figura.png"
    fig = plot_fit(x, y, result, output=output, show=False)

    assert output.exists() and output.stat().st_size > 0
    assert fig.axes
