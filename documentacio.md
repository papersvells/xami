# XAMI — Analitzador d'espectres UV-visible

XAMI llegeix un espectre UV-visible en format CSV, XLS o XLSX i troba el pic
principal **ajustant una funció gaussiana a les dades** i calculant el màxim
d'aquesta funció. No es limita a retornar el punt més alt de les dades, de
manera que el resultat no queda afectat pel soroll experimental puntual.

Els fitxers XLS i XLSX poden contenir diverses mostres en paral·lel dins d'una
mateixa fulla; el programa les detecta totes i permet analitzar-les totes o
triar-ne una o diverses.

## Instal·lació

El projecte requereix Python 3.10 o superior i les dependències `numpy`,
`scipy`, `matplotlib`, `openpyxl` (per llegir XLSX) i `xlrd` (per llegir XLS)
(declarades a `pyproject.toml`).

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
xami fit espectres.xlsx
xami fit espectres.xlsx --sample 3 --no-plot
xami fit espectres.xlsx --sample 1 3 5 -o combinat.png --no-show
xami fit espectres.xlsx --sample "1_dil1:4"
xami fit espectres.xls --sample 2 --window 80
python -m xami fit espectre.csv
```

### Opcions de `xami fit`

| Opció | Descripció |
| --- | --- |
| `spectrum` | Fitxer de l'espectre (CSV, TXT, XLS o XLSX; posicional i obligatori). |
| `--sample MOSTRA...` | Mostra o mostres a analitzar, per número (1, 2, …) o pel nom exacte. Per defecte s'analitzen totes les mostres del fitxer. S'admeten diversos valors i repetir l'opció. Només s'aplica a fitxers amb diverses mostres. |
| `--window AMPLADA` | Amplada total de la finestra d'ajust centrada al pic detectat, en les mateixes unitats que la longitud d'ona. Per defecte la finestra es determina automàticament a partir de la regió del pic. |
| `--no-plot` | No genera ni mostra el gràfic. |
| `-o`, `--output FITXER` | Desa el gràfic al fitxer indicat (PNG, PDF, SVG… segons l'extensió). Amb diverses mostres es desa un únic gràfic combinat. No es pot combinar amb `--no-plot`. |
| `--no-show` | No obre la finestra del gràfic; útil juntament amb `--output`. |
| `--version` | Mostra la versió del programa. |

### Format d'entrada

#### Fitxers de text (CSV/TSV)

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

#### Fulls de càlcul (XLS/XLSX)

- Es llegeix la **primera fulla** del llibre.
- Cada espectre ocupa un **bloc de dues columnes consecutives** (`A:B`,
  `C:D`, `E:F`, …): la primera columna és la longitud d'ona i la segona
  l'absorbància.
- El nom de la mostra es pren de la cel·la de text situada a la primera
  columna del bloc, per sobre de les dades (normalment a la fila 1, just a
  sobre de la fila de capçaleres). Si no hi ha cap nom, s'usa el parell de
  columnes (p. ex. `A:B`).
- S'admeten files de capçalera i files no numèriques, que es descarten. Els
  punts s'ordenen per longitud d'ona i calen com a mínim 3 punts per bloc.
- Les cel·les amb fórmules es llegeixen amb el valor desat pel full de càlcul.

Exemple d'estructura (6 mostres en una fulla):

| | A | B | C | D | … | K | L |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `1_dil1:4` | | `2_dil1:4` | | … | `6_dil1:6` | |
| 2 | `Long.de onda (nm)` | `Abs` | `Long.de onda (nm)` | `Abs` | … | `Long.de onda (nm)` | `Abs` |
| 3 | 799.99 | 0.0114 | 799.99 | 0.0114 | … | 799.99 | 0.0143 |
| … | … | … | … | … | … | … | … |

En aquest exemple, `xami fit fitxer.xlsx` analitza les 6 mostres,
`--sample 3` analitza només `3_dil1:4` i `--sample 1 "6_dil1:6"` analitza la
primera i la sisena.

## Metodologia

1. **Lectura i preprocessament**: es llegeix el CSV/TSV o la primera fulla del
   fitxer XLS/XLSX, es descarten files no numèriques i valors no finits, i es
   ordenen els punts per longitud d'ona de cada espectre.
2. **Localització del pic**: la corba se suavitza lleugerament (Savitzky–Golay)
   i es busca el pic local més prominent amb `scipy.signal.find_peaks`. Així
   s'evita que el fons UV o el soroll arrosseguin l'ajust fora del pic. A partir
   de l'amplada del pic a mitja prominència es proven diverses amplades de
   finestra al seu voltant (de 0.3 a 2 vegades l'amplada a mitja prominència).
   Per a cada amplada s'ajusta el model i es tria la finestra amb el `R²` més
   alt; l'objectiu és assolir `R² ≥ 0.9999`, i si cap finestra hi arriba es
   queda igualment amb la de millor `R²`. Cada mostra té el seu propi pic
   detectat i la seva finestra. Si s'indica `--window`, aquesta finestra manual
   substitueix la automàtica i es centra al pic detectat.
3. **Ajust**: dins la finestra s'ajusta per mínims quadrats no lineals
   (`scipy.optimize.curve_fit`) el model gaussià amb línia base lineal:

   ```text
   y(x) = y0 + b · (x − μ) + A · exp(-(x - μ)² / (2σ²))
   ```

   on `b` és el pendent de la línia base, que permet absorbir el fons inclinat
   de l'espectre. Les restriccions són `A ≥ 0`, `σ > 0` i `μ` dins el rang de
   la finestra. Els valors inicials s'estimen a partir del màxim de la finestra,
   d'una recta de base ajustada a les dades del voltant del pic i de l'amplada
   del pic.
4. **Resultat**: es calcula el màxim de la funció ajustada i la seva qualitat:
   - `μ`: longitud d'ona del pic segons l'ajust.
   - `y0 + A`: alçada del pic segons l'ajust.
   - `y0`: valor de la línia base a la longitud d'ona del pic (`μ`).
   - `b`: pendent de la línia base (canvi de la base per unitat de longitud d'ona).
   - `A`: amplitud del pic.
   - `σ`: desviació estàndard de la gaussiana.
   - `FWHM`: amplada a mitja alçada, `2·sqrt(2·ln 2)·σ ≈ 2.3548·σ`.
   - `R²`: coeficient de determinació de l'ajust dins la finestra.

## Sortida

Amb un únic espectre (CSV o full amb una sola mostra sense nom), la sortida
per consola és:

```text
Resultat de l'ajust gaussià
  Longitud d'ona del pic (mu): 527.9019
  Alçada del pic (y0 + A):     0.377218
  Línia base al pic (y0):      0.187667
  Pendent de la base (b):      -0.000714
  Amplitud (A):                0.189551
  Sigma:                       24.8874
  FWHM:                        58.6055
  R²:                          0.999947
