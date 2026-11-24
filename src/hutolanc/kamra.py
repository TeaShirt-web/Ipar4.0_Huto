"""A hűtőkamra fizikai modellje (a rendszer "valósága", CPS: fizikai komponens).

Egytárolós hőmodell, explicit Euler-lépésekkel:

    dT/dt = k * (T_kinti - T)                  hő beszivárgása a falon át
          + k_ajto * (T_kinti - T)             ha az ajtó nyitva van
          - hutes                              ha a kompresszor megy és nem hibás
          - tartalek_hutes                     ha a tartalék hűtés be van kapcsolva

A kompresszort egy kétállású termosztát vezérli (be: termosztat_be_C felett,
ki: termosztat_ki_C alatt), a kamra VALÓDI hőmérséklete alapján.

Kimondott feltételezések: a kamra és az áru egyetlen, egyenletes hőmérsékletű
tömegként viselkedik; a kinti hőmérséklet állandó; a hűtőteljesítmény állandó.
"""
from __future__ import annotations

from dataclasses import dataclass

from .forgatokonyv import Forgatokonyv


@dataclass
class KamraAllapot:
    t_s: float
    hom_C: float
    kompresszor_megy: bool
    ajto_nyitva: bool
    kompresszor_hibas: bool
    tartalek_hutes: bool


class Hutokamra:
    def __init__(self, param: dict, forgatokonyv: Forgatokonyv):
        self.p = param
        self.fk = forgatokonyv
        self.t_s = 0.0
        self.hom_C = float(param["kezdo_hom_C"])
        self.kompresszor_megy = False
        self.tartalek_hutes = False

    # A 3. részben a feldolgozó parancsa kapcsolja (beavatkozás / aktuátor).
    def tartalek_hutes_kapcsol(self, be: bool) -> None:
        self.tartalek_hutes = bool(be)

    def allapot(self) -> KamraAllapot:
        return KamraAllapot(self.t_s, self.hom_C, self.kompresszor_megy,
                            self.fk.ajto_nyitva(self.t_s), self.fk.kompresszor_hibas(self.t_s),
                            self.tartalek_hutes)

    def lep(self, dt_s: float) -> KamraAllapot:
        p, t, T = self.p, self.t_s, self.hom_C

        # termosztát (hiszterézissel)
        if T >= p["termosztat_be_C"]:
            self.kompresszor_megy = True
        elif T <= p["termosztat_ki_C"]:
            self.kompresszor_megy = False

        hibas = self.fk.kompresszor_hibas(t)
        k = p["szivargas_k_per_perc"] + (p["ajto_nyitva_k_per_perc"] if self.fk.ajto_nyitva(t) else 0.0)
        dTdt = k * (p["kinti_hom_C"] - T)                              # °C/perc
        if self.kompresszor_megy and not hibas:
            dTdt -= p["kompresszor_hutes_C_per_perc"]
        if self.tartalek_hutes:
            dTdt -= p["tartalek_hutes_C_per_perc"]

        self.hom_C = T + dTdt * dt_s / 60.0
        self.t_s = t + dt_s
        return self.allapot()
