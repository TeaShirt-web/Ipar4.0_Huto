"""Kiértékelés: a riasztási szabályok mérése sok szimulált szállítmányon.

Definíciók (a jelentésben is így szerepelnek):
  - Valódi megszakadás (t*): amikor a szimulátor zajmentes, másodpercenkénti
    valódi hőmérsékletéből számolt halmozott hőterhelés eléri a határt.
  - Riasztási epizód: egy szabály egybefüggő MEGSZAKADT állapota [kezdet, vég).
    A halmozott szabály epizódja sosem ér véget (H csak nő).
  - Helyes riasztás: az első epizód, amely t*-kor még tart vagy t* után kezdődik.
    Késése = kezdet - t* (negatív: a szabály előbb szólt, mint a valódi megszakadás).
  - Téves riasztás: minden epizód, amely t* előtt véget ért, illetve minden
    epizód olyan szállítmányban, ahol a lánc ténylegesen nem szakadt meg.
  - Elmulasztott megszakadás: van t*, de nincs helyes riasztás.

A szimuláció (fizika + szenzor) szállítmányonként egyszer fut; a különböző
szabálybeállítások ugyanazon a mért soron értékelhetők ki (érzékenységvizsgálat).
A beavatkozás viszont megváltoztatja a fizikát, ezért ott újra kell futtatni.
"""
from __future__ import annotations

import bisect
import math
import random
import statistics
from dataclasses import dataclass, field

from .forgatokonyv import KOMPRESSZORHIBA, Forgatokonyv
from .hoterheles import (MEGSZAKADT, HalmozottHoterheles, HalmozottSzabaly, KuszobSzabaly,
                         TartalekVezerlo)
from .hoterheles import valodi_hatar as hatar_definicio
from .kamra import Hutokamra
from .szenzor import HomersekletSzenzor


@dataclass
class Futas:
    """Egy szimulált szállítmány nyers eredménye."""
    fk: Forgatokonyv
    meresek: list[tuple[float, float]]           # (t_s, mért °C) - csak a megérkezett mérések
    valodi_t: list[float]                        # másodpercenként
    valodi_H: list[float]                        # a valódi halmozott hőterhelés ugyanazokban a pontokban
    kiesett: int = 0
    parancsok: list[tuple[float, bool]] = field(default_factory=list)

    def valodi_megszakadas(self, hatar: float) -> float | None:
        i = bisect.bisect_left(self.valodi_H, hatar - 1e-9)
        return self.valodi_t[i] if i < len(self.valodi_H) else None

    @property
    def hiba_kezdet(self) -> float | None:
        k = [e.kezdet_s for e in self.fk.esemenyek if e.tipus == KOMPRESSZORHIBA]
        return min(k) if k else None


def szimulal(fk: Forgatokonyv, cfg: dict, mag: int, beavatkozas: dict | None = None,
             riasztas: dict | None = None) -> Futas:
    """Kamra + szenzor (+ opcionálisan a halmozott szabály és a tartalékvezérlő zárt hurokban)."""
    rng = random.Random(mag)
    kamra = Hutokamra(cfg["kamra"], fk)
    szenzor = HomersekletSzenzor(cfg["szenzor"], cfg["kamra"]["kezdo_hom_C"], rng)
    r = riasztas or cfg["riasztas"]
    valodi = HalmozottHoterheles(r["felso_hatar_C"])
    szabaly = vezerlo = None
    if beavatkozas:
        szabaly = HalmozottSzabaly(r["felso_hatar_C"], r["hatar_C_perc"], r["figyelmeztetes_arany"],
                                   r.get("tolerancia_C", 0.0))
        vezerlo = TartalekVezerlo(beavatkozas["be_C"], beavatkozas["ki_C"])
    dt = cfg["szimulacio"]["lepes_s"]
    f = Futas(fk, [], [], [])
    while kamra.t_s < fk.hossz_s:
        a = kamra.lep(dt)
        f.valodi_t.append(a.t_s)
        f.valodi_H.append(valodi.frissit(a.t_s, a.hom_C))
        m = szenzor.lep(a.t_s, a.hom_C, dt)
        if m is None:
            continue
        if m.hom_C is None:
            f.kiesett += 1
            continue
        f.meresek.append((m.t_s, m.hom_C))
        if szabaly:
            d = szabaly.frissit(m.t_s, m.hom_C)
            p = vezerlo.frissit(d.allapot, m.hom_C)
            if p is not None:
                kamra.tartalek_hutes_kapcsol(p)
                f.parancsok.append((m.t_s, p))
    return f


def epizodok(szabaly, meresek) -> list[list]:
    """A szabály riasztási epizódjai a mért soron: [[kezdet, vég vagy None], ...]."""
    out: list[list] = []
    for t, T in meresek:
        d = szabaly.frissit(t, T)
        if d.valtozott:
            if d.allapot == MEGSZAKADT:
                out.append([t, None])
            elif out and out[-1][1] is None:
                out[-1][1] = t
    return out


@dataclass
class Osztalyozas:
    teves: int
    helyes_kezdet: float | None
    t_csillag: float | None

    @property
    def keses_s(self) -> float | None:
        if self.helyes_kezdet is None or self.t_csillag is None:
            return None
        return self.helyes_kezdet - self.t_csillag


def osztalyoz(ep: list[list], t_csillag: float | None) -> Osztalyozas:
    if t_csillag is None:
        return Osztalyozas(len(ep), None, None)
    teves, helyes = 0, None
    for kezdet, veg in ep:
        if veg is not None and veg <= t_csillag:
            teves += 1
        elif helyes is None:
            helyes = kezdet
    return Osztalyozas(teves, helyes, t_csillag)


