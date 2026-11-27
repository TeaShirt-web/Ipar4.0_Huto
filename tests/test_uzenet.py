"""Az üzenetformátum tesztjei."""
import json

import pytest

from hutolanc import uzenet
from hutolanc.uzenet import ErvenytelenUzenet


def jo(**felulir):
    m = json.loads(uzenet.meres_uzenet("kamion1", "T1", 5, 50.0, 1000.0, 5.3, 0.5, 10.0))
    m.update(felulir)
    return json.dumps(m).encode()


def test_oda_vissza():
    m = uzenet.meres_beolvas(jo())
    assert m["homerseklet"] == 5.3 and m["mertekegyseg"] == "°C" and m["sorszam"] == 5


def test_topic():
    assert uzenet.topic("hutolanc", "kamion1", "homerseklet") == "hutolanc/kamion1/homerseklet"


@pytest.mark.parametrize("payload, ok", [
    (b"nem json", "nem JSON"),
    (b"[1, 2]", "nem JSON-objektum"),
    (jo(mertekegyseg="K"), "mértékegység"),
    (jo(homerseklet=999), "valószerűtlen"),
    (jo(homerseklet="5.3"), "rossz típusú"),
    (jo(sorszam=True), "rossz típusú"),
    (jo(sorszam=0), "sorszám"),
    (jo(v=2), "verzió"),
])
def test_hibas_uzenetek(payload, ok):
    with pytest.raises(ErvenytelenUzenet, match=ok):
        uzenet.meres_beolvas(payload)


def test_hianyzo_mezo():
    m = json.loads(jo())
    del m["kuldes_ido"]
    with pytest.raises(ErvenytelenUzenet, match="hiányzó mező: kuldes_ido"):
        uzenet.meres_beolvas(json.dumps(m))
