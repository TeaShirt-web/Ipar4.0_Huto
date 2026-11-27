"""Végponttól végpontig tartó teszt VALÓDI Mosquitto brokerrel.

Csak akkor fut, ha a paho-mqtt telepítve van, és a localhost:1883-on fut egy broker.
Egyébként kihagyja (skipped). Futtatás:
    mosquitto -c config/mosquitto.conf      (külön ablakban)
    python -m pytest tests/test_vegpont.py -v
"""
import socket
import threading
import time

import pytest

paho = pytest.importorskip("paho.mqtt.client")

from hutolanc import beallitasok  # noqa: E402
from hutolanc.feldolgozo import Feldolgozo, MqttFeldolgozo  # noqa: E402
from hutolanc.forgatokonyv import ajtonyitas  # noqa: E402
from hutolanc.mqtt_kliens import uj_kliens  # noqa: E402
from hutolanc.publikalo import Publikalo  # noqa: E402

CFG = beallitasok.betolt()
CIM, PORT = CFG["mqtt"]["broker_cim"], CFG["mqtt"]["broker_port"]


def broker_fut() -> bool:
    try:
        with socket.create_connection((CIM, PORT), timeout=1):
            return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not broker_fut(), reason=f"nem fut MQTT broker: {CIM}:{PORT}")


def test_teljes_lanc_valodi_brokerrel():
    szallitmany = f"teszt{int(time.time())}"  # egyedi név, hogy régi megőrzött üzenet ne zavarjon
    f = Feldolgozo(30.0, kiir=lambda *_: None, riasztas_cfg=CFG["riasztas"], beavatkozas_cfg=CFG["beavatkozas"])
    fk = uj_kliens(f"feldolgozo-{szallitmany}")
    kapcsolat = threading.Event()
    MqttFeldolgozo(fk, CFG, f)
    eredeti = fk.on_connect

    def csatlakozott(*a):
        eredeti(*a)
        kapcsolat.set()

    fk.on_connect = csatlakozott
    fk.connect(CIM, PORT)
    fk.loop_start()
    assert kapcsolat.wait(5)
    time.sleep(0.5)  # a feliratkozás érvényesüljön

    pk = uj_kliens(f"publikalo-{szallitmany}")
    pub = Publikalo(pk, CFG, szallitmany, ajtonyitas(hossz_perc=60), gyorsitas=600,
                    naplo=lambda *_: None)
    pub.elokeszit()
    pk.connect(CIM, PORT)
    pk.loop_start()
    pub.online()
    pub.futtat()                                   # 60 perc szimuláció kb. 6 s alatt
    time.sleep(1.0)
    pk.loop_stop(); pk.disconnect()
    fk.loop_stop(); fk.disconnect()

    o = f.osszesites()
    assert pub.elkuldott == 360
    assert o["fogadott"] == 360 and o["kimaradt"] == 0 and o["ervenytelen"] == 0
    assert o["kesleltetes_ms"]["median"] < 100
