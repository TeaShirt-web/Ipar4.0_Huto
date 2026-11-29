"""A halmozott hőterhelés, a riasztási szabályok és a tartalékvezérlő tesztjei."""
import random

import pytest

from hutolanc import beallitasok
from hutolanc.forgatokonyv import ajtonyitas, kompresszorhiba, normal
from hutolanc.hoterheles import (FIGYELMEZTETES, MEGSZAKADT, RENDBEN, HalmozottHoterheles,
                                 HalmozottSzabaly, KuszobSzabaly, TartalekVezerlo,
                                 szabalyok_cfg_bol, valodi_hatar, valodi_megszakadas)
from hutolanc.kamra import Hutokamra
from hutolanc.szenzor import HomersekletSzenzor

CFG = beallitasok.betolt()
R = CFG["riasztas"]


# --- a képlet -----------------------------------------------------------------------

def test_hoterheles_keplet():
    h = HalmozottHoterheles(8.0)
    for t in range(0, 601, 10):                # 10 percig 10 °C, 10 s-onként
        h.frissit(t, 10.0)
    assert h.H == pytest.approx(2.0 * 10)      # 2 °C túllépés * 10 perc


def test_kuszob_alatt_nem_no():
    h = HalmozottHoterheles(8.0)
    for t in range(0, 3600, 10):
        h.frissit(t, 7.99)
    assert h.H == 0.0


def test_hezag_utan_a_teljes_ido_szamit():
    """Kimaradt üzenetek után a Δt az időbélyegekből jön, így az idő nem vész el."""
    h = HalmozottHoterheles(8.0)
    h.frissit(0, 10.0)
    h.frissit(120, 10.0)                       # 11 üzenet kimaradt
    assert h.H == pytest.approx(2.0 * 2)


def test_regi_vagy_ismetelt_idobelyeg_nem_szamit():
    h = HalmozottHoterheles(8.0)
    h.frissit(0, 10.0)
    h.frissit(60, 10.0)
    h.frissit(30, 50.0)                        # régebbi időbélyeg
    h.frissit(60, 50.0)                        # ugyanaz az időbélyeg
    assert h.H == pytest.approx(2.0)


def test_tolerancia():
    h = HalmozottHoterheles(8.0, tolerancia_C=0.5)
    h.frissit(0, 8.4)
    h.frissit(600, 8.4)                        # 8,5 alatt: nem számít
    h.frissit(1200, 9.5)
    assert h.H == pytest.approx(1.0 * 10)


# --- szabályok --------------------------------------------------------------------

def test_kuszob_szabaly_minden_atlepesnel_riaszt():
    s = KuszobSzabaly(8.0)
    allapotok = [s.frissit(t, T).allapot for t, T in enumerate([7, 9, 9, 7, 9, 7])]
    assert allapotok == [RENDBEN, MEGSZAKADT, MEGSZAKADT, RENDBEN, MEGSZAKADT, RENDBEN]
    assert s.riasztasok == 2


def test_halmozott_szabaly_allapotai():
    s = HalmozottSzabaly(8.0, hatar_C_perc=15.0, figyelmeztetes_arany=0.5)
    allapotok = []
    for t in range(0, 20 * 60 + 1, 10):        # 1 °C túllépés: 1 °C·perc percenként
        allapotok.append(s.frissit(t, 9.0).allapot)
    figy = allapotok.index(FIGYELMEZTETES) * 10
    megsz = allapotok.index(MEGSZAKADT) * 10
    assert figy == 450 and megsz == 900        # 7,5 és 15 perc
    assert s.riasztasok == 1
    # visszahűlés után is MEGSZAKADT marad: a terhelés nem "gyógyul meg"
    assert s.frissit(2000, 3.0).allapot == MEGSZAKADT