def szabaly_keszit(nev: str, r: dict):
    if nev == "kuszob":
        return KuszobSzabaly(r["felso_hatar_C"])
    return HalmozottSzabaly(r["felso_hatar_C"], r["hatar_C_perc"], r["figyelmeztetes_arany"],
                            r.get("tolerancia_C", 0.0))


def ok(f: Futas, t_csillag: float | None) -> str | None:
    """A valódi megszakadás oka: 'hiba' (kompresszorhiba után) vagy 'ajto' (összeadódó ajtónyitások)."""
    if t_csillag is None:
        return None
    return "hiba" if f.hiba_kezdet is not None and f.hiba_kezdet <= t_csillag else "ajto"


def ertekel(futasok: list[Futas], szabaly_nev: str, r: dict, valodi_hatar: float | None = None) -> dict:
    """Egy szabálybeállítás mutatói sok szállítmányon.

    r: a szabály beállításai (a mért soron ezzel dönt); valodi_hatar: a valódi megszakadás
    definíciója (alapból r["valodi_hatar_C_perc"]). A kettő szétválasztásával mérhető,
    mit ad egy biztonsági ráhagyás (a szabály határa kisebb, mint a valódi határ).
    """
    vh = hatar_definicio(r) if valodi_hatar is None else valodi_hatar
    o, okok = [], []
    for f in futasok:
        tc = f.valodi_megszakadas(vh)
        o.append(osztalyoz(epizodok(szabaly_keszit(szabaly_nev, r), f.meresek), tc))
        okok.append(ok(f, tc))
    pozitiv = [x for x in o if x.t_csillag is not None]
    negativ = [x for x in o if x.t_csillag is None]
    kesesek = sorted(x.keses_s for x in pozitiv if x.keses_s is not None)
    teves_db = sum(x.teves for x in o)

    def kv(q):
        return kesesek[min(len(kesesek) - 1, int(q * len(kesesek)))] if kesesek else None

    okonkent = {}
    for nev in ("hiba", "ajto"):
        kk = sorted(x.keses_s for x, k in zip(o, okok) if k == nev and x.keses_s is not None)
        n = sum(k == nev for k in okok)
        okonkent[nev] = {"db": n, "eszlelt": len(kk),
                         "median_s": statistics.median(kk) if kk else None,
                         "max_s": kk[-1] if kk else None,
                         "legfeljebb_120s_arany": (sum(k <= 120 for k in kk) / n) if n else None}

    return {
        "szabaly": szabaly_nev, "hatar_C_perc": r["hatar_C_perc"], "valodi_hatar_C_perc": vh,
        "tolerancia_C": r.get("tolerancia_C", 0.0),
        "szallitmany": len(o), "valodi_megszakadas": len(pozitiv),
        "teves_riasztas_ossz": teves_db,
        "teves_riasztas_per_szallitmany": teves_db / len(o) if o else 0.0,
        "teves_riasztasos_szallitmany_arany": sum(x.teves > 0 for x in o) / len(o) if o else 0.0,
        "teves_arany_megszakadas_nelkul": (sum(x.teves > 0 for x in negativ) / len(negativ)) if negativ else None,
        "eszlelesi_arany": (len(kesesek) / len(pozitiv)) if pozitiv else None,
        "keses_s": {"min": kesesek[0] if kesesek else None,
                    "median": statistics.median(kesesek) if kesesek else None,
                    "p95": kv(0.95), "max": kesesek[-1] if kesesek else None},
        "keses_legfeljebb_120s_arany": (sum(k <= 120 for k in kesesek) / len(pozitiv)) if pozitiv else None,
        "okonkent": okonkent,
        "kesesek_s": kesesek,
        "teves_szallitmanyonkent": [x.teves for x in o],
        "ci95": {
            "teves_per_szallitmany": bootstrap_ci([x.teves for x in o], statistics.mean),
            "teves_szallitmany_arany": wilson_ci(sum(x.teves > 0 for x in o), len(o)),
            "legfeljebb_120s_arany": wilson_ci(sum(k <= 120 for k in kesesek), len(pozitiv)) if pozitiv else None,
            "keses_median_s": bootstrap_ci(kesesek, statistics.median) if kesesek else None,
        },
    }


# --- statisztikai validálás -------------------------------------------------------------------

def wilson_ci(k: int, n: int, z: float = 1.959964) -> tuple[float, float] | None:
    """Arány 95%-os Wilson-féle konfidenciaintervalluma (k siker n kísérletből)."""
    if n == 0:
        return None
    p = k / n
    nevezo = 1 + z * z / n
    kozep = (p + z * z / (2 * n)) / nevezo
    fel = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / nevezo
    return (max(0.0, kozep - fel), min(1.0, kozep + fel))


def bootstrap_ci(adat, statisztika, b: int = 2000, mag: int = 12345) -> tuple[float, float] | None:
    """Percentilis-bootstrap 95%-os konfidenciaintervallum (b újramintavétel, rögzített maggal)."""
    adat = list(adat)
    if not adat:
        return None
    rng = random.Random(mag)
    n = len(adat)
    becslesek = sorted(statisztika([adat[rng.randrange(n)] for _ in range(n)]) for _ in range(b))
    return (becslesek[int(0.025 * b)], becslesek[int(0.975 * b) - 1])
