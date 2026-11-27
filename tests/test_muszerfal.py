"""A műszerfal tesztje böngészőben (opcionális: playwright + Chrome kell hozzá, különben kihagyja).

Az MQTT-könyvtár helyére egy ál-klienst tölt be, és egy szimulált szállítmány
valódi üzenetsorát (ál-brokeren rögzítve) játssza le a műszerfalnak. Ellenőrzi
az állapotkártyát, a szabályok állapotát, az eseménynaplót és a csend jelzését.
Futtatáskor képernyőképet is ment: results/muszerfal/*.png
"""
import shutil
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")

from al_broker import AlBroker, AlOra  # noqa: E402

from hutolanc import beallitasok  # noqa: E402
from hutolanc.feldolgozo import Feldolgozo, MqttFeldolgozo  # noqa: E402
from hutolanc.forgatokonyv import AJTONYITAS, KOMPRESSZORHIBA, Esemeny, Forgatokonyv  # noqa: E402
from hutolanc.publikalo import Publikalo  # noqa: E402

GYOKER = Path(__file__).resolve().parents[1]
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chrome")

AL_MQTT = """
window.mqtt = { connect() {
  const h = {};
  const c = { on(e, f) { (h[e] = h[e] || []).push(f); return c; }, subscribe() {}, end() {} };
  window.__emit = (e, ...a) => (h[e] || []).forEach(f => f(...a));
  setTimeout(() => window.__emit("connect"), 0);
  return c;
} };
"""


def uzenetsor(beavatkozas=True):
    """Egy szállítmány: ajtónyitás a 15. percben, kompresszorhiba az 50.-ben."""
    cfg = beallitasok.betolt()
    broker, ora = AlBroker(), AlOra()
    kapott = []
    fig = broker.kliens("figyelo")
    fig.on_message = lambda c, u, m: kapott.append((m.topic, m.payload.decode("utf-8")))
    fig.connect()
    fig.subscribe("hutolanc/#")
    f = Feldolgozo(30, kiir=lambda *_: None, riasztas_cfg=cfg["riasztas"],
                   beavatkozas_cfg=cfg["beavatkozas"] if beavatkozas else None)
    k = broker.kliens("feldolgozo")
    MqttFeldolgozo(k, cfg, f, ora=ora)
    k.connect()
    fk = Forgatokonyv("bemutato", 110 * 60, [Esemeny(AJTONYITAS, 15 * 60, 120),
                                             Esemeny(KOMPRESSZORHIBA, 50 * 60)])
    pk = broker.kliens("publikalo")
    p = Publikalo(pk, cfg, "kamion1", fk, ora=ora, alvas=ora.alszik, naplo=lambda *_: None)
    p.elokeszit()
    pk.connect()
    p.online()
    p.futtat()
    return kapott


@pytest.fixture(scope="module")
def bongeszo():
    if not CHROME:
        pytest.skip("nincs Chrome")
    with pw.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, headless=True)
        yield b
        b.close()


def megnyit(bongeszo, sotet=False):
    lap = bongeszo.new_page(viewport={"width": 1400, "height": 1000},
                            color_scheme="dark" if sotet else "light")
    lap.route("**/mqtt.min.js", lambda r: r.fulfill(body=AL_MQTT, content_type="text/javascript"))
    lap.goto((GYOKER / "dashboard" / "index.html").as_uri())
    lap.wait_for_function("window.__emit !== undefined")
    return lap


def lejatszik(lap, uzenetek):
    lap.evaluate("""(u) => { for (const [t, p] of u)
        window.__emit('message', t, new TextEncoder().encode(p)); }""", uzenetek)


def kep(lap, nev):
    ki = GYOKER / "results" / "muszerfal"
    ki.mkdir(parents=True, exist_ok=True)
    lap.screenshot(path=str(ki / nev), full_page=True)


def test_teljes_szallitmany_beavatkozassal(bongeszo):
    u = uzenetsor(beavatkozas=True)
    lap = megnyit(bongeszo)
    assert "kapcsolódva" in lap.inner_text("#kapcsolat")
    lap.evaluate("document.getElementById('csend').value = 100000")
    lejatszik(lap, u)
    assert "FIGYELMEZTETÉS" in lap.inner_text("#allapot-szoveg")   # megmentett szállítmány
    naplo = lap.inner_text("#naplo")
    assert "Küszöbszabály: LÁNC MEGSZAKADT" in naplo                # az ajtónyitásnál is
    assert "Beavatkozás: tartalék hűtés BE" in naplo
    assert "Publikáló ONLINE" in naplo
    assert int(lap.inner_text("#kuszob-db")) >= 2
    assert lap.locator("#svg path").count() == 2
    kep(lap, "muszerfal_beavatkozassal.png")


def test_megszakadt_lanc_es_offline(bongeszo):
    u = uzenetsor(beavatkozas=False)
    lap = megnyit(bongeszo, sotet=True)
    lap.evaluate("document.getElementById('csend').value = 100000")
    lejatszik(lap, u)
    assert "LÁNC MEGSZAKADT" in lap.inner_text("#allapot-szoveg")
    assert "LÁNC MEGSZAKADT" in lap.inner_text("#halmozott-allapot")
    kep(lap, "muszerfal_megszakadt_sotet.png")
    lejatszik(lap, [("hutolanc/kamion1/allapot", "offline")])         # Last Will
    assert "OFFLINE" in lap.inner_text("#allapot-szoveg")


def test_csend_nincs_adat(bongeszo):
    u = uzenetsor(beavatkozas=True)[:40]
    lap = megnyit(bongeszo)
    lap.evaluate("document.getElementById('csend').value = 1")
    lejatszik(lap, u)
    assert "NINCS ADAT" not in lap.inner_text("#allapot-szoveg")
    lap.wait_for_timeout(2500)
    assert "NINCS ADAT" in lap.inner_text("#allapot-szoveg")
    assert "NINCS ADAT" in lap.inner_text("#naplo")


def test_uj_futas_torli_a_regit(bongeszo):
    u = uzenetsor(beavatkozas=True)
    lap = megnyit(bongeszo)
    lap.evaluate("document.getElementById('csend').value = 100000")
    lejatszik(lap, u)
    lejatszik(lap, [t for t in u if t[0].endswith("/feldolgozott")][:5])
    assert "RENDBEN" in lap.inner_text("#allapot-szoveg")
    assert "Új futás" in lap.inner_text("#naplo")
