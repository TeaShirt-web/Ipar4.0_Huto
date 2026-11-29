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
| 3 | Halmozott hőterhelés, riasztási szabályok, beavatkozás | ✅ kész |
| 4 | Műszerfal | ✅ kész |
| 5 | Kísérletek, mérések, grafikonok | ✅ kész |
| 6 | SysML- és architektúraábrák | ✅ kész |
| 7 | Műszaki jelentés ([PDF](docs/jelentes/Kovacs_Attila_Marcell_JIECIR_muszaki_jelentes.pdf), [Word](docs/jelentes/Kovacs_Attila_Marcell_JIECIR_muszaki_jelentes.docx)); videó | ✅ jelentés · ⏳ videó, valódi brokeres mérés |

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
  feldolgozo.py           feliratkozó: ellenőrzés, hézag, duplikátum, késleltetés, csend, döntés, CSV-napló
  hoterheles.py           halmozott hőterhelés, a két riasztási szabály, tartalékhűtés-vezérlő
  kiertekeles.py          mutatók: valódi megszakadás, téves riasztás, késés, észlelés
experiments/kiserletek.py a dolgozat kísérletei (érzékenység, összehasonlítás, beavatkozás, robusztusság)
dashboard/index.html      böngészős műszerfal (MQTT WebSocketen, külön szerver nélkül)
config/mosquitto.conf     broker-beállítás (1883: programok, 9001: WebSocket a műszerfalnak)
scripts/inditas.bat       broker + feldolgozó + publikáló indítása három ablakban (Windows)
tests/                    pytest tesztek (al_broker.py: memóriában futó ál-broker a tesztekhez)
results/                  mérési eredmények (CSV, PNG)
docs/                     témaválasztó adatlap; docs/jelentes: a műszaki jelentés (Word + PDF)
docs/abrak/               architektúra, DFD 0, SysML bdd, ibd, stm, sd, req (forrás + PNG/SVG)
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
A `tests/test_vegpont.py` csak akkor fut le, ha a gépen fut a Mosquitto, a `tests/test_muszerfal.py`
pedig csak akkor, ha telepítve van a playwright és a Chrome (különben kihagyják).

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
| `hutolanc/<szallitmany>/riasztas` | riasztás: szabály, új állapot, H, hőmérséklet | 1 | nem |
| `hutolanc/<szallitmany>/parancs` | beavatkozás: `{"parancs": "tartalek_hutes", "be": true}` | 1 | nem |
| `hutolanc/<szallitmany>/feldolgozott` | minden mérés után: H, a két szabály állapota, tartalék hűtés, késleltetés (a műszerfalnak) | 0 | igen |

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
Három ablak nyílik (broker, feldolgozó, publikáló), és a böngészőben megnyílik a műszerfal. Az első paraméter a forgatókönyv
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

## Tervek és ábrák (6. rész)

Minden ábra forrása és képe a [docs/abrak](docs/abrak/README.md) mappában van: architektúra,
nulladrendű adatfolyam-ábra, valamint SysML blokkdefiníciós, belső blokk-, állapot-, szekvencia-
és követelménydiagram. A követelménydiagram minden követelményhez megadja az őt teljesítő
blokkot és az igazoló tesztet vagy kísérletet.

![Architektúra](docs/abrak/1_architektura.png)

## Kísérletek (5. rész)

```
python experiments/kiserletek.py            teljes futás (500 szállítmány, kb. 1-2 perc)
python experiments/kiserletek.py --gyors    próbafuttatás
```
Az eredmények (CSV, grafikonok, összefoglaló) a `results/kiserletek/` mappába kerülnek;
a táblázatok a **[results/kiserletek/EREDMENYEK.md](results/kiserletek/EREDMENYEK.md)** fájlban.
A futás determinisztikus (rögzített véletlen magok), így ugyanazt az eredményt adja.

