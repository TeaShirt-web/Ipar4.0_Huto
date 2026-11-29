"""A kiértékelés (mutatók) tesztjei: a definíciók pontosan úgy működnek-e, ahogy a jelentés leírja."""
import random

import pytest

from hutolanc import beallitasok
from hutolanc.forgatokonyv import ajtonyitas, kompresszorhiba, normal, veletlen_szallitmany
from hutolanc.hoterheles import KuszobSzabaly
from hutolanc.kiertekeles import bootstrap_ci, epizodok, ertekel, osztalyoz, szimulal, wilson_ci

CFG = beallitasok.betolt()
R = CFG["riasztas"]


def test_wilson_ci():
    lo, hi = wilson_ci(97, 100)
    assert lo == pytest.approx(0.9154, abs=1e-3) and hi == pytest.approx(0.9897, abs=1e-3)
    assert wilson_ci(0, 50)[0] == 0.0 and wilson_ci(0, 0) is None


def test_bootstrap_ci_tartalmazza_a_becslest():
    import statistics
    adat = list(range(100))
    lo, hi = bootstrap_ci(adat, statistics.mean)
    assert lo < 49.5 < hi and hi - lo < 20


def test_epizodok():
    meresek = [(0, 7), (10, 9), (20, 9), (30, 7), (40, 9)]
    assert epizodok(KuszobSzabaly(8.0), meresek) == [[10, 30], [40, None]]


def test_osztalyozas_megszakadas_nelkul_minden_teves():
    o = osztalyoz([[10, 30], [40, None]], None)
    assert o.teves == 2 and o.keses_s is None


def test_osztalyozas_korabbi_lezart_epizod_teves_a_kovetkezo_helyes():
    o = osztalyoz([[10, 30], [100, None]], t_csillag=90)
    assert o.teves == 1 and o.keses_s == 10


def test_osztalyozas_a_megszakadaskor_tarto_epizod_helyes_negativ_kesessel():
    o = osztalyoz([[50, None]], t_csillag=90)
    assert o.teves == 0 and o.keses_s == -40


def test_osztalyozas_elmulasztott():
    o = osztalyoz([[10, 30]], t_csillag=90)
    assert o.teves == 1 and o.keses_s is None


def test_valodi_megszakadas_a_futasbol():
    f = szimulal(kompresszorhiba(), CFG, mag=1)
    vh = R["valodi_hatar_C_perc"]
    t = f.valodi_megszakadas(vh)
    assert t is not None and t > 20 * 60
    i = f.valodi_t.index(t)
    assert f.valodi_H[i] >= vh > f.valodi_H[i - 1]
    assert szimulal(normal(), CFG, mag=1).valodi_megszakadas(vh) is None


def test_ertekel_kis_mintan():
    fs = [szimulal(ajtonyitas(), CFG, mag=1), szimulal(kompresszorhiba(), CFG, mag=2),
          szimulal(normal(), CFG, mag=3)]
    k = ertekel(fs, "kuszob", R)
    h = ertekel(fs, "halmozott", R)
    assert k["valodi_megszakadas"] == h["valodi_megszakadas"] == 1
    assert k["teves_riasztas_ossz"] >= 1 and h["teves_riasztas_ossz"] == 0
    assert h["okonkent"]["hiba"]["db"] == 1 and h["okonkent"]["ajto"]["db"] == 0
    assert h["keses_s"]["median"] <= 120       # a ráhagyás miatt akár előbb is szólhat (negatív)


def test_biztonsagi_rahagyas_hatasa():
    """Kisebb mért határ (ugyanazzal a valódi határral) korábban riaszt."""
    rng = random.Random(4)
    fs = [szimulal(veletlen_szallitmany(rng, hiba_valoszinuseg=1.0), CFG, mag=i) for i in range(15)]
    alap = ertekel(fs, "halmozott", dict(R, hatar_C_perc=15), valodi_hatar=15)
    rahagy = ertekel(fs, "halmozott", dict(R, hatar_C_perc=10), valodi_hatar=15)
    assert rahagy["keses_s"]["median"] < alap["keses_s"]["median"]


def test_beavatkozas_a_szimulacioban():
    f0 = szimulal(kompresszorhiba(hossz_perc=120), CFG, mag=5)
    f1 = szimulal(kompresszorhiba(hossz_perc=120), CFG, mag=5,
                  beavatkozas=CFG["beavatkozas"], riasztas=dict(R, figyelmeztetes_arany=0.3))
    assert not f0.parancsok and f1.parancsok and f1.parancsok[0][1] is True
    assert f1.valodi_H[-1] < f0.valodi_H[-1]


@pytest.mark.parametrize("szabaly", ["kuszob", "halmozott"])
def test_kiesett_meresek_kezelese(szabaly):
    c = dict(CFG, szenzor=dict(CFG["szenzor"], kiesesi_valoszinuseg=0.3))
    f = szimulal(kompresszorhiba(), c, mag=6)
    assert f.kiesett > 0
    assert ertekel([f], szabaly, R)["eszlelesi_arany"] == 1.0
