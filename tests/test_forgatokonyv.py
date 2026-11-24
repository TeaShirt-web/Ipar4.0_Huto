"""A forgatókönyvek és a szimuláció tesztjei."""
import random

from hutolanc import beallitasok
from hutolanc.forgatokonyv import AJTONYITAS, KOMPRESSZORHIBA, veletlen_szallitmany, ajtonyitas
from hutolanc.szimulacio import futtat

CFG = beallitasok.betolt()


def test_veletlen_szallitmany_ismetelheto_es_ervenyes():
    a = veletlen_szallitmany(random.Random(7))
    b = veletlen_szallitmany(random.Random(7))
    assert a.esemenyek == b.esemenyek
    for e in a.esemenyek:
        assert 0 <= e.kezdet_s < a.hossz_s
    assert [e.kezdet_s for e in a.esemenyek] == sorted(e.kezdet_s for e in a.esemenyek)


def test_veletlen_szallitmanyok_statisztikaja():
    rng = random.Random(3)
    fk_k = [veletlen_szallitmany(rng, hossz_perc=240, ajtonyitas_per_ora=1.0,
                                 hiba_valoszinuseg=0.3) for _ in range(400)]
    ajtok = sum(sum(e.tipus == AJTONYITAS for e in fk.esemenyek) for fk in fk_k) / len(fk_k)
    hibak = sum(any(e.tipus == KOMPRESSZORHIBA for e in fk.esemenyek) for fk in fk_k) / len(fk_k)
    assert 3.5 < ajtok < 4.5          # átlagosan 4 óra * 1/óra
    assert 0.24 < hibak < 0.36


def test_szimulacio_kimenete():
    sorok = futtat(ajtonyitas(hossz_perc=30), CFG)
    assert len(sorok) == 30 * 60 / CFG["szenzor"]["mintavetel_s"]
    assert any(s["ajto_nyitva"] for s in sorok)
    assert {"t_s", "valodi_hom_C", "mert_hom_C", "sorszam"} <= set(sorok[0])