**Mit mérünk.** Véletlen, 4 órás szállítmányok (óránként átlagosan 0,5 ajtónyitás, 30%
eséllyel kompresszorhiba). A *valódi megszakadás* az az időpont, amikor a zajmentes valódi
hőmérsékletből számolt H eléri a 15 °C·percet. Egy szabály riasztási epizódja *téves*, ha
véget ért, mielőtt a lánc ténylegesen megszakadt volna (vagy meg sem szakadt); a *helyes*
riasztás késése a riasztás ideje mínusz a valódi megszakadás ideje (negatív: előbb szólt).
*Észlelt*: a szállítmány vége előtt riasztott.

**Fő eredmények (500 szállítmány):**

| Változat | Téves riasztás / szállítmány | Téves riasztást kapott szállítmány | Késés medián | Késés max | 120 s-on belül |
|---|---|---|---|---|---|
| Küszöbszabály (8 °C) | 3,09 | 77% | −8,1 perc | +0,9 perc | 100% |
| Halmozott, határ 15 (ráhagyás nélkül) | 0 | 0% | +1,1 perc | +10,0 perc | 83% |
| Halmozott, mért határ 12 (beállított) | 0 | 0% | −0,1 perc | +2,3 perc | 97% |

1. **A halmozott szabály megszünteti a téves riasztásokat:** a küszöbszabály szállítmányonként
   átlagosan 3 téves riasztást ad (ajtónyitások, zaj a 8 °C körül), a halmozott 0-t.
2. **Biztonsági ráhagyás kell:** ha a szabály ugyanazzal a 15-ös határral dönt, mint a valódi
   definíció, a megszakadások csak 83%-át jelzi 2 percen belül. Ennek oka a szenzor késése: a
   60 s-os időállandó lesimítja a rövid kiugrásokat, így a mért H elmarad a valóditól. A mért
   határt 12-re csökkentve 97% teljesül, és téves riasztás továbbra sincs
   (érzékenységvizsgálat: `1_erzekenyseg.png`). **A rendszer ezért ezzel a beállítással fut.**
3. **A beavatkozás korai figyelmeztetést igényel:** kompresszorhibánál a tartalék hűtés a
   figyelmeztetési szinttől függően a szállítmányok 65% (30%-os szint), 51% (50%) vagy 11% (70%)
   részét menti meg; beavatkozás nélkül egyet sem (`3_beavatkozas.png`). A rendszer ezért
   30%-os figyelmeztetési szinttel fut.
4. **Robusztusság:** a 40%-os szenzorkiesés sem rontja a halmozott szabályt, mert a Δt az
   időbélyegekből jön; a zaj növelése a küszöbszabály téves riasztásait többszörözi
   (σ = 0,1 → 0,5 °C: 1,5 → 6,5 / szállítmány), a halmozott szabályt nem (`4_robusztussag.png`).

![Összehasonlítás](results/kiserletek/2_osszehasonlitas.png)

## Műszerfal (4. rész)

A `dashboard/index.html` fájlt elég megnyitni a böngészőben (dupla kattintás). Csatlakozik a
brokerhez WebSocketen (`ws://localhost:9001`), és feliratkozik a `hutolanc/#` topicokra.
Az MQTT-könyvtárat (mqtt.js) az internetről tölti be, a diagramot maga rajzolja.

![Műszerfal beavatkozással](results/muszerfal/muszerfal_beavatkozassal.png)

