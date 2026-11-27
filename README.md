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
| 2 | Publikáló → Mosquitto → feliratkozó (működő adatút) | ✅ kész |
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
  uzenet.py               az MQTT-üzenet formátuma és ellenőrzése, topicnevek
  mqtt_kliens.py          vékony réteg a paho-mqtt köré (1.x és 2.x is)
  publikalo.py            a szimulált mérések küldése MQTT-n, Last Will
  feldolgozo.py           feliratkozó: ellenőrzés, hézag, duplikátum, késleltetés, csend, CSV-napló
config/mosquitto.conf     broker-beállítás (1883: programok, 9001: WebSocket a műszerfalnak)
scripts/inditas.bat       broker + feldolgozó + publikáló indítása három ablakban (Windows)
tests/                    pytest tesztek (al_broker.py: memóriában futó ál-broker a tesztekhez)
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
A `tests/test_vegpont.py` csak akkor fut le, ha a gépen fut a Mosquitto (különben kihagyja).

**Szimuláció MQTT nélkül** (valódi és mért hőmérséklet, grafikonnal):
```
set PYTHONPATH=src
python -m hutolanc.szimulacio normal --png
python -m hutolanc.szimulacio ajtonyitas --png
python -m hutolanc.szimulacio kompresszorhiba --png
```
PowerShellben az első sor helyett: `$env:PYTHONPATH="src"`.
Az eredmény a `results/szimulacio/` mappába kerül.

## MQTT-adatút (2. rész)

```
szimulált kamra → szenzor → publikáló ──MQTT──> Mosquitto ──MQTT──> feldolgozó → CSV-napló
                                                     └──WebSocket──> műszerfal (4. rész)
```

**Topicok**

| Topic | Tartalom | QoS | Megőrzött |
|---|---|---|---|
| `hutolanc/<szallitmany>/homerseklet` | mérés (JSON) | 1 | nem |
| `hutolanc/<szallitmany>/allapot` | `online` / `offline` (Last Will) | 1 | igen |
| `hutolanc/<szallitmany>/riasztas` | riasztás (3. rész) | 1 | – |
| `hutolanc/<szallitmany>/parancs` | beavatkozás (3. rész) | 1 | – |

**Egy mérési üzenet:**
```json
{"v": 1, "szallitmany": "kamion1", "szenzor": "T1-hatso", "sorszam": 42,
 "szim_ido_s": 420.0, "kuldes_ido": 1764260000.123, "homerseklet": 5.3,
 "mertekegyseg": "°C", "pontossag_C": 0.5, "mintavetel_s": 10.0}
```
A sorszámból az üzenetvesztés, a küldési időbélyegből a késleltetés mérhető.
A QoS 1 miatt egy üzenet duplán is megérkezhet; a feldolgozó a sorszám alapján kiszűri.

**A Mosquitto telepítése (Windows):**
1. Letöltés: https://mosquitto.org/download/ (64 bites Windows-telepítő), telepítés alapbeállításokkal.
2. A telepítő Windows-szolgáltatásként is elindíthatja a brokert. Ez a 1883-as porton
   fut, de WebSocket nélkül. Állítsd le (rendszergazdai parancssorban: `net stop mosquitto`),
   és indítsd a projekt saját beállításával:
   ```
   "C:\Program Files\mosquitto\mosquitto.exe" -c config\mosquitto.conf -v
   ```

**Indítás egy paranccsal** (a repó gyökeréből):
```
scripts\inditas.bat ajtonyitas 1
```
Három ablak nyílik: broker, feldolgozó, publikáló. Az első paraméter a forgatókönyv
(`normal`, `ajtonyitas`, `kompresszorhiba`), a második a gyorsítás (1 = valós idő,
10 s-onként egy mérés).

**Indítás kézzel** (három külön ablakban, mindegyikben előbb `set PYTHONPATH=src`):
```
"C:\Program Files\mosquitto\mosquitto.exe" -c config\mosquitto.conf -v
python -m hutolanc.feldolgozo
python -m hutolanc.publikalo --forgatokonyv kompresszorhiba --gyorsitas 10
```
A publikáló hasznos kapcsolói: `--kieses 0.1` (10% szenzorkiesés), `--szallitmany kamion2`.
A feldolgozót Ctrl+C-vel leállítva összesítést ír ki (fogadott, kimaradt, duplikált,
késleltetés min/medián/p95/p99/max), és a `results/futas/` mappába menti a naplót.

**Kipróbálható hibák:**
- a publikáló ablakát bezárva vagy Ctrl+C-vel leállítva a feldolgozó `publikáló OFFLINE`
  (Last Will), majd 30 s után `NINCS ADAT` eseményt jelez;
- `--kieses 0.1`-gyel a feldolgozó jelzi a kimaradt sorszámokat.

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

## A 2. rész tesztjei

| Teszt | Elvárt viselkedés |
|---|---|
| Üzenetformátum | helyes üzenet beolvasható; hiányzó mező, rossz mértékegység, valószerűtlen érték, rossz típus elutasítva |
| Sorrendi fogadás | minden mérés megérkezik, nincs hézag, nincs duplikátum |
| Sorszámhézag | a kimaradt üzenetek száma pontosan kiderül |
| Duplikátum | a többször érkező üzenet csak egyszer számít |
| Késleltetés | 40 ms mesterséges hálózati késleltetést 40 ms-nak mér |
| Ütemezés | 10 perc szimuláció tízszeres gyorsítással 60 s alatt fut |
| Szenzorkiesés | minden sorszám vagy megérkezett, vagy hiányként elszámolva |
| Hálózati veszteség és duplikálás (5–5%) | mindkettő észlelve, az elszámolás hiánytalan |
| Last Will | kapcsolatvesztéskor OFFLINE esemény; később csatlakozó a megőrzött állapotot kapja |
| Csend | 30 s adat nélkül → „nincs adat”; új adat → helyreáll |
| Valódi broker (`test_vegpont.py`) | 360 mérés, 0 kimaradt, medián késleltetés < 100 ms |
