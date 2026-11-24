"""Kamra + szenzor szimulációja MQTT nélkül (gyorsított idő).

Az 1. rész ellenőrzésére szolgál: a valódi és a mért hőmérsékletet CSV-be írja,
és ha a matplotlib telepítve van, grafikont is készít.

Futtatás a repó gyökeréből:
    python -m hutolanc.szimulacio ajtonyitas --png
    python -m hutolanc.szimulacio kompresszorhiba --png
(Előtte: Windows PowerShellben  $env:PYTHONPATH="src" , bash-ben  export PYTHONPATH=src)
"""
from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

from . import beallitasok
from .forgatokonyv import ELORE_DEFINIALT, Forgatokonyv
from .kamra import Hutokamra
from .szenzor import HomersekletSzenzor

MEZOK = ["t_s", "valodi_hom_C", "mert_hom_C", "sorszam",
         "ajto_nyitva", "kompresszor_megy", "kompresszor_hibas"]


def futtat(fk: Forgatokonyv, cfg: dict, mag: int | None = None) -> list[dict]:
    """Lefuttat egy forgatókönyvet; mintavételenként egy sort ad vissza."""
    rng = random.Random(cfg["szimulacio"]["veletlen_mag"] if mag is None else mag)
    kamra = Hutokamra(cfg["kamra"], fk)
    szenzor = HomersekletSzenzor(cfg["szenzor"], cfg["kamra"]["kezdo_hom_C"], rng)
    dt = cfg["szimulacio"]["lepes_s"]
    sorok = []
    while kamra.t_s < fk.hossz_s:
        a = kamra.lep(dt)
        m = szenzor.lep(a.t_s, a.hom_C, dt)
        if m is not None:
            sorok.append({
                "t_s": round(a.t_s, 3), "valodi_hom_C": round(a.hom_C, 4),
                "mert_hom_C": m.hom_C, "sorszam": m.sorszam,
                "ajto_nyitva": int(a.ajto_nyitva), "kompresszor_megy": int(a.kompresszor_megy),
                "kompresszor_hibas": int(a.kompresszor_hibas),
            })
    return sorok


def csv_ir(sorok: list[dict], ut: Path) -> None:
    ut.parent.mkdir(parents=True, exist_ok=True)
    with open(ut, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MEZOK)
        w.writeheader()
        w.writerows(sorok)


def abra(sorok: list[dict], ut: Path, cim: str, also: float, felso: float) -> bool:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("A matplotlib nincs telepítve, grafikon nem készült.")
        return False
    t = [s["t_s"] / 60 for s in sorok]
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(t, [s["valodi_hom_C"] for s in sorok], label="valódi hőmérséklet", lw=2)
    ax.plot(t, [s["mert_hom_C"] for s in sorok], ".", ms=3, label="mért (szenzor)", alpha=0.7)
    ax.axhline(felso, color="red", ls="--", lw=1, label=f"{felso:g} °C felső határ")
    ax.axhline(also, color="blue", ls="--", lw=1, label=f"{also:g} °C alsó határ")
    for kulcs, szin, nev in (("ajto_nyitva", "orange", "ajtó nyitva"),
                             ("kompresszor_hibas", "red", "kompresszorhiba")):
        ax.fill_between(t, 0, 1, where=[bool(s[kulcs]) for s in sorok], color=szin,
                        alpha=0.15, transform=ax.get_xaxis_transform(), label=nev)
    ax.set_xlabel("idő [perc]")
    ax.set_ylabel("hőmérséklet [°C]")
    ax.set_title(cim)
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    ut.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ut, dpi=120)
    plt.close(fig)
    return True


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Kamra- és szenzorszimuláció MQTT nélkül.")
    ap.add_argument("forgatokonyv", choices=sorted(ELORE_DEFINIALT))
    ap.add_argument("--kimenet", default="results/szimulacio", help="kimeneti mappa")
    ap.add_argument("--png", action="store_true", help="grafikon készítése (matplotlib kell)")
    ap.add_argument("--mag", type=int, default=None, help="véletlen mag (ismételhetőség)")
    a = ap.parse_args(argv)

    cfg = beallitasok.betolt()
    fk = ELORE_DEFINIALT[a.forgatokonyv]()
    sorok = futtat(fk, cfg, a.mag)
    ki = Path(a.kimenet)
    csv_ir(sorok, ki / f"{fk.nev}.csv")
    valodi = [s["valodi_hom_C"] for s in sorok]
    print(f"{fk.nev}: {len(sorok)} minta, {fk.hossz_s / 60:.0f} perc, "
          f"valódi hőmérséklet {min(valodi):.2f} … {max(valodi):.2f} °C -> {ki / (fk.nev + '.csv')}")
    if a.png:
        r = cfg["riasztas"]
        if abra(sorok, ki / f"{fk.nev}.png", f"Forgatókönyv: {fk.nev}", r["also_hatar_C"], r["felso_hatar_C"]):
            print(f"grafikon: {ki / (fk.nev + '.png')}")


if __name__ == "__main__":
    main()
