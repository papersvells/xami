from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from openpyxl import Workbook

matplotlib = pytest.importorskip("matplotlib")
matplotlib.use("Agg")

from xami import (
    FitError,
    SpectrumParseError,
    fit_gaussian_peak,
    gaussian,
    read_spectra,
    read_spectrum,
)
from xami.cli import main
from xami.plot import plot_fit, plot_fits

DATA_DIR = Path(__file__).parent / "data"


def _write_spectra_xlsx(path, blocks):
    """Crea un XLSX amb blocs de dues columnes: (nom, xs, ys)."""
    workbook = Workbook()
    worksheet = workbook.active
    for block_index, (name, xs, ys) in enumerate(blocks):
        first_col = block_index * 2
        worksheet.cell(row=1, column=first_col + 1, value=name)
        worksheet.cell(row=2, column=first_col + 1, value="Long.de onda (nm)")
        worksheet.cell(row=2, column=first_col + 2, value="Abs")
        for row_offset, (x, y) in enumerate(zip(xs, ys), start=3):
            worksheet.cell(row=row_offset, column=first_col + 1, value=float(x))
            worksheet.cell(row=row_offset, column=first_col + 2, value=float(y))
    workbook.save(path)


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
    assert result.baseline_slope == pytest.approx(0.0, abs=1e-6)


def test_fit_local_peak_with_sloped_baseline_and_uv_background():
    x = np.linspace(300.0, 800.0, 501)
    uv_background = 0.30 * np.exp(-(x - 300.0) / 45.0)
    linear_baseline = 0.16 - 0.0008 * (x - 525.0)
    peak = 0.23 * np.exp(-((x - 525.0) ** 2) / (2.0 * 28.0**2))
    y = uv_background + linear_baseline + peak

    result = fit_gaussian_peak(x, y)

    assert result.mu == pytest.approx(525.0, abs=2.0)
    assert result.sigma == pytest.approx(28.0, rel=0.1)
    assert result.y0 == pytest.approx(0.16, abs=0.02)
    assert result.baseline_slope == pytest.approx(-8e-4, abs=3e-4)
    assert result.r_squared > 0.9999


def test_fit_recovers_linear_baseline():
    x = np.linspace(200.0, 800.0, 301)
    y = gaussian(x, 0.12, 0.25, 525.0, 30.0, slope=-6e-4)

    result = fit_gaussian_peak(x, y)

    assert result.mu == pytest.approx(525.0, abs=1e-3)
    assert result.sigma == pytest.approx(30.0, rel=1e-3)
    assert result.y0 == pytest.approx(0.12, abs=1e-3)
    assert result.amplitude == pytest.approx(0.25, rel=1e-3)
    assert result.baseline_slope == pytest.approx(-6e-4, abs=1e-6)
    assert result.peak_height == pytest.approx(0.37, abs=1e-3)
    assert result.r_squared == pytest.approx(1.0, abs=1e-6)


def test_fit_auto_ignores_second_peak():
    x = np.linspace(200.0, 800.0, 601)
    main_peak = gaussian(x, y0=0.03, amplitude=1.0, mu=350.0, sigma=20.0)
    second_peak = gaussian(x, y0=0.0, amplitude=0.7, mu=600.0, sigma=30.0)
    y = main_peak + second_peak

    result = fit_gaussian_peak(x, y)

    assert result.mu == pytest.approx(350.0, abs=0.5)
    assert result.amplitude == pytest.approx(1.0, abs=0.02)
    assert result.sigma == pytest.approx(20.0, abs=1.0)
    assert result.r_squared > 0.9999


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


def test_read_xlsx_multiple_samples(tmp_path):
    path = tmp_path / "espectres.xlsx"
    _write_spectra_xlsx(
        path,
        [
            ("mostra 1", [500.0, 300.0, 400.0], [0.4, 0.1, 0.8]),
            ("mostra 2", [600.0, 400.0, 500.0], [0.2, 0.5, 0.9]),
        ],
    )

    spectra = read_spectra(path)

    assert [spectrum.name for spectrum in spectra] == ["mostra 1", "mostra 2"]
    np.testing.assert_allclose(spectra[0].x, [300.0, 400.0, 500.0])
    np.testing.assert_allclose(spectra[0].y, [0.1, 0.8, 0.4])
    np.testing.assert_allclose(spectra[1].x, [400.0, 500.0, 600.0])
    np.testing.assert_allclose(spectra[1].y, [0.5, 0.9, 0.2])

    # read_spectrum es manté compatible i retorna el primer espectre.
    x, y = read_spectrum(path)
    np.testing.assert_allclose(x, [300.0, 400.0, 500.0])
    np.testing.assert_allclose(y, [0.1, 0.8, 0.4])


def test_read_xlsx_changes_dimensions(tmp_path):
    path = tmp_path / "espectres.xlsx"
    xs = np.linspace(200.0, 800.0, 101)
    ys = gaussian(xs, 0.04, 0.75, 480.0, 30.0)
    _write_spectra_xlsx(
        path,
        [
            ("1_dil1:4", xs[::-1], ys[::-1]),
            ("2_dil1:4", xs[::-1], ys[::-1]),
        ],
    )

    spectra = read_spectra(path)

    assert [spectrum.name for spectrum in spectra] == ["1_dil1:4", "2_dil1:4"]
    for spectrum in spectra:
        np.testing.assert_allclose(spectrum.x, xs)
        np.testing.assert_allclose(spectrum.y, ys)


