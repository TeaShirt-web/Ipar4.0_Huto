"""A szenzormodell tesztjei: zaj, késés, felbontás, mintavétel, kiesés."""
import math
import random
import statistics

from hutolanc import beallitasok
from hutolanc.szenzor import HomersekletSzenzor

CFG = beallitasok.betolt()


def szenzor(**felulir):
    p = dict(CFG["szenzor"], **felulir)
    return HomersekletSzenzor(p, kezdo_hom_C=5.0, rng=random.Random(1))


def mintak(sz, valodi, hossz_s, dt=1.0):
    out, t = [], 0.0
    while t < hossz_s:
        t += dt
        m = sz.lep(t, valodi(t) if callable(valodi) else valodi, dt)
        if m is not None:
            out.append(m)
    return out


def test_mintaveteli_ido_es_sorszam():
    ms = mintak(szenzor(), 5.0, 600)
    idok = [m.t_s for m in ms]
    kulonbsegek = {round(b - a, 6) for a, b in zip(idok, idok[1:])}
    assert kulonbsegek == {CFG["szenzor"]["mintavetel_s"]}
    assert [m.sorszam for m in ms] == list(range(1, len(ms) + 1))


def test_zaj_szorasa_a_megadott():
    ms = mintak(szenzor(), 5.0, 10 * 3600)
    ertekek = [m.hom_C for m in ms]
    assert abs(statistics.mean(ertekek) - 5.0) < 0.02
    assert abs(statistics.stdev(ertekek) - CFG["szenzor"]["zaj_szoras_C"]) < 0.03


def test_felbontas():
    f = CFG["szenzor"]["felbontas_C"]
    for m in mintak(szenzor(), 5.03, 600):
        assert abs(m.hom_C / f - round(m.hom_C / f)) < 1e-6


def test_kesleltetes_ugrasvalasz():
    """5 -> 15 °C ugrás után tau idő alatt kb. 63%-ot követ (zaj nélkül vizsgálva)."""
    tau = CFG["szenzor"]["idoallando_s"]
    sz = szenzor(zaj_szoras_C=0.0, felbontas_C=0.001, mintavetel_s=1.0)
    ms = mintak(sz, 15.0, 5 * tau)
    at_tau = next(m.hom_C for m in ms if m.t_s >= tau)
    elvart = 5.0 + 10.0 * (1 - math.exp(-1))
    assert abs(at_tau - elvart) < 0.1
    assert abs(ms[-1].hom_C - 15.0) < 0.1


def test_kieses():
    ms = mintak(szenzor(kiesesi_valoszinuseg=0.2), 5.0, 3 * 3600)
    arany = sum(m.hom_C is None for m in ms) / len(ms)
    assert 0.15 < arany < 0.25
    # a sorszám kiesett mintánál is nő, így a vevő észreveheti a hiányt
    assert [m.sorszam for m in ms] == list(range(1, len(ms) + 1))


def test_ismetelhetoseg_azonos_maggal():
    a = [m.hom_C for m in mintak(szenzor(), 5.0, 300)]
    b = [m.hom_C for m in mintak(szenzor(), 5.0, 300)]
    assert a == b
