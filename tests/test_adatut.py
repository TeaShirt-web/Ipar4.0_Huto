"""A teljes adatút tesztje: publikáló -> (ál-)broker -> feldolgozó.

Ugyanaz a kód fut, mint a valódi Mosquittóval, csak a hálózat helyett egy
memóriában futó ál-broker közvetít, amely hibákat is tud injektálni
(késleltetés, üzenetvesztés, duplikálás). A valódi brokeres változat:
test_vegpont.py.
"""
import random

from al_broker import AlBroker, AlOra

from hutolanc import beallitasok
from hutolanc.feldolgozo import Feldolgozo, MqttFeldolgozo
import json

from hutolanc.forgatokonyv import ajtonyitas, kompresszorhiba
from hutolanc.hoterheles import valodi_hatar, valodi_megszakadas
from hutolanc.publikalo import Publikalo


def osszerak(broker=None, ora=None, kieses=0.0, gyorsitas=1.0, hossz_perc=60,
             fk=None, dontes=False, beavatkozas=False):
    cfg = beallitasok.betolt()
    cfg["szenzor"]["kiesesi_valoszinuseg"] = kieses
    ora = ora or AlOra()
    broker = broker or AlBroker()
    f = Feldolgozo(cfg["riasztas"]["csend_idotullepes_s"], kiir=lambda *_: None,
                   riasztas_cfg=cfg["riasztas"] if dontes else None,
                   beavatkozas_cfg=cfg["beavatkozas"] if beavatkozas else None)
    fk_kliens = broker.kliens("feldolgozo")
    MqttFeldolgozo(fk_kliens, cfg, f, ora=ora)
    fk_kliens.connect()
    pub_kliens = broker.kliens("publikalo")
    pub = Publikalo(pub_kliens, cfg, "kamion1", fk or ajtonyitas(hossz_perc=hossz_perc), gyorsitas,
                    ora=ora, alvas=ora.alszik, naplo=lambda *_: None)
    pub.elokeszit()
    pub_kliens.connect()
    pub.online()
    return cfg, broker, ora, f, pub, pub_kliens


def test_minden_meres_megerkezik_sorrendben():
    cfg, broker, ora, f, pub, _ = osszerak()
    pub.futtat()
    assert pub.elkuldott == 60 * 60 / cfg["szenzor"]["mintavetel_s"]
    assert f.fogadott == pub.elkuldott and f.kimaradt == 0 and f.duplikalt == 0
    assert f.sz["kamion1"].utolso_sorszam == pub.elkuldott


def test_valos_ideju_utemezes_es_gyorsitas():
    ora = AlOra()
    kezdet = ora()
    _, _, _, _, pub, _ = osszerak(ora=ora, gyorsitas=10.0, hossz_perc=10)
    pub.futtat()
    # 10 perc szimulált idő tízszeres gyorsítással 60 s valós idő alatt fut le
    assert abs((ora() - kezdet) - 60.0) < 1.0


def test_kesleltetes_merese_a_teljes_lancon():
    ora = AlOra()
    broker = AlBroker(kesleltetes_s=0.040, ora=ora)
    _, _, _, f, pub, _ = osszerak(broker=broker, ora=ora, hossz_perc=10)
    pub.futtat()
    o = f.osszesites()["kesleltetes_ms"]
    assert abs(o["median"] - 40.0) < 0.5 and abs(o["max"] - 40.0) < 0.5


def test_szenzorkieses_hezagkent_latszik():
    _, _, _, f, pub, _ = osszerak(kieses=0.1)
    pub.futtat()
    assert pub.kiesett > 0
    utolso = f.sz["kamion1"].utolso_sorszam
    # minden sorszám vagy megérkezett, vagy hiányként lett elszámolva
    assert f.fogadott + f.kimaradt == utolso
    assert f.kimaradt <= pub.kiesett           # a legvégén kiesettet nem láthatja


def test_halozati_vesztes_es_duplikalas():
    broker = AlBroker(vesztes=0.05, duplikalas=0.05, rng=random.Random(5))
    _, _, _, f, pub, _ = osszerak(broker=broker, hossz_perc=240)
    pub.futtat()
    assert f.kimaradt > 0 and f.duplikalt > 0
    assert f.fogadott + f.kimaradt == f.sz["kamion1"].utolso_sorszam