```

Amb diverses mostres, s'imprimeix un bloc de resultat individual per cada
mostra seleccionada, encapçalat amb el seu nom:

```text
Mostra: 0PEG
Resultat de l'ajust gaussià
  Longitud d'ona del pic (mu): 527.9019
  ...

Mostra: 50PEG
Resultat de l'ajust gaussià
  Longitud d'ona del pic (mu): 528.1944
  ...
```

El gràfic mostra l'espectre experimental, la corba gaussiana ajustada (amb la
seva línia base lineal) i un marcador al màxim de la funció ajustada amb la
seva longitud d'ona i alçada.
Amb diverses mostres es genera un **únic gràfic combinat**: cada mostra té un
color propi, la corba experimental es dibuixa més fina i translúcida,
l'ajust gaussià discontinu i més gruixut, i la llegenda identifica cada mostra.

Si una mostra no es pot ajustar, s'informa de l'error i es continua amb la
resta; el programa retorna un codi de sortida diferent de zero.

## Estructura del projecte

```text
xami/
├── AGENTS.md
├── documentacio.md
├── pyproject.toml
├── xami/
│   ├── __init__.py
│   ├── __main__.py     # execució amb python -m xami
│   ├── io.py           # lectura i validació de CSV, XLS i XLSX
│   ├── fitting.py      # model gaussià i ajust
│   ├── plot.py         # gràfic d'un o diversos espectres i ajustos
│   └── cli.py          # interfície de línia d'ordres
└── tests/
    ├── data/
    │   └── espectre.xls  # fitxer XLS petit per a les proves
    └── test_xami.py      # proves automatitzades
```

## Ús com a llibreria

Amb un espectre:

```python
from xami import fit_gaussian_peak, read_spectrum

x, y = read_spectrum("espectre.csv")
result = fit_gaussian_peak(x, y, window=None)
print(result.mu, result.peak_height, result.r_squared)
```

Amb tots els espectres d'un fitxer XLS/XLSX:

```python
from xami import fit_gaussian_peak, read_spectra

spectra = read_spectra("espectres.xlsx")
for spectrum in spectra:
    x, y = spectrum.x, spectrum.y
    result = fit_gaussian_peak(x, y)
    print(spectrum.name, result.mu, result.peak_height, result.r_squared)
```

`read_spectrum` també funciona amb XLS/XLSX i retorna el primer espectre del
fitxer.

## Proves

```bash
pytest
```

Les proves inclouen espectres sintètics (gaussiana exacta, gaussiana amb
soroll i espectre amb dos pics), lectura de diferents formats CSV, lectura de
fitxers XLSX i XLS amb diverses mostres, selecció de mostres, errors
d'entrada, gràfic individual i combinat i execució de la CLI.

## Limitacions

- Només es llegeix la primera fulla dels llibres XLS/XLSX.
- En XLS/XLSX els espectres han d'estar en blocs de dues columnes
  consecutives (longitud d'ona i absorbància); no s'admeten mostres en files
  ni columnes disperses.
- Pel que fa a l'ajust, se selecciona automàticament el pic local més
  prominent de cada espectre; `--window` només canvia l'amplada de la regió
  d'ajust al voltant d'aquest pic, no permet triar-ne un altre.
- S'ajusta un únic pic gaussià amb línia base lineal.
- La qualitat de l'ajust es pot valorar amb `R²`; valors baixos indiquen que
  el model gaussià o la finestra no descriuen bé el pic.
