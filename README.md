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

Vrstni red: `01_podatki.ipynb` (ustvari vzorec) → `02_regresija.ipynb` in `03_klasifikacija.ipynb`
(poljuben vrstni red) → `04_testiranje.ipynb` (končni modeli) → `05_optimizacija.ipynb` →
`06_prazniki_in_delitev.ipynb`.
V VS Code izberite jedro `.venv`. Zvezka 02 in 03 potrebujeta vsak po nekaj minut (10 vzporednih procesov).

Aplikacija (po zvezkih 01–04) in poročilo:

```powershell
streamlit run app/app.py
python porocilo/make_report.py
```

## Glavni rezultat

Cilj: vsaj **95 % voženj z zamudo ≤ 5 min** z najmanjšim posegom. Izhodišče (testno obdobje) je 88,7 %.
Noben ukrep sam ne zadošča; najmanjša kombinacija, ki cilj doseže zanesljivo (konservativna ocena
z regresijskim modelom MLP):

1. zamuda ob odhodu z izhodiščne postaje največ 2 min,
2. sanacija voznega reda vlakov z ≥ 20 % zamud v zadnjih 28 dneh (19,5 % voženj),
3. +7 min vozne rezerve za te vlake.

Točnost 88,7 % → 95,3 % (95 % IZ 95,05–95,64 %), sigma nivo 2,71 → 3,18 (DPMO 112.950 → 46.600).
Cilj drži v vsakem mesecu; za cilj v vsakem tednu je treba ukrep razširiti na vlake z ≥ 15 % zamud
(četrtina voženj, 2,7 min/vožnjo). Polovica zamud nastane med vožnjo, 10 % vlakov povzroči 57 % zamud.

## Struktura

| Pot | Vsebina |
|---|---|
| `notebooks/01_podatki.ipynb` | skupni del: 1.1 izbor podatkov, 1.2 čiščenje, izpeljane spremenljivke, vzorec s časovno delitvijo, 1.3 opisna statistika |
| `notebooks/02_regresija.ipynb` | a) regresija (`arr_delay`): 1.4 bivariatna analiza, 1.5 izbor spremenljivk, 2.1–2.3 modeli, 10-fold CV in izbor treh najboljših |
| `notebooks/03_klasifikacija.ipynb` | b) klasifikacija (`late`): 1.4 bivariatna analiza, 1.5 izbor spremenljivk, 2.1–2.3 modeli, 10-fold CV in izbor treh najboljših |
| `notebooks/04_testiranje.ipynb` | 3. končni modeli na celotni učni množici, testna množica, bootstrap IZ |
| `notebooks/05_optimizacija.ipynb` | 5. vpliv spremenljivk, 6. simulacije, iskanje najmanjšega ukrepa za 95 %, kje nastajajo zamude, stabilnost po tednih in mesecih, 7. Six Sigma, 8. povzetek |
| `notebooks/06_prazniki_in_delitev.ipynb` | 6.8 vikendi in prazniki proti delavnikom, 6.9 ali se splača deliti dolge vožnje, 6.10 primerjava rešitev in izbira |
| `notebooks/skupno.py` | skupna koda za gradnjo modelov in metrike (zvezka 04, 05 in aplikacija) |
| `app/app.py` | 4. interaktivna aplikacija (Streamlit) |
| `porocilo/make_report.py` | ustvari končno poročilo `porocilo/Porocilo_VUI_zamude_vlakov.docx` |
| `data/processed/modeli/` | izhod zvezka 04: shranjeni končni modeli (`reg_1–3`, `cls_1–3`) |
| `data/raw/mmtis_zugfahrten.zip` | surovi podatki ÖBB |
| `data/processed/oebb_vzorec.csv` | izhod zvezka 01: 100.000 voženj, stolpec `split` = train/test |
| `data/processed/model_regresija.json`, `model_klasifikacija.json` | izhod zvezkov 02 in 03: izbrane spremenljivke, optimalni hiperparametri in izbor treh najboljših modelov |
| `data/processed/cv_*.csv`, `optimizacija_*.csv` | izhod zvezkov 02 in 03: metrike po pregibih in rezultati optimizacije |
| `SourceMaterial/` | navodila naloge in gradiva |
