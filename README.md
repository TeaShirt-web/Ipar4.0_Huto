# Hűtőlánc-felügyelet MQTT-alapon

**Halmozott hőterhelés-számítás és a riasztási szabály igazolása szimulált szállítmányokon**

Ipar 4.0 Technológiák – megajánlott jegyes házi feladat
Kovács Attila Marcell (JIECIR), Mérnökinformatikus BSc, Széchenyi István Egyetem

## A projekt röviden

Egy hűtött szállítmány (2–8 °C) hőmérsékletét egy szimulált, zajos és késleltetett
érzékelő méri. A mérések MQTT-n jutnak el a feldolgozóhoz, amely a 8 °C feletti
túllépést °C·percben összegzi (halmozott hőterhelés), ebből dönt a hűtőlánc
megszakadásáról, riaszt, és szükség esetén tartalék hűtést kapcsol.

A vizsgált kérdés: az egyszerű, azonnali küszöbriasztáshoz képest mennyi téves
riasztást takarít meg a halmozott hőterhelésen alapuló szabály, és mennyi késés az ára.

## Állapot

| Rész | Tartalom | Állapot |
|---|---|---|
| 1 | Konfiguráció, hűtőkamra-modell, szenzormodell, forgatókönyvek, tesztek | ✅ kész |
| 2 | Publikáló → Mosquitto → feliratkozó (működő adatút) | ⏳ |
| 3 | Halmozott hőterhelés, riasztási szabályok, beavatkozás | ⏳ |
| 4 | Műszerfal | ⏳ |
| 5 | Kísérletek, mérések, grafikonok | ⏳ |
| 6 | SysML- és architektúraábrák | ⏳ |
| 7 | Műszaki jelentés, videó | ⏳ |

## Mappák

```
config/beallitasok.json   minden paraméter egy helyen (mértékegység a kulcsnévben)
src/hutolanc/
  beallitasok.py          a konfiguráció betöltése
  forgatokonyv.py         események: ajtónyitás, kompresszorhiba; véletlen szállítmányok
  kamra.py                a hűtőkamra fizikai modellje (CPS: fizikai komponens)
  szenzor.py              a hőmérő modellje: zaj, késés, felbontás, mintavétel, kiesés (jelátalakító)
  szimulacio.py           kamra + szenzor futtatása MQTT nélkül, CSV + grafikon
tests/                    pytest tesztek
results/                  mérési eredmények (CSV, PNG)
docs/                     témaválasztó adatlap, később ábrák és a jelentés
```

## Telepítés (Windows)

1. Python 3.9 vagy újabb kell (`python --version`).
2. A repó mappájában:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

## Futtatás

**Tesztek:**
```
python -m pytest -v
```

**Szimuláció MQTT nélkül** (valódi és mért hőmérséklet, grafikonnal):
```
set PYTHONPATH=src
python -m hutolanc.szimulacio normal --png
python -m hutolanc.szimulacio ajtonyitas --png
python -m hutolanc.szimulacio kompresszorhiba --png
```
PowerShellben az első sor helyett: `$env:PYTHONPATH="src"`.
Az eredmény a `results/szimulacio/` mappába kerül.

## Az adat eredete (1. rész)

| Jel | Mértékegység | Mintavétel | Forrás | Bizonytalanság |
|---|---|---|---|---|
| Valódi kamrahőmérséklet | °C | 1 s (szimulációs lépés) | `kamra.py` hőmodell | modellfeltételezés, nem mért |
| Mért hőmérséklet | °C, 0,1 °C felbontás | 10 s | `szenzor.py` | ±0,5 °C (≈2σ, σ = 0,25 °C), 60 s időállandó |

A modell kimondott feltételezései: a kamra és az áru egyetlen, egyenletes
hőmérsékletű tömeg; a kinti hőmérséklet állandó (20 °C); a hűtőteljesítmény
állandó; a termosztát 3 és 6 °C között kapcsol. Minden érték a
`config/beallitasok.json` fájlban állítható.

## Az 1. rész tesztjei

| Teszt | Elvárt viselkedés |
|---|---|
| Normál üzem | 3 órán át 2–8 °C között marad, a termosztát ciklizál |
| Ajtónyitás (2 perc) | 9–14 °C-os csúcs, 15 percen belül 8 °C alá áll vissza |
| Kompresszorhiba | monoton melegedés, 30 percen belül 8 °C felett, a kinti hőmérséklet alatt marad |
| Tartalék hűtés | kompresszorhibánál időben bekapcsolva 8 °C alatt tartja a kamrát |
| Szenzor: mintavétel | pontosan 10 s-onként, folytonos sorszámmal |
| Szenzor: zaj | átlag a valódi érték, szórás 0,25 °C |
| Szenzor: késés | ugrásra az időállandó alatt kb. 63%-ot követ |
| Szenzor: felbontás, kiesés | 0,1 °C-ra kerekít; kiesésnél a sorszám akkor is nő |
| Forgatókönyvek | véletlen szállítmányok ismételhetők, statisztikájuk a beállított |