def test_read_xlsx_fallback_name_and_errors(tmp_path):
    path = tmp_path / "sense_nom.xlsx"
    workbook = Workbook()
    worksheet = workbook.active
    for row, (x, y) in enumerate([(500, 0.4), (400, 0.8), (300, 0.1)], start=1):
        worksheet.cell(row=row, column=1, value=x)
        worksheet.cell(row=row, column=2, value=y)
    workbook.save(path)

    spectra = read_spectra(path)
    assert len(spectra) == 1
    assert spectra[0].name == "A:B"

    too_short = tmp_path / "curt.xlsx"
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.cell(row=1, column=1, value=400)
    worksheet.cell(row=1, column=2, value=0.2)
    workbook.save(too_short)
    with pytest.raises(SpectrumParseError):
        read_spectra(too_short)

    corrupt = tmp_path / "corrupte.xlsx"
    corrupt.write_text("això no és un Excel", encoding="utf-8")
    with pytest.raises(SpectrumParseError):
        read_spectra(corrupt)

    with pytest.raises(SpectrumParseError):
        read_spectra(tmp_path / "no-existeix.xlsx")


def test_read_xls_multiple_samples():
    path = DATA_DIR / "espectre.xls"

    spectra = read_spectra(path)

    assert [spectrum.name for spectrum in spectra] == ["mostra A", "mostra B"]
    np.testing.assert_allclose(
        spectra[0].x, [300.0, 350.0, 400.0, 450.0, 500.0, 550.0]
    )
    np.testing.assert_allclose(
        spectra[0].y, [0.04, 0.10, 0.30, 0.62, 0.25, 0.06]
    )
    np.testing.assert_allclose(
        spectra[1].y, [0.05, 0.22, 0.72, 0.45, 0.18, 0.05]
    )


def test_cli_xlsx_all_samples_and_selection(tmp_path, capsys):
    x = np.linspace(200.0, 800.0, 121)
    y1 = gaussian(x, y0=0.04, amplitude=0.75, mu=480.0, sigma=30.0)
    y2 = gaussian(x, y0=0.03, amplitude=0.60, mu=520.0, sigma=25.0)
    path = tmp_path / "espectres.xlsx"
    _write_spectra_xlsx(
        path,
        [("primera", x[::-1], y1[::-1]), ("segona", x[::-1], y2[::-1])],
    )

    exit_code = main(["fit", str(path), "--no-plot"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Mostra: primera" in captured.out
    assert "Mostra: segona" in captured.out
    assert captured.out.count("Resultat de l'ajust gaussià") == 2
    assert "Longitud d'ona del pic (mu): 480.0000" in captured.out
    assert "Longitud d'ona del pic (mu): 520.0000" in captured.out
    assert "Pendent de la base (b):" in captured.out

    exit_code = main(["fit", str(path), "--no-plot", "--sample", "2"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Mostra: segona" in captured.out
    assert "Mostra: primera" not in captured.out

    exit_code = main(["fit", str(path), "--no-plot", "--sample", "primera"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Mostra: primera" in captured.out
    assert "Mostra: segona" not in captured.out

    exit_code = main(["fit", str(path), "--no-plot", "--sample", "1", "segona"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.count("Resultat de l'ajust gaussià") == 2

    exit_code = main(["fit", str(path), "--no-plot", "--sample", "3"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "La mostra 3 no existeix" in captured.err
    assert "primera" in captured.err

    exit_code = main(["fit", str(path), "--no-plot", "--sample", "inexistent"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "No s'ha trobat cap mostra amb el nom 'inexistent'" in captured.err

    png_path = tmp_path / "plots" / "combinat.png"
    exit_code = main(
        [
            "fit",
            str(path),
            "--sample",
            "primera",
            "segona",
            "-o",
            str(png_path),
            "--no-show",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 0
    assert png_path.exists() and png_path.stat().st_size > 0
    assert "Gràfic desat a:" in captured.out


def test_cli_sample_option_rejected_on_csv(tmp_path, capsys):
    path = tmp_path / "espectre.csv"
    path.write_text("400,0.2\n500,0.8\n600,0.3\n", encoding="utf-8")

    exit_code = main(["fit", str(path), "--no-plot", "--sample", "1"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "--sample" in captured.err


def test_plot_fits_combined(tmp_path):
    x = np.linspace(200.0, 800.0, 301)
    y1 = gaussian(x, 0.1, 0.8, 500.0, 40.0)
    y2 = gaussian(x, 0.05, 0.6, 350.0, 25.0)
    r1 = fit_gaussian_peak(x, y1)
    r2 = fit_gaussian_peak(x, y2)

    output = tmp_path / "combinat.png"
    fig = plot_fits(
        [("mostra 1", x, y1, r1), ("mostra 2", x, y2, r2)],
        output=output,
        show=False,
    )

    assert output.exists() and output.stat().st_size > 0
    assert fig.axes
    legend_texts = [text.get_text() for text in fig.axes[0].get_legend().get_texts()]
    assert legend_texts == ["mostra 1", "mostra 2"]