| Elem | Mit mutat | Forrás |
|---|---|---|
| Állapotkártya | RENDBEN / FIGYELMEZTETÉS / LÁNC MEGSZAKADT a halmozott szabály szerint; NINCS ADAT, ha a beállított ideig nem jön mérés; PUBLIKÁLÓ OFFLINE (Last Will) | `feldolgozott`, `allapot` |
| Hőmérséklet | az utolsó mért érték és a szimulációs idő | `feldolgozott` |
| Halmozott hőterhelés | H a szabály határához (12) képest, sávval; a jelölő a figyelmeztetési szint | `feldolgozott` |
| Tartalék hűtés | BE / KI (a beavatkozás állapota) | `feldolgozott` |
| Adatút | végponti késleltetés, kimaradt üzenetek száma | `feldolgozott` |
| A két szabály | a küszöb- és a halmozott szabály állapota egymás mellett, a küszöbriasztások száma | `feldolgozott` |
| Diagram | mért hőmérséklet (8 °C feletti rész színezve), H a jobb tengelyen, a tartalék hűtés időszakai | `feldolgozott` |
| Eseménynapló | riasztások, beavatkozások, online/offline, adatcsend | `riasztas`, `parancs`, `allapot` |

Mivel a `feldolgozott` üzenet megőrzött (retained), a később megnyitott műszerfal azonnal a
legutolsó állapotot mutatja. Ha a sorszám visszaesik (új futás), a műszerfal tiszta lappal indul.

## Döntés és beavatkozás (3. rész)

**Halmozott hőterhelés** (°C·perc), minden mérésnél:
```
H ← H + max(0, T − 8 °C) · Δt          Δt: az előző mérés óta eltelt idő percben, az időbélyegekből
```
Kimaradt üzenet után Δt nagyobb, így a kiesett idő sem vész el. H szállítmányonként
csak nő: ami az árut egyszer érte, az nem „gyógyul meg”.

**Két riasztási szabály ugyanazon a mérési soron:**

| Szabály | Állapotok | Jellemző |
|---|---|---|
| Küszöb (alapeset) | `MEGSZAKADT`, amíg T > 8 °C | gyors, de minden ajtónyitásnál, és a zaj miatt 8 °C körül többször is riaszt |
| Halmozott (javasolt) | `FIGYELMEZTETES` H ≥ 3,6; `MEGSZAKADT` H ≥ 12 °C·perc (a mért jelen) | téves riasztás nélkül, időben szól |

**A beállítás a mérésekből jön** (5. rész): a lánc megszakadásának *definíciója* a valódi
hőterhelés 15 °C·perces határa (`valodi_hatar_C_perc`), a szabály viszont a mért jelen már
**12**-nél riaszt (`hatar_C_perc`), mert a szenzor késése miatt a mért H elmarad a valóditól.
A figyelmeztetés a szabály határának **30%-ánál** jön (`figyelmeztetes_arany`), mert a
beavatkozás csak korai élesítéssel hatékony. Kiindulásként mindkét határ 15, a figyelmeztetés
50% volt; a kísérletek ezt a beállítást is tartalmazzák „ráhagyás nélkül” néven.

**Beavatkozás:** a halmozott szabály figyelmeztetése élesíti a tartalék hűtést, amely
utána 6 °C felett bekapcsol, 3,5 °C alatt kikapcsol (kétállású szabályozás; folyamatos
bekapcsolás az árut 2 °C alá vinné). A parancs MQTT-n megy a publikálóhoz, amely a szimulált
kamrában kapcsolja a hűtést, így zárul a hurok:
mérés → MQTT → döntés → MQTT → beavatkozás → a folyamat megváltozik → új mérés.

**Mihez viszonyítunk („valódi” megszakadás):** ugyanaz a képlet a szimulátor zajmentes,
másodpercenkénti valódi hőmérsékletén. A publikáló ezt a futás végén a
`results/futas/<szallitmany>_valodi.csv` fájlba írja; MQTT-n nem megy ki, a feldolgozó
csak azt látja, amit egy valódi rendszer is látna.

**A három alap-forgatókönyv** (a `tests/test_hoterheles.py` ellenőrzi):

| Forgatókönyv | Küszöbszabály | Halmozott szabály (12 / 30%) | Valódi lánc |
|---|---|---|---|
| Ajtónyitás (2 perc) | riaszt (téves) | csak figyelmeztet | nem szakadt meg (H = 11,1 < 15) |
| Kompresszorhiba (10 különböző zajjal) | riaszt, a zaj miatt többször | riaszt, 5–35 s-mal a valódi megszakadás **előtt** | megszakadt |
| Kompresszorhiba + beavatkozás | riaszt | csak figyelmeztet | nem szakadt meg (H = 7,7, bő tartalékkal) |