def test_last_will_kapcsolatvesztesnel():
    _, broker, ora, f, pub, pub_kliens = osszerak(hossz_perc=5)
    pub.futtat()
    pub_kliens.kapcsolat_megszakad()
    szovegek = [e[2] for e in f.esemenyek]
    assert szovegek[-2:] == ["publikáló ONLINE", "publikáló OFFLINE"]
    # később feliratkozó (pl. műszerfal) a megőrzött állapotot azonnal megkapja
    kesoi = broker.kliens("kesoi")
    kapott = []
    kesoi.on_message = lambda c, u, m: kapott.append((m.topic, m.payload))
    kesoi.connect()
    kesoi.subscribe("hutolanc/+/allapot")
    assert kapott == [("hutolanc/kamion1/allapot", b"offline")]


def test_csend_a_publikalo_leallasa_utan():
    _, _, ora, f, pub, _ = osszerak(hossz_perc=5)
    pub.futtat()
    ora.halad(31)
    f.csend_ellenoriz(ora())
    assert f.sz["kamion1"].nincs_adat


# --- 3. rész: döntés és beavatkozás a teljes láncon --------------------------------------

def figyelo(broker):
    """Egy kliens, amely mindent lát, ami a hutolanc/ alatt történik (mint a műszerfal)."""
    kapott = []
    k = broker.kliens("figyelo")
    k.on_message = lambda c, u, m: kapott.append((m.topic, m.payload))
    k.connect()
    k.subscribe("hutolanc/#")
    return kapott


def tipus(kapott, fajta):
    return [json.loads(p) for t, p in kapott if t.endswith("/" + fajta)]


def test_ajtonyitas_mqtt_lancon():
    broker = AlBroker()
    kapott = figyelo(broker)
    _, _, _, f, pub, _ = osszerak(broker=broker, dontes=True)
    pub.futtat()
    r = tipus(kapott, "riasztas")
    assert any(x["szabaly"] == "kuszob" and x["allapot"] == "MEGSZAKADT" for x in r)
    assert not any(x["szabaly"] == "halmozott" and x["allapot"] == "MEGSZAKADT" for x in r)
    # minden fogadott mérés után megy feldolgozott állapot a műszerfalnak
    assert len(tipus(kapott, "feldolgozott")) == f.fogadott


def test_kompresszorhiba_riasztas_es_kesese_mqtt_lancon():
    cfg = beallitasok.betolt()
    broker = AlBroker()
    kapott = figyelo(broker)
    _, _, _, f, pub, _ = osszerak(broker=broker, dontes=True, fk=kompresszorhiba())
    pub.futtat()
    riasztas = next(x for x in tipus(kapott, "riasztas")
                    if x["szabaly"] == "halmozott" and x["allapot"] == "MEGSZAKADT")
    mikor, _ = valodi_megszakadas([(t, T) for t, T, *_ in pub.valodi],
                                  cfg["riasztas"]["felso_hatar_C"], valodi_hatar(cfg["riasztas"]))
    assert riasztas["szim_ido_s"] - mikor <= 120
    assert not tipus(kapott, "parancs")               # beavatkozás kikapcsolva


def test_beavatkozas_zart_hurok_mqtt_lancon():
    """mérés -> MQTT -> döntés -> MQTT parancs -> a szimulált kamra tartalék hűtése -> új mérés"""
    cfg = beallitasok.betolt()
    broker = AlBroker()
    kapott = figyelo(broker)
    _, _, _, f, pub, _ = osszerak(broker=broker, dontes=True, beavatkozas=True,
                                  fk=kompresszorhiba(hossz_perc=120))
    pub.futtat()
    parancsok = tipus(kapott, "parancs")
    assert parancsok and parancsok[0]["be"] is True
    assert pub.parancsok and pub.parancsok[0][1] is True   # a publikáló meg is kapta
    assert any(ta for *_, ta in pub.valodi)                # és a kamrában be is kapcsolt
    mikor, H = valodi_megszakadas([(t, T) for t, T, *_ in pub.valodi],
                                  cfg["riasztas"]["felso_hatar_C"], valodi_hatar(cfg["riasztas"]))
    assert mikor is None and H < valodi_hatar(cfg["riasztas"])
