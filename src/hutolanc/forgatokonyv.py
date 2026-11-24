"""Forgatókönyvek: egy szimulált szállítmány hossza és a benne bekövetkező események.

Eseménytípusok (hibainjektálás):
  - "ajtonyitas":      az ajtó nyitva van a megadott ideig (rakodás, ellenőrzés);
                       rövid, ártalmatlan kilengés, erre ideálisan NEM riasztunk.
  - "kompresszorhiba": a kompresszor nem hűt; hossz=None esetén a szállítmány végéig.
                       Valódi hiba, erre riasztani kell.

A forgatókönyv a "valóság" része: a szimulátor tudja, mi történt, a feldolgozó nem.
Ezért lehet később lemérni a téves riasztásokat és a riasztási késést.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

AJTONYITAS = "ajtonyitas"
KOMPRESSZORHIBA = "kompresszorhiba"
TIPUSOK = (AJTONYITAS, KOMPRESSZORHIBA)


@dataclass(frozen=True)
class Esemeny:
    tipus: str
    kezdet_s: float
    hossz_s: float | None = None  # None = a szállítmány végéig tart

    def __post_init__(self):
        if self.tipus not in TIPUSOK:
            raise ValueError(f"Ismeretlen eseménytípus: {self.tipus}")
        if self.kezdet_s < 0 or (self.hossz_s is not None and self.hossz_s <= 0):
            raise ValueError("A kezdet nem lehet negatív, a hossz pozitív kell legyen.")

    def aktiv(self, t_s: float) -> bool:
        if t_s < self.kezdet_s:
            return False
        return self.hossz_s is None or t_s < self.kezdet_s + self.hossz_s


@dataclass
class Forgatokonyv:
    nev: str
    hossz_s: float
    esemenyek: list[Esemeny] = field(default_factory=list)

    def aktiv(self, tipus: str, t_s: float) -> bool:
        return any(e.tipus == tipus and e.aktiv(t_s) for e in self.esemenyek)

    def ajto_nyitva(self, t_s: float) -> bool:
        return self.aktiv(AJTONYITAS, t_s)

    def kompresszor_hibas(self, t_s: float) -> bool:
        return self.aktiv(KOMPRESSZORHIBA, t_s)


# --- Kész forgatókönyvek a demóhoz és a tesztekhez --------------------------------

def normal(hossz_perc: float = 120) -> Forgatokonyv:
    return Forgatokonyv("normal", hossz_perc * 60)


def ajtonyitas(hossz_perc: float = 60, kezdet_perc: float = 20, nyitva_perc: float = 2) -> Forgatokonyv:
    return Forgatokonyv("ajtonyitas", hossz_perc * 60,
                        [Esemeny(AJTONYITAS, kezdet_perc * 60, nyitva_perc * 60)])


def kompresszorhiba(hossz_perc: float = 90, kezdet_perc: float = 20) -> Forgatokonyv:
    return Forgatokonyv("kompresszorhiba", hossz_perc * 60,
                        [Esemeny(KOMPRESSZORHIBA, kezdet_perc * 60)])


ELORE_DEFINIALT = {"normal": normal, "ajtonyitas": ajtonyitas, "kompresszorhiba": kompresszorhiba}


def veletlen_szallitmany(rng: random.Random, hossz_perc: float = 240,
                         ajtonyitas_per_ora: float = 1.0,
                         ajto_perc: tuple[float, float] = (0.5, 3.0),
                         hiba_valoszinuseg: float = 0.3) -> Forgatokonyv:
    """Véletlen szállítmány a kísérletekhez (5. rész).

    Az ajtónyitások Poisson-folyamat szerint jönnek (átlagosan `ajtonyitas_per_ora`
    óránként), hosszuk egyenletes eloszlású `ajto_perc` között. `hiba_valoszinuseg`
    eséllyel a szállítmány közepe táján kompresszorhiba lép fel.
    """
    hossz_s = hossz_perc * 60
    esemenyek: list[Esemeny] = []
    t = 0.0
    while True:
        t += rng.expovariate(ajtonyitas_per_ora / 3600)
        if t >= hossz_s:
            break
        esemenyek.append(Esemeny(AJTONYITAS, t, rng.uniform(*ajto_perc) * 60))
    if rng.random() < hiba_valoszinuseg:
        esemenyek.append(Esemeny(KOMPRESSZORHIBA, rng.uniform(0.25, 0.6) * hossz_s))
    return Forgatokonyv("veletlen", hossz_s, sorted(esemenyek, key=lambda e: e.kezdet_s))