A kiinduló beállítással (15 / 50%) a kompresszorhibát 55–65 s-mal a megszakadás *után*
jelezte, és a beavatkozás csak kis tartalékkal (H = 14,3) mentette meg a szállítmányt.

A feldolgozót `--beavatkozas-nelkul` kapcsolóval indítva a tartalék hűtés nem kapcsol be
(összehasonlításhoz).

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

## A 3. rész tesztjei

| Teszt | Elvárt viselkedés |
|---|---|
| Képlet | 10 percig 2 °C túllépés = 20 °C·perc; küszöb alatt 0 |
| Hézag | 2 perc kimaradás után is a teljes 2 perc számít |
| Régi / ismételt időbélyeg | nem számít bele |
| Tolerancia | a küszöb + tolerancia alatti túllépés nem számít |
| Küszöbszabály | minden átlépésnél új riasztás |
| Halmozott szabály | 1 °C túllépésnél 7,5 percnél figyelmeztet, 15 percnél riaszt, visszahűlés után is riasztásban marad |
| Tartalékvezérlő | élesítés, hiszterézis, kikapcsolás; rossz paraméterre hiba |
| Normál szállítmány | egyik szabály sem riaszt |
| Ajtónyitás | a küszöbszabály riaszt, a halmozott nem, és a valódi lánc sem szakadt meg |
| Kompresszorhiba, 10 különböző zajjal | a halmozott riasztás 0–120 s-mal a valódi megszakadás után jön |
| Beavatkozás | nélküle a lánc megszakad, vele nem |
| Teljes MQTT-lánc | riasztás és feldolgozott állapot kimegy; a parancs eljut a publikálóig, és a kamrában bekapcsol a tartalék hűtés |

## A 4. rész tesztjei (böngészőben, `tests/test_muszerfal.py`)

Egy szimulált szállítmány (ajtónyitás a 15., kompresszorhiba az 50. percben) teljes üzenetsorát
játssza le a műszerfalnak, ál-MQTT-klienssel, fej nélküli Chrome-ban. A képernyőképek a
`results/muszerfal/` mappába kerülnek.

| Teszt | Elvárt viselkedés |
|---|---|
| Beavatkozással | az állapot FIGYELMEZTETÉS (a szállítmány megmenekült); a naplóban a küszöbriasztás, a beavatkozás és az ONLINE jelzés; két görbe a diagramon |
| Beavatkozás nélkül, sötét téma | LÁNC MEGSZAKADT; utána az `offline` üzenetre PUBLIKÁLÓ OFFLINE |
| Adatcsend | a beállított idő után NINCS ADAT a kártyán és a naplóban |
| Új futás | a visszaeső sorszám tiszta lapot nyit |

## Az 5. rész tesztjei (`tests/test_kiertekeles.py`)

| Teszt | Elvárt viselkedés |
|---|---|
| Epizódok | a küszöbszabály be- és kilépései helyes [kezdet, vég) párokat adnak |
| Osztályozás | megszakadás nélkül minden epizód téves; a megszakadás előtt lezárt epizód téves, az utána következő helyes; a megszakadáskor tartó epizód helyes, negatív késéssel; ha nincs helyes, elmulasztott |
| Valódi megszakadás | a futásból pontosan a határ átlépésének időpontját adja |
| Kis minta | a küszöbszabály téves riasztást ad, a halmozott nem; az ok szerinti bontás helyes |
| Biztonsági ráhagyás | kisebb mért határ kisebb késést ad |
| Beavatkozás a szimulációban | parancs keletkezik, és a valódi H kisebb lesz |
| Kiesés | 30% kieséssel is észleli a megszakadást |
