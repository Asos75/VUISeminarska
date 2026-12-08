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

Zvezke zaženite po vrsti (01 → 02). V VS Code izberite jedro `.venv`.

## Struktura

| Pot | Vsebina |
|---|---|
| `notebooks/01_priprava_podatkov.ipynb` | 1.1 izbor podatkov, 1.2 čiščenje, izpeljane spremenljivke, vzorec in časovna delitev |
| `notebooks/02_osnovna_analiza.ipynb` | 1.3 opisna statistika, 1.4 bivariatna analiza, 1.5 izbor spremenljivk (ločeno za regresijo in klasifikacijo) |
| `data/raw/mmtis_zugfahrten.zip` | surovi podatki ÖBB |
| `data/processed/oebb_vzorec.csv` | izhod zvezka 01: 100.000 voženj, stolpec `split` = train/test |
| `data/processed/izbrane_spremenljivke.json` | izhod zvezka 02: izbrane spremenljivke za regresijo in klasifikacijo |
| `SourceMaterial/` | navodila naloge in gradiva |
