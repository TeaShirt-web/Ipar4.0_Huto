"""A feldolgozó logikájának tesztjei (MQTT nélkül)."""
import csv

from hutolanc import uzenet
from hutolanc.feldolgozo import Feldolgozo


def meres(sorszam, kuldes=1000.0, hom=5.0, sz="kamion1"):
    return uzenet.meres_uzenet(sz, "T1", sorszam, sorszam * 10.0, kuldes, hom, 0.5, 10.0)


def uj(csend=30.0, **kw):
    return Feldolgozo(csend, kiir=lambda *_: None, **kw)


def test_sorrendben_erkezo_uzenetek():
    f = uj()
    for i in range(1, 11):
        assert f.meres(meres(i), 1000.0)["eredmeny"] == "ok"
    assert f.fogadott == 10 and f.kimaradt == 0 and f.duplikalt == 0


def test_sorszamhezag_eszlelese():
    f = uj()
    for i in (1, 2, 3, 6, 7, 10):
        f.meres(meres(i), 1000.0)
    assert f.kimaradt == 4                     # 4, 5, 8, 9
    assert sum("kimaradt" in e[2] for e in f.esemenyek) == 2


def test_duplikalt_es_elkesett_uzenet_kiszurese():
    f = uj()
    for i in (1, 2, 2, 3, 1):
        f.meres(meres(i), 1000.0)
    assert f.fogadott == 3 and f.duplikalt == 2


def test_ervenytelen_uzenet():
    f = uj()
    assert f.meres(b"{}", 1000.0)["eredmeny"] == "ervenytelen"
    assert f.ervenytelen == 1 and f.fogadott == 0


def test_kesleltetes_merese():
    f = uj()
    f.meres(meres(1, kuldes=1000.0), 1000.025)
    f.meres(meres(2, kuldes=1010.0), 1010.010)
    o = f.osszesites()["kesleltetes_ms"]
    assert abs(o["min"] - 10.0) < 1e-6 and abs(o["max"] - 25.0) < 1e-6


def test_szallitmanyok_kulon_kezelve():
    f = uj()
    f.meres(meres(1, sz="A"), 1000)
    f.meres(meres(1, sz="B"), 1000)
    f.meres(meres(2, sz="A"), 1000)
    assert f.fogadott == 3 and f.kimaradt == 0 and f.duplikalt == 0


def test_csend_es_helyreallas():
    f = uj(csend=30.0)
    f.meres(meres(1), 1000.0)
    f.csend_ellenoriz(1029.0)
    assert not f.sz["kamion1"].nincs_adat
    f.csend_ellenoriz(1031.0)
    assert f.sz["kamion1"].nincs_adat
    f.csend_ellenoriz(1040.0)                  # csak egyszer jelez
    assert sum("NINCS ADAT" in e[2] for e in f.esemenyek) == 1
    f.meres(meres(2), 1045.0)
    assert not f.sz["kamion1"].nincs_adat
    assert any("ismét érkezik" in e[2] for e in f.esemenyek)


def test_online_offline():
    f = uj()
    f.allapot_uzenet("kamion1", b"online", 1000)
    f.allapot_uzenet("kamion1", b"online", 1001)   # változás nélkül nincs új esemény
    f.allapot_uzenet("kamion1", b"offline", 1002)
    szovegek = [e[2] for e in f.esemenyek]
    assert szovegek == ["publikáló ONLINE", "publikáló OFFLINE"]


def test_csv_naplo(tmp_path):
    ut = tmp_path / "naplo.csv"
    f = uj(naplo_fajl=ut)
    f.meres(meres(1), 1000.0)
    f.meres(meres(3), 1000.0)
    f.meres(b"rossz", 1000.0)
    f.lezar()
    sorok = list(csv.DictReader(open(ut, encoding="utf-8")))
    assert [s["eredmeny"] for s in sorok] == ["ok", "ok", "ervenytelen"]
    assert sorok[1]["kimaradt"] == "1"


def test_osszesites_vesztesi_arany():
    f = uj()
    for i in (1, 2, 4):
        f.meres(meres(i), 1000.0)
    assert f.osszesites()["vesztesi_arany"] == 0.25
