# XAMI — Analitzador d'espectres UV-visible

XAMI llegeix un espectre UV-visible en format CSV i troba el pic principal
**ajustant una funció gaussiana a les dades** i calculant el màxim d'aquesta
funció. No es limita a retornar el punt més alt del CSV, de manera que el
resultat no queda afectat pel soroll experimental puntual.

## Instal·lació

El projecte requereix Python 3.10 o superior i les dependències `numpy`,
`scipy` i `matplotlib` (declarades a `pyproject.toml`).

```bash
# Dins del directori del projecte
pip install -e .
# o, amb uv:
uv pip install -e .
```

Si no es vol instal·lar el paquet, també es pot executar directament amb
`python -m xami` des de l'arrel del projecte (amb les dependències
disponibles).

## Ús

```bash
xami fit espectre.csv
xami fit espectre.csv --no-plot
xami fit espectre.csv --window 40
xami fit espectre.csv --window 150 -o resultat.png --no-show
python -m xami fit espectre.csv
```

### Opcions de `xami fit`

| Opció | Descripció |
| --- | --- |
| `spectrum` | Fitxer CSV de l'espectre (posicional i obligatori). |
| `--window AMPLADA` | Amplada total de la finestra d'ajust centrada al màxim brut, en les mateixes unitats que la longitud d'ona. Per defecte s'ajusta tot l'espectre. |
| `--no-plot` | No genera ni mostra el gràfic. |
| `-o`, `--output FITXER` | Desa el gràfic al fitxer indicat (PNG, PDF, SVG… segons l'extensió). No es pot combinar amb `--no-plot`. |
| `--no-show` | No obre la finestra del gràfic; útil juntament amb `--output`. |
| `--version` | Mostra la versió del programa. |

### Format d'entrada

- El fitxer ha de contenir dues columnes numèriques: **longitud d'ona** i
  **absorbància**.
- El separador es detecta automàticament entre coma (`,`), punt i coma (`;`)
  i tabulador.
- S'admeten capçaleres, línies de comentari que comencin per `#`, línies
  buides i fitxers amb BOM o codificació llatina.
- Si el separador no és la coma, s'admeten decimals amb coma (p. ex.
  `300,5;0,250`).
- Els punts s'ordenen per longitud d'ona abans de l'ajust.
- Calen com a mínim 3 punts numèrics.

Exemple de CSV:

```csv
Wavelength (nm),Absorbance
300,0.05
400,0.42
500,0.88
600,0.35
700,0.03
```

## Metodologia

1. **Lectura i preprocessament**: es llegeix el CSV, es descarten files no
   numèriques i valors no finits, i es ordenen els punts per longitud d'ona.
2. **Localització del pic**: es pren el màxim brut de les dades únicament com
   a punt de partida i, si s'ha indicat `--window`, per centrar la finestra
   d'ajust.
3. **Ajust**: dins la finestra seleccionada s'ajusta per mínims quadrats no
   lineals (`scipy.optimize.curve_fit`) el model gaussià amb línia base
   constant:

   ```text
   y(x) = y0 + A · exp(-(x - μ)² / (2σ²))
   ```

   amb les restriccions `A ≥ 0`, `σ > 0` i `μ` dins el rang de la finestra.
   Els valors inicials s'estimen a partir del màxim brut, del percentil 10 de
   les dades (línia base) i de l'amplada a mitja alçada.
4. **Resultat**: es calcula el màxim de la funció ajustada i la seva qualitat:
   - `μ`: longitud d'ona del pic segons l'ajust.
   - `y0 + A`: alçada del pic segons l'ajust.
   - `y0`: línia base.
   - `A`: amplitud del pic.
   - `σ`: desviació estàndard de la gaussiana.
   - `FWHM`: amplada a mitja alçada, `2·sqrt(2·ln 2)·σ ≈ 2.3548·σ`.
   - `R²`: coeficient de determinació de l'ajust dins la finestra.

## Sortida

Exemple de sortida per consola:

```text
Resultat de l'ajust gaussià
  Longitud d'ona del pic (mu): 480.0000
  Alçada del pic (y0 + A):     0.790000
  Línia base (y0):             0.040000
  Amplitud (A):                0.750000
  Sigma:                       30.0000
  FWHM:                        70.6446
  R²:                          1.000000
```

El gràfic mostra l'espectre experimental, la corba gaussiana ajustada i un
marcador al màxim de la funció ajustada amb la seva longitud d'ona i alçada.

## Estructura del projecte

```text
xami/
├── AGENTS.md
├── documentacio.md
├── pyproject.toml
├── xami/
│   ├── __init__.py
│   ├── __main__.py     # execució amb python -m xami
│   ├── io.py           # lectura i validació del CSV
│   ├── fitting.py      # model gaussià i ajust
│   ├── plot.py         # gràfic de l'espectre i l'ajust
│   └── cli.py          # interfície de línia d'ordres
└── tests/
    └── test_xami.py    # proves automatitzades
```

## Ús com a llibreria

```python
from xami import fit_gaussian_peak, read_spectrum

x, y = read_spectrum("espectre.csv")
result = fit_gaussian_peak(x, y, window=None)
print(result.mu, result.peak_height, result.r_squared)
```

## Proves

```bash
pytest
```

Les proves inclouen espectres sintètics (gaussiana exacta, gaussiana amb
soroll i espectre amb dos pics), lectura de diferents formats CSV, errors
d'entrada, gràfic i execució de la CLI.

## Limitacions

- S'ajusta un únic pic gaussià amb línia base constant.
- Si l'espectre té diversos pics, cal indicar `--window` per aïllar el pic
  d'interès.
- La qualitat de l'ajust es pot valorar amb `R²`; valors baixos indiquen que
  el model gaussià o la finestra no descriuen bé el pic.