def test_tartalek_vezerlo():
    v = TartalekVezerlo(be_C=6.0, ki_C=3.5)
    assert v.frissit(RENDBEN, 9.0) is None             # nincs élesítve
    assert v.frissit(FIGYELMEZTETES, 9.0) is True      # élesítés + bekapcsolás
    assert v.frissit(FIGYELMEZTETES, 5.0) is None      # hiszterézis
    assert v.frissit(FIGYELMEZTETES, 3.4) is False     # kikapcsol
    assert v.frissit(RENDBEN, 6.1) is True             # élesítve marad
    with pytest.raises(ValueError):
        TartalekVezerlo(be_C=3.0, ki_C=6.0)


# --- forgatókönyvek: elvárt és megfigyelt viselkedés ----------------------------------

def futtat(fk, beavatkozas=False, mag=42):
    """Kamra + szenzor + szabályok, MQTT nélkül. Visszaadja a döntéseket és a valódi megszakadást."""
    kamra = Hutokamra(CFG["kamra"], fk)
    szenzor = HomersekletSzenzor(CFG["szenzor"], CFG["kamra"]["kezdo_hom_C"], random.Random(mag))
    kuszob, halmozott = szabalyok_cfg_bol(R)
    b = CFG["beavatkozas"]
    vez = TartalekVezerlo(b["be_C"], b["ki_C"])
    valodi, elso = [], {}
    while kamra.t_s < fk.hossz_s:
        a = kamra.lep(1.0)
        valodi.append((a.t_s, a.hom_C))
        m = szenzor.lep(a.t_s, a.hom_C, 1.0)
        if m is None or m.hom_C is None:
            continue
        for d in (kuszob.frissit(m.t_s, m.hom_C), halmozott.frissit(m.t_s, m.hom_C)):
            if d.valtozott and d.allapot != RENDBEN:
                elso.setdefault((d.szabaly, d.allapot), m.t_s)
        if beavatkozas:
            p = vez.frissit(halmozott.allapot, m.hom_C)
            if p is not None:
                kamra.tartalek_hutes_kapcsol(p)
    mikor, H = valodi_megszakadas(valodi, R["felso_hatar_C"], valodi_hatar(R))
    return kuszob, halmozott, elso, mikor, H


def test_normal_szallitmany_nincs_riasztas():
    kuszob, halmozott, elso, mikor, _ = futtat(normal(240))
    assert kuszob.riasztasok == 0 and halmozott.allapot == RENDBEN and mikor is None


def test_ajtonyitas_kuszob_tevesen_riaszt_halmozott_nem():
    """A fő állítás: ajtónyitásnál a küszöbszabály riaszt, a halmozott nem,
    és a valódi lánc sem szakadt meg - a küszöbszabály riasztása tehát téves."""
    kuszob, halmozott, _, mikor, _ = futtat(ajtonyitas())
    assert mikor is None
    assert kuszob.riasztasok >= 1
    assert halmozott.allapot != MEGSZAKADT


@pytest.mark.parametrize("mag", range(10))
def test_kompresszorhiba_riasztas_2_percen_belul(mag):
    """Időzítési követelmény: legkésőbb 120 s-mal a valódi megszakadás után riaszt.
    (A 12-es mért határ - biztonsági ráhagyás - miatt jellemzően már előtte.)"""
    _, halmozott, elso, mikor, _ = futtat(kompresszorhiba(), mag=mag)
    assert mikor is not None
    riasztas = elso[("halmozott", MEGSZAKADT)]
    assert riasztas - mikor <= 120
    assert riasztas - mikor > -10 * 60          # de nem indokolatlanul korán


def test_beavatkozas_megmenti_a_szallitmanyt():
    _, _, _, mikor_nelkul, H_nelkul = futtat(kompresszorhiba(hossz_perc=120))
    _, halmozott, _, mikor_vele, H_vele = futtat(kompresszorhiba(hossz_perc=120), beavatkozas=True)
    assert mikor_nelkul is not None and mikor_vele is None
    assert H_vele < valodi_hatar(R) < H_nelkul
    assert halmozott.allapot in (FIGYELMEZTETES, RENDBEN)
