"""Halmozott hőterhelés, riasztási szabályok és a beavatkozás vezérlése.

Tiszta logika, MQTT nélkül: ugyanezt használja a feldolgozó (élő rendszer), a
kiértékelés (valódi, zajmentes hőmérsékleten) és a kísérletek.

Halmozott hőterhelés (°C·perc):
    H <- H + max(0, T - (küszöb + tolerancia)) * Δt
ahol Δt a két mérés időbélyegének különbsége percben. Kimaradt üzenet után a
Δt nagyobb, így a kiesett idő sem vész el. H szállítmányonként csak nő: ami az
árut egyszer érte, az nem "gyógyul meg".

Két riasztási szabály, ugyanazon a mérési soron:
  - KuszobSzabaly (alapeset): riaszt, amíg T > küszöb. Gyors, de minden
    ajtónyitásnál riaszt.
  - HalmozottSzabaly (javasolt): FIGYELMEZTETES, ha H >= arány * határ;
    MEGSZAKADT, ha H >= határ. Kevesebb téves riasztás, de később szól.
"""
from __future__ import annotations

from dataclasses import dataclass

RENDBEN = "RENDBEN"
FIGYELMEZTETES = "FIGYELMEZTETES"
MEGSZAKADT = "MEGSZAKADT"
SULYOSSAG = {RENDBEN: 0, FIGYELMEZTETES: 1, MEGSZAKADT: 2}


class HalmozottHoterheles:
    def __init__(self, kuszob_C: float, tolerancia_C: float = 0.0):
        self.kuszob_C = kuszob_C + tolerancia_C
        self.H = 0.0
        self.utolso_t_s: float | None = None

    def frissit(self, t_s: float, hom_C: float) -> float:
        """Új mérés. A túllépést az előző mérés óta eltelt teljes időre számolja."""
        if self.utolso_t_s is not None and t_s > self.utolso_t_s:
            dt_perc = (t_s - self.utolso_t_s) / 60.0
            self.H += max(0.0, hom_C - self.kuszob_C) * dt_perc
        if self.utolso_t_s is None or t_s > self.utolso_t_s:
            self.utolso_t_s = t_s
        return self.H


@dataclass
class Dontes:
    szabaly: str
    allapot: str
    valtozott: bool
    H_C_perc: float | None = None


class KuszobSzabaly:
    nev = "kuszob"

    def __init__(self, kuszob_C: float):
        self.kuszob_C = kuszob_C
        self.allapot = RENDBEN
        self.riasztasok = 0

    def frissit(self, t_s: float, hom_C: float) -> Dontes:
        uj = MEGSZAKADT if hom_C > self.kuszob_C else RENDBEN
        valtozott = uj != self.allapot
        if valtozott and uj == MEGSZAKADT:
            self.riasztasok += 1
        self.allapot = uj
        return Dontes(self.nev, uj, valtozott)


class HalmozottSzabaly:
    nev = "halmozott"

    def __init__(self, kuszob_C: float, hatar_C_perc: float, figyelmeztetes_arany: float = 0.5,
                 tolerancia_C: float = 0.0):
        self.h = HalmozottHoterheles(kuszob_C, tolerancia_C)
        self.hatar = hatar_C_perc
        self.figy = figyelmeztetes_arany * hatar_C_perc
        self.allapot = RENDBEN
        self.riasztasok = 0

    def frissit(self, t_s: float, hom_C: float) -> Dontes:
        H = self.h.frissit(t_s, hom_C)
        eps = 1e-9  # lebegőpontos kerekítés: 90 * (10/60) = 14.999999... is érje el a 15-öt
        uj = MEGSZAKADT if H >= self.hatar - eps else FIGYELMEZTETES if H >= self.figy - eps else RENDBEN
        valtozott = uj != self.allapot
        if valtozott and uj == MEGSZAKADT:
            self.riasztasok += 1
        self.allapot = uj
        return Dontes(self.nev, uj, valtozott, H)


class TartalekVezerlo:
    """A beavatkozás: tartalék hűtés kétállású szabályozással.

    A halmozott szabály figyelmeztetése (vagy riasztása) élesíti; onnantól a
    szállítmány végéig készenlétben marad: be_C felett bekapcsol, ki_C alatt
    kikapcsol. (Folyamatos bekapcsolás az árut 2 °C alá, fagypont felé vinné.)
    """

    def __init__(self, be_C: float, ki_C: float):
        if ki_C >= be_C:
            raise ValueError("ki_C < be_C kell (hiszterézis)")
        self.be_C, self.ki_C = be_C, ki_C
        self.elesitve = False
        self.be = False

    def frissit(self, halmozott_allapot: str, hom_C: float) -> bool | None:
        """Visszaad True/False-t, ha parancsot kell küldeni, különben None-t."""
        if SULYOSSAG[halmozott_allapot] >= SULYOSSAG[FIGYELMEZTETES]:
            self.elesitve = True
        if not self.elesitve:
            return None
        if not self.be and hom_C >= self.be_C:
            self.be = True
            return True
        if self.be and hom_C <= self.ki_C:
            self.be = False
            return False
        return None


def valodi_hatar(r: dict) -> float:
    """A lánc megszakadásának definíciója (a valódi hőterhelés határa). Ha nincs külön
    megadva, ugyanaz, mint a szabály határa."""
    return r.get("valodi_hatar_C_perc", r["hatar_C_perc"])


def szabalyok_cfg_bol(r: dict) -> tuple[KuszobSzabaly, HalmozottSzabaly]:
    return (KuszobSzabaly(r["felso_hatar_C"]),
            HalmozottSzabaly(r["felso_hatar_C"], r["hatar_C_perc"], r["figyelmeztetes_arany"],
                             r.get("tolerancia_C", 0.0)))


def valodi_megszakadas(idosor, kuszob_C: float, hatar_C_perc: float) -> tuple[float | None, float]:
    """Kiértékeléshez: a VALÓDI (zajmentes) hőmérséklet-idősoron mikor éri el H a határt.

    idosor: (t_s, hom_C) párok időrendben. Visszaad: (megszakadás ideje vagy None, végső H).
    """
    h = HalmozottHoterheles(kuszob_C)
    mikor = None
    for t, T in idosor:
        if h.frissit(t, T) >= hatar_C_perc - 1e-9 and mikor is None:
            mikor = t
    return mikor, h.H
