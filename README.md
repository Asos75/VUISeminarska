# VUISeminarska – zamude vlakov ÖBB

Seminarska naloga pri predmetu VUI: celovita podatkovna analiza in optimizacija procesa na podatkih
o vožnjah potniških vlakov v Avstriji.

- **a) regresija:** zamuda ob prihodu na ciljno točko (min)
- **b) klasifikacija:** zamuda > 5 min (definicija točnosti ÖBB)

## Podatki

- Vir: ÖBB-Infrastruktur AG, *Zuglaufdaten* (MMTIS, EU 2024/490):
  <https://data.oebb.at/de/datensaetze~datenbereitstellung_delegierte_verordnung_eu_2024-490~>
- Licenca: CC BY 3.0 AT (dovoljena je redistribucija z navedbo vira). *Datenquelle: ÖBB-Infrastruktur AG.*
- Surovi podatki so v repozitoriju: `data/raw/mmtis_zugfahrten.zip` (vir „Zuglaufdaten (CSV)“,
  53 tedenskih datotek, 17. 11. 2025 – 22. 11. 2026). Obdelane datoteke v `data/processed/` niso v
  repozitoriju, ker jih ustvari zvezek 01.

## Zagon (Windows, PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
jupyter notebook
```

Najprej zaženite `01_podatki.ipynb` (ustvari vzorec), nato v poljubnem vrstnem redu
`02_regresija.ipynb` in `03_klasifikacija.ipynb`. V VS Code izberite jedro `.venv`.
Zvezka 02 in 03 potrebujeta vsak po nekaj minut (uporabljata 10 vzporednih procesov).

## Struktura

| Pot | Vsebina |
|---|---|
| `notebooks/01_podatki.ipynb` | skupni del: 1.1 izbor podatkov, 1.2 čiščenje, izpeljane spremenljivke, vzorec s časovno delitvijo, 1.3 opisna statistika |
| `notebooks/02_regresija.ipynb` | a) regresija (`arr_delay`): 1.4 bivariatna analiza, 1.5 izbor spremenljivk, 2.1–2.3 modeli, 10-fold CV in izbor treh najboljših |
| `notebooks/03_klasifikacija.ipynb` | b) klasifikacija (`late`): 1.4 bivariatna analiza, 1.5 izbor spremenljivk, 2.1–2.3 modeli, 10-fold CV in izbor treh najboljših |
| `data/raw/mmtis_zugfahrten.zip` | surovi podatki ÖBB |
| `data/processed/oebb_vzorec.csv` | izhod zvezka 01: 100.000 voženj, stolpec `split` = train/test |
| `data/processed/model_regresija.json`, `model_klasifikacija.json` | izhod zvezkov 02 in 03: izbrane spremenljivke, optimalni hiperparametri in izbor treh najboljših modelov |
| `data/processed/cv_*.csv`, `optimizacija_*.csv` | izhod zvezkov 02 in 03: metrike po pregibih in rezultati optimizacije |
| `SourceMaterial/` | navodila naloge in gradiva |
