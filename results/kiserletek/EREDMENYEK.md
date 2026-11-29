# Kísérleti eredmények

Automatikusan generálva: `python experiments/kiserletek.py` (2026-11-29 17:09, futásidő 83.0 s).

Véletlen szállítmányok: 240 perc, átlagosan óránként 0.5 ajtónyitás (0.5–2.0 perc), 30% eséllyel kompresszorhiba. Valódi határ: 12 °C·perc. Késés: a riasztás ideje mínusz a valódi megszakadás ideje (negatív: előbb szólt). 95% CI: az arányokra Wilson-intervallum, az átlagra és a mediánra percentilis-bootstrap (2000 újramintavétel).

## 1. Érzékenység: a halmozott szabály mért határa (500 szállítmány)

![](1_erzekenyseg.png)

| mért határ | téves / szállítmány | téves riasztást kapott szállítmány | észlelt | késés medián [perc] | késés max [perc] | ≤ 120 s | ≤ 120 s, 95% CI |
|---|---|---|---|---|---|---|---|
| 5 | 0.17 | 17% | 100% | -4.1 | -0.9 | 100% | 98–100% |
| 6 | 0.12 | 12% | 100% | -3.4 | -0.7 | 100% | 98–100% |
| 7 | 0.10 | 10% | 100% | -2.8 | -0.4 | 100% | 98–100% |
| 8 | 0.07 | 7% | 100% | -2.2 | -0.2 | 100% | 98–100% |
| 9 | 0.05 | 5% | 100% | -1.6 | +0.1 | 100% | 98–100% |
| 10 | 0.03 | 3% | 100% | -1.1 | +0.8 | 100% | 98–100% |
| 11 | 0.01 | 1% | 99% | -0.6 | +1.4 | 99% | 96–100% |
| 12 | 0.00 | 0% | 98% | -0.1 | +2.3 | 97% | 94–99% |
| 13 | 0.00 | 0% | 97% | +0.4 | +7.7 | 94% | 90–97% |
| 14 | 0.00 | 0% | 95% | +0.8 | +8.8 | 91% | 86–94% |
| 15 | 0.00 | 0% | 94% | +1.1 | +10.0 | 83% | 77–88% |
| 17.5 | 0.00 | 0% | 92% | +2.1 | +74.2 | 38% | 32–46% |
| 20 | 0.00 | 0% | 90% | +3.0 | +77.1 | 4% | 2–8% |


Ajánlott mért határ: **12 °C·perc** (a legnagyobb, amelynél a valódi megszakadások legalább 95%-a 120 s-on belül jelezve van).

## 2. Összehasonlítás (500 szállítmány)

![](2_osszehasonlitas.png)

| változat | téves / szállítmány (95% CI) | téves riasztást kapott szállítmány (95% CI) | észlelt | késés medián [perc] (95% CI) | késés max [perc] | ≤ 120 s (95% CI) |
|---|---|---|---|---|---|---|
| Küszöbszabály (8 °C) | 3.09 (2.862–3.348) | 77% (73–80%) | 100% | -8.1 (-8.4…-7.8) | +0.9 | 100% (98–100%) |
| Halmozott, határ 15 (ráhagyás nélkül) | 0.00 (0.000–0.000) | 0% (0–1%) | 94% | +1.1 (+1.1…+1.3) | +10.0 | 83% (77–88%) |
| Halmozott, mért határ 12 (beállított) | 0.00 (0.000–0.000) | 0% (0–1%) | 98% | -0.1 (-0.1…+0.0) | +2.3 | 97% (94–99%) |


## 3. Beavatkozás (166 kompresszorhibás szállítmány változatonként)

![](3_beavatkozas.png)

| változat | valódi megszakadás | megmentett (95% CI) | H medián | H max | parancs / szállítmány |
|---|---|---|---|---|---|
| nincs beavatkozás | 166 / 166 | 0% (0–2%) | 957.50 | 1792.17 | 0.00 |
| figyelmeztetés 30%-nál | 58 / 166 | 65% (57–72%) | 10.71 | 61.83 | 13.69 |
| figyelmeztetés 50%-nál | 81 / 166 | 51% (44–59%) | 14.40 | 66.70 | 12.76 |
| figyelmeztetés 70%-nál | 147 / 166 | 11% (8–17%) | 17.94 | 73.57 | 12.01 |


## 4. Robusztusság (166 szállítmány beállításonként)

![](4_robusztussag.png)

| paraméter | érték | szabály | téves / szállítmány | észlelt | késés p95 [perc] | ≤ 120 s |
|---|---|---|---|---|---|---|
| kiesesi_valoszinuseg | 0.0 | küszöb | 3.24 | 100% | -0.9 | 100% |
| kiesesi_valoszinuseg | 0.0 | halmozott 15 | 0.00 | 89% | +2.4 | 78% |
| kiesesi_valoszinuseg | 0.0 | halmozott 12 | 0.00 | 98% | +1.9 | 95% |
| kiesesi_valoszinuseg | 0.1 | küszöb | 2.86 | 100% | -1.0 | 100% |
| kiesesi_valoszinuseg | 0.1 | halmozott 15 | 0.00 | 89% | +2.1 | 84% |
| kiesesi_valoszinuseg | 0.1 | halmozott 12 | 0.00 | 98% | +1.9 | 95% |
| kiesesi_valoszinuseg | 0.2 | küszöb | 2.61 | 100% | -0.9 | 100% |
| kiesesi_valoszinuseg | 0.2 | halmozott 15 | 0.00 | 91% | +2.4 | 85% |
| kiesesi_valoszinuseg | 0.2 | halmozott 12 | 0.00 | 98% | +1.6 | 96% |
| kiesesi_valoszinuseg | 0.4 | küszöb | 2.07 | 100% | -0.7 | 100% |
| kiesesi_valoszinuseg | 0.4 | halmozott 15 | 0.00 | 91% | +2.6 | 78% |
| kiesesi_valoszinuseg | 0.4 | halmozott 12 | 0.00 | 98% | +1.5 | 95% |
| zaj_szoras_C | 0.1 | küszöb | 1.49 | 100% | -0.8 | 100% |
| zaj_szoras_C | 0.1 | halmozott 15 | 0.00 | 89% | +2.3 | 78% |
| zaj_szoras_C | 0.1 | halmozott 12 | 0.00 | 98% | +2.2 | 93% |
| zaj_szoras_C | 0.25 | küszöb | 3.24 | 100% | -0.9 | 100% |
| zaj_szoras_C | 0.25 | halmozott 15 | 0.00 | 89% | +2.4 | 78% |
| zaj_szoras_C | 0.25 | halmozott 12 | 0.00 | 98% | +1.9 | 95% |
| zaj_szoras_C | 0.5 | küszöb | 6.45 | 100% | -0.9 | 100% |
| zaj_szoras_C | 0.5 | halmozott 15 | 0.00 | 91% | +2.4 | 84% |
| zaj_szoras_C | 0.5 | halmozott 12 | 0.01 | 98% | +1.3 | 98% |
