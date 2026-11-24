"""A hőmérséklet-érzékelő modellje (CPS: jelátalakító komponens).

A szenzor nem a valódi hőmérsékletet adja, hanem annak tökéletlen mását:
  1. Késés: elsőrendű tag, időállandó tau. Egy hirtelen ugrásnak tau idő
     alatt kb. 63%-át követi (a szenzor testének is fel kell melegednie).
  2. Zaj: minden mintához független Gauss-zaj (szórás: zaj_szoras_C).
  3. Felbontás: a kiadott érték felbontas_C többszörösére kerekítve.
  4. Mintavétel: csak mintavetel_s másodpercenként ad értéket.
  5. Kiesés: kiesesi_valoszinuseg eséllyel egy minta elveszik (None).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass


@dataclass
class Meres:
    t_s: float           # a mintavétel ideje (szimulációs idő)
    hom_C: float | None  # None = kiesett minta
    sorszam: int


class HomersekletSzenzor:
    def __init__(self, param: dict, kezdo_hom_C: float, rng: random.Random | None = None):
        self.p = param
        self.rng = rng or random.Random()
        self.erzekelt_C = float(kezdo_hom_C)  # a szenzortest (késleltetett) hőmérséklete
        self.kovetkezo_minta_s = float(param["mintavetel_s"])  # első minta egy periódus után
        self.sorszam = 0

    def _kerekit(self, x: float) -> float:
        f = self.p["felbontas_C"]
        return round(round(x / f) * f, 6)

    def lep(self, t_s: float, valodi_hom_C: float, dt_s: float) -> Meres | None:
        """Egy szimulációs lépés. Mintavételkor Meres-t ad vissza, egyébként None-t."""
        tau = self.p["idoallando_s"]
        # Elsőrendű tag pontos diszkretizálása (dt > tau esetén is stabil).
        alfa = 1.0 - math.exp(-dt_s / tau) if tau > 0 else 1.0
        self.erzekelt_C += alfa * (valodi_hom_C - self.erzekelt_C)

        if t_s + 1e-9 < self.kovetkezo_minta_s:
            return None
        self.kovetkezo_minta_s += self.p["mintavetel_s"]
        self.sorszam += 1
        if self.rng.random() < self.p["kiesesi_valoszinuseg"]:
            return Meres(t_s, None, self.sorszam)
        zajos = self.erzekelt_C + self.rng.gauss(0.0, self.p["zaj_szoras_C"])
        return Meres(t_s, self._kerekit(zajos), self.sorszam)
