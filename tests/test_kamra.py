"""A hűtőkamra-modell tesztjei: elvárt és megfigyelt viselkedés összevetése."""
import pytest

from hutolanc import beallitasok
from hutolanc.forgatokonyv import (AJTONYITAS, KOMPRESSZORHIBA, Esemeny, Forgatokonyv,
                                   ajtonyitas, kompresszorhiba, normal)
from hutolanc.kamra import Hutokamra

CFG = beallitasok.betolt()


def lefuttat(fk, tartalek_ettol_s=None):
    k = Hutokamra(CFG["kamra"], fk)
    sor = []
    while k.t_s < fk.hossz_s:
        if tartalek_ettol_s is not None and k.t_s >= tartalek_ettol_s:
            k.tartalek_hutes_kapcsol(True)
        sor.append(k.lep(1.0))
    return sor


def test_normal_uzemben_a_tartomanyban_marad():
    """Hiba nélkül a termosztát a 2-8 °C-os tartományon belül tartja a kamrát."""
    sor = lefuttat(normal(180))
    homok = [a.hom_C for a in sor]
    assert min(homok) >= CFG["riasztas"]["also_hatar_C"]
    assert max(homok) <= CFG["riasztas"]["felso_hatar_C"]
    # a termosztát ténylegesen ciklizál (be- és kikapcsol)
    valtasok = sum(1 for a, b in zip(sor, sor[1:]) if a.kompresszor_megy != b.kompresszor_megy)
    assert valtasok >= 4


def test_ajtonyitas_rovid_kilenges_utana_visszaall():
    """Egy 2 perces ajtónyitás 8 °C fölé viszi, de 15 percen belül visszaáll."""
    fk = ajtonyitas(hossz_perc=60, kezdet_perc=20, nyitva_perc=2)
    sor = lefuttat(fk)
    csucs = max(sor, key=lambda a: a.hom_C)
    assert 9.0 < csucs.hom_C < 14.0
    assert 20 * 60 <= csucs.t_s <= 25 * 60
    utana = [a.hom_C for a in sor if a.t_s >= (20 + 2 + 15) * 60]
    assert max(utana) < CFG["riasztas"]["felso_hatar_C"]


def test_kompresszorhiba_folyamatos_melegedes():
    """Kompresszorhibánál a hőmérséklet monoton nő, és 30 percen belül 8 °C fölé megy."""
    sor = lefuttat(kompresszorhiba(hossz_perc=90, kezdet_perc=20))
    hiba_alatt = [a.hom_C for a in sor if a.t_s >= 20 * 60]
    assert all(b >= a for a, b in zip(hiba_alatt, hiba_alatt[1:]))
    atlepes = next(a.t_s for a in sor if a.hom_C > 8.0)
    assert atlepes - 20 * 60 < 30 * 60
    # felülről a kinti hőmérséklet korlátozza (fizikai józanész)
    assert hiba_alatt[-1] < CFG["kamra"]["kinti_hom_C"]


def test_tartalek_hutes_megallitja_a_melegedest():
    """Ha kompresszorhibánál időben bekapcsol a tartalék hűtés, a kamra 8 °C alatt marad."""
    sor = lefuttat(kompresszorhiba(hossz_perc=120, kezdet_perc=20), tartalek_ettol_s=25 * 60)
    assert max(a.hom_C for a in sor) < CFG["riasztas"]["felso_hatar_C"]


def test_esemeny_aktivitas_es_ervenyesseg():
    e = Esemeny(AJTONYITAS, 100, 60)
    assert not e.aktiv(99) and e.aktiv(100) and e.aktiv(159.9) and not e.aktiv(160)
    vegtelen = Esemeny(KOMPRESSZORHIBA, 50)
    assert vegtelen.aktiv(1e9)
    with pytest.raises(ValueError):
        Esemeny("ismeretlen", 0, 1)
    with pytest.raises(ValueError):
        Esemeny(AJTONYITAS, -1, 1)
    fk = Forgatokonyv("x", 600, [e, vegtelen])
    assert fk.ajto_nyitva(120) and fk.kompresszor_hibas(60) and not fk.kompresszor_hibas(10)
