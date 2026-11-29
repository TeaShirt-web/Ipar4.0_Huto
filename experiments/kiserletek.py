"""A dolgozat kísérletei: sok véletlen szállítmány, MQTT nélkül, gyorsított időben.

Ugyanazt a fizikát, szenzormodellt és döntési logikát használja, mint az élő
rendszer (src/hutolanc); az MQTT-lánc hatását külön mérjük (tests/test_vegpont.py,
feldolgozó összesítése). Futtatás a repó gyökeréből:

    python experiments/kiserletek.py            (teljes: kb. 1-3 perc)
    python experiments/kiserletek.py --gyors    (kevesebb szállítmány, próbához)

Kimenet: results/kiserletek/  (CSV, PNG, osszefoglalo.json, EREDMENYEK.md)

Kísérletek:
  1. Érzékenység: a halmozott szabály MÉRT határa 5..20 °C·perc, a valódi határ fix 15.
  2. Összehasonlítás: küszöbszabály vs. halmozott szabály (15) vs. halmozott ráhagyással.
  3. Beavatkozás: kompresszorhibás szállítmányok tartalék hűtéssel és nélküle,
     különböző figyelmeztetési szintekkel.
  4. Robusztusság: szenzorkiesés és szenzorzaj hatása.
"""
from __future__ import annotations

import argparse
import copy
import csv
import json
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

GYOKER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GYOKER / "src"))

from hutolanc import beallitasok  # noqa: E402
from hutolanc.forgatokonyv import veletlen_szallitmany  # noqa: E402
from hutolanc.hoterheles import valodi_hatar  # noqa: E402
from hutolanc.kiertekeles import ertekel, szimulal, wilson_ci  # noqa: E402

KI = GYOKER / "results" / "kiserletek"
SZALLITMANY = dict(hossz_perc=240, ajtonyitas_per_ora=0.5, ajto_perc=(0.5, 2.0), hiba_valoszinuseg=0.3)
MERT_HATAROK = [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 17.5, 20]


# --- szimulációk (párhuzamosan) -----------------------------------------------------------

def _egy(args):
    i, cfg, szall, beav = args
    fk = veletlen_szallitmany(random.Random(10_000 + i), **szall)
    return szimulal(fk, cfg, mag=i, beavatkozas=beav)


def szimulacios_sor(n, cfg, szall=SZALLITMANY, beav=None, pool=None):
    feladat = [(i, cfg, szall, beav) for i in range(n)]
    return list(pool.map(_egy, feladat, chunksize=8)) if pool else [_egy(f) for f in feladat]


# --- segédek ----------------------------------------------------------------------------

def csv_ir(nev, sorok):
    KI.mkdir(parents=True, exist_ok=True)
    with open(KI / nev, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(sorok[0]))
        w.writeheader()
        w.writerows(sorok)


def lapos(e: dict) -> dict:
    """Az ertekel() eredménye egy CSV-sorként."""
    return {
        "szabaly": e["szabaly"], "mert_hatar": e["hatar_C_perc"], "valodi_hatar": e["valodi_hatar_C_perc"],
        "szallitmany": e["szallitmany"], "valodi_megszakadas": e["valodi_megszakadas"],
        "teves_per_szallitmany": round(e["teves_riasztas_per_szallitmany"], 3),
        "teves_szallitmany_arany": round(e["teves_riasztasos_szallitmany_arany"], 3),
        "eszlelesi_arany": e["eszlelesi_arany"],
        "keses_median_s": e["keses_s"]["median"], "keses_p95_s": e["keses_s"]["p95"],
        "keses_max_s": e["keses_s"]["max"],
        "legfeljebb_120s_arany": None if e["keses_legfeljebb_120s_arany"] is None
        else round(e["keses_legfeljebb_120s_arany"], 3),
        "hiba_median_s": e["okonkent"]["hiba"]["median_s"], "hiba_max_s": e["okonkent"]["hiba"]["max_s"],
        "ajto_db": e["okonkent"]["ajto"]["db"], "ajto_max_s": e["okonkent"]["ajto"]["max_s"],
        "teves_per_szallitmany_ci95": ci_szoveg(e["ci95"]["teves_per_szallitmany"], 3),
        "teves_szallitmany_arany_ci95": ci_szoveg(e["ci95"]["teves_szallitmany_arany"], 3),
        "legfeljebb_120s_arany_ci95": ci_szoveg(e["ci95"]["legfeljebb_120s_arany"], 3),
        "keses_median_s_ci95": ci_szoveg(e["ci95"]["keses_median_s"], 0),
    }


def ci_szoveg(ci, d):
    return "" if ci is None else f"{ci[0]:.{d}f}..{ci[1]:.{d}f}"


def ci_szazalek(s):
    if not s:
        return "–"
    a, b = (float(x) for x in s.split(".."))
    return f"{100 * a:.0f}–{100 * b:.0f}%"


def ci_perc(s):
    if not s:
        return "–"
    a, b = (float(x) for x in s.split(".."))
    return f"{a / 60:+.1f}…{b / 60:+.1f}"


def mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.dpi": 120, "axes.grid": True, "grid.alpha": .3, "font.size": 10})
    return plt


def vizszintes_boxplot(ax, adatok):
    """Vízszintes boxplot a régi és az új matplotlibbal is (a vert= a 3.11-ben elavult)."""
    try:
        return ax.boxplot(adatok, orientation="horizontal", widths=.5)
    except TypeError:
        return ax.boxplot(adatok, vert=False, widths=.5)


# --- 1. érzékenység -----------------------------------------------------------------------

def erzekenyseg(futasok, cfg):
    r0 = cfg["riasztas"]
    sorok = [lapos(ertekel(futasok, "halmozott", dict(r0, hatar_C_perc=h), valodi_hatar=valodi_hatar(r0)))
             for h in MERT_HATAROK]
    csv_ir("1_erzekenyseg.csv", sorok)
    # ajánlott: a legnagyobb mért határ, amelynél a valódi megszakadások legalább 95%-át 120 s-on belül jelzi
    jo = [s for s in sorok if (s["legfeljebb_120s_arany"] or 0) >= 0.95]
    ajanlott = max(jo, key=lambda s: s["mert_hatar"]) if jo else None

    plt = mpl()
    fig, ax1 = plt.subplots(figsize=(8, 4.2))
    x = [s["mert_hatar"] for s in sorok]
    ax1.plot(x, [s["teves_per_szallitmany"] for s in sorok], "o-", color="#c0392b", label="téves riasztás / szállítmány")
    ax1.set_xlabel("a halmozott szabály mért határa [°C·perc]   (valódi határ: 15)")
    ax1.set_ylabel("téves riasztás / szállítmány", color="#c0392b")
    ax2 = ax1.twinx()
    ax2.plot(x, [100 * (s["legfeljebb_120s_arany"] or 0) for s in sorok], "s-", color="#2563eb",
             label="120 s-on belül jelzett megszakadás [%]")
    ax2.set_ylabel("120 s-on belül jelzett [%]", color="#2563eb")
    ax2.set_ylim(0, 105)
    ax2.grid(False)
    if ajanlott:
        ax1.axvline(ajanlott["mert_hatar"], color="gray", ls="--", lw=1)
        ax1.text(ajanlott["mert_hatar"], ax1.get_ylim()[1] * .92, f" ajánlott: {ajanlott['mert_hatar']:g}",
                 color="gray")
    fig.legend(loc="upper center", ncol=2, fontsize=9, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, .92))
    fig.savefig(KI / "1_erzekenyseg.png")
    plt.close(fig)
    return sorok, ajanlott


# --- 2. összehasonlítás ---------------------------------------------------------------------

def osszehasonlitas(futasok, cfg, ajanlott_hatar):
    r0 = cfg["riasztas"]
    vh = valodi_hatar(r0)
    valtozatok = [("Küszöbszabály (8 °C)", "kuszob", r0),
                  (f"Halmozott, határ {vh:g} (ráhagyás nélkül)", "halmozott", dict(r0, hatar_C_perc=vh)),
                  (f"Halmozott, mért határ {r0['hatar_C_perc']:g} (beállított)", "halmozott", r0)]
    if ajanlott_hatar not in (vh, r0["hatar_C_perc"]):
        valtozatok.append((f"Halmozott, mért határ {ajanlott_hatar:g} (mérés szerint ajánlott)", "halmozott",
                           dict(r0, hatar_C_perc=ajanlott_hatar)))
    eredm = [(nev, ertekel(futasok, sz, r, valodi_hatar=vh)) for nev, sz, r in valtozatok]
    csv_ir("2_osszehasonlitas.csv", [dict(valtozat=n, **lapos(e)) for n, e in eredm])

    plt = mpl()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2), gridspec_kw={"width_ratios": [1, 1.4]})
    nevek = [n for n, _ in eredm]
    szinek = ["#c0392b", "#7c3aed", "#2563eb", "#0e9f6e"][:len(eredm)]
    a1.bar(range(len(eredm)), [e["teves_riasztas_per_szallitmany"] for _, e in eredm], color=szinek)
    a1.set_xticks(range(len(eredm)), [n.replace(", ", "\n").replace(" (", "\n(") for n in nevek], fontsize=7)
    a1.set_ylabel("téves riasztás / szállítmány")
    a1.set_title("Téves riasztások")
    for i, (_, e) in enumerate(eredm):
        a1.text(i, e["teves_riasztas_per_szallitmany"], f"{e['teves_riasztas_per_szallitmany']:.2f}",
                ha="center", va="bottom", fontsize=9)
    also, felso = -15, 12
    vizszintes_boxplot(a2, [[min(max(k / 60, also), felso) for k in e["kesesek_s"]] for _, e in eredm])
    a2.set_xlim(also - 1, felso + 1)
    for i, (_, e) in enumerate(eredm, start=1):
        kint = sum(not also <= k / 60 <= felso for k in e["kesesek_s"])
        if kint:
            a2.text(also - .5, i + .28, f"{kint} pont a tengelyen kívül (a szélére téve)", fontsize=7, color="gray")
    a2.set_yticks(range(1, len(eredm) + 1), [n.replace(", ", "\n").replace(" (", "\n(") for n in nevek], fontsize=7)
    a2.axvline(2, color="gray", ls="--", lw=1)
    a2.axvline(0, color="black", lw=.8)
    a2.text(2, len(eredm) + .35, " 2 perc", color="gray", fontsize=8)
    a2.set_xlabel("riasztási késés a valódi megszakadáshoz képest [perc]  (negatív: előbb szólt)")
    a2.set_title("Riasztási késés")
    fig.tight_layout()
    fig.savefig(KI / "2_osszehasonlitas.png")
    plt.close(fig)
    return eredm


# --- 3. beavatkozás -------------------------------------------------------------------------

def beavatkozas(n, cfg, pool):
    szall = dict(SZALLITMANY, hiba_valoszinuseg=1.0)
    hatar = valodi_hatar(cfg["riasztas"])
    sorok, eloszlas = [], {}
    valtozatok = [("nincs beavatkozás", None, None)] + [
        (f"figyelmeztetés {int(a * 100)}%-nál", a, cfg["beavatkozas"]) for a in (0.3, 0.5, 0.7)]
    for nev, arany, beav in valtozatok:
        c = copy.deepcopy(cfg)
        if arany is not None:
            c["riasztas"]["figyelmeztetes_arany"] = arany
        fs = szimulacios_sor(n, c, szall, beav, pool)
        H = sorted(f.valodi_H[-1] for f in fs)
        megsz = sum(f.valodi_megszakadas(hatar) is not None for f in fs)
        eloszlas[nev] = H
        ci = wilson_ci(n - megsz, n)
        sorok.append({"valtozat": nev, "szallitmany": n, "valodi_megszakadas": megsz,
                      "megmentett_arany": round(1 - megsz / n, 3),
                      "megmentett_arany_ci95": f"{ci[0]:.3f}..{ci[1]:.3f}",
                      "valodi_H_median": round(H[n // 2], 2), "valodi_H_max": round(H[-1], 2),
                      "parancs_per_szallitmany": round(sum(len(f.parancsok) for f in fs) / n, 2)})
    csv_ir("3_beavatkozas.csv", sorok)

    plt = mpl()
    fig, ax = plt.subplots(figsize=(8, 4))
    vizszintes_boxplot(ax, [[max(h, 1.0) for h in eloszlas[s["valtozat"]]] for s in sorok])
    ax.set_yticks(range(1, len(sorok) + 1), [s["valtozat"] for s in sorok], fontsize=9)
    ax.axvline(hatar, color="#c0392b", ls="--", lw=1)
    ax.text(hatar, len(sorok) + .35, f" valódi határ ({hatar:g})", color="#c0392b", fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel("valódi halmozott hőterhelés a szállítmány végén [°C·perc]")
    ax.set_title("Kompresszorhibás szállítmányok tartalék hűtéssel és nélküle")
    fig.tight_layout()
    fig.savefig(KI / "3_beavatkozas.png")
    plt.close(fig)
    return sorok


# --- 4. robusztusság --------------------------------------------------------------------------

def robusztussag(n, cfg, pool, ajanlott_hatar):
    r0 = cfg["riasztas"]
    sorok = []
    for parameter, ertekek in (("kiesesi_valoszinuseg", (0.0, 0.1, 0.2, 0.4)),
                               ("zaj_szoras_C", (0.1, 0.25, 0.5))):
        for v in ertekek:
            c = copy.deepcopy(cfg)
            c["szenzor"][parameter] = v
            fs = szimulacios_sor(n, c, pool=pool)
            for nev, sz, r in (("küszöb", "kuszob", r0), ("halmozott 15", "halmozott", dict(r0, hatar_C_perc=valodi_hatar(r0))),
                               (f"halmozott {ajanlott_hatar:g}", "halmozott", dict(r0, hatar_C_perc=ajanlott_hatar))):
                e = ertekel(fs, sz, r, valodi_hatar=valodi_hatar(r0))
                sorok.append({"parameter": parameter, "ertek": v, "szabaly": nev,
                              "teves_per_szallitmany": round(e["teves_riasztas_per_szallitmany"], 3),
                              "eszlelesi_arany": e["eszlelesi_arany"],
                              "keses_p95_s": e["keses_s"]["p95"],
                              "legfeljebb_120s_arany": e["keses_legfeljebb_120s_arany"]})
    csv_ir("4_robusztussag.csv", sorok)

    plt = mpl()
    fig, axs = plt.subplots(2, 2, figsize=(10, 6.5), sharex="col")
    for oszlop, (parameter, cim, xl) in enumerate((("kiesesi_valoszinuseg", "Szenzorkiesés", "kiesett mérések aránya"),
                                                   ("zaj_szoras_C", "Szenzorzaj", "zaj szórása [°C]"))):
        for nev, szin in (("küszöb", "#c0392b"), ("halmozott 15", "#7c3aed"),
                          (f"halmozott {ajanlott_hatar:g}", "#2563eb")):
            ss = [s for s in sorok if s["parameter"] == parameter and s["szabaly"] == nev]
            x = [s["ertek"] for s in ss]
            axs[0][oszlop].plot(x, [s["teves_per_szallitmany"] for s in ss], "o-", color=szin, label=nev)
            axs[1][oszlop].plot(x, [100 * (s["legfeljebb_120s_arany"] or 0) for s in ss], "s-", color=szin, label=nev)
        axs[0][oszlop].set_title(cim)
        axs[1][oszlop].set_xlabel(xl)
        axs[1][oszlop].set_ylim(0, 105)
    axs[0][0].set_ylabel("téves riasztás / szállítmány")
    axs[1][0].set_ylabel("120 s-on belül jelzett [%]")
    axs[0][0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(KI / "4_robusztussag.png")
    plt.close(fig)
    return sorok


# --- összefoglaló ---------------------------------------------------------------------------

def md_tabla(sorok, oszlopok):
    fej = "| " + " | ".join(c for c, _ in oszlopok) + " |\n|" + "---|" * len(oszlopok) + "\n"
    return fej + "".join("| " + " | ".join(str(f(s)) for _, f in oszlopok) + " |\n" for s in sorok)


def szam(x, d=2):
    return "–" if x is None else (f"{x:.{d}f}" if isinstance(x, float) else str(x))


def perc(x):
    return "–" if x is None else f"{x / 60:+.1f}"


def szazalek(x):
    return "–" if x is None else f"{100 * x:.0f}%"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--gyors", action="store_true", help="kevesebb szállítmány (próbafuttatás)")
    ap.add_argument("-n", type=int, default=None, help="szállítmányok száma az 1-2. kísérletben")
    a = ap.parse_args(argv)
    n_fo = a.n or (80 if a.gyors else 500)
    n_mellek = max(40, n_fo // 3)
    cfg = beallitasok.betolt()
    KI.mkdir(parents=True, exist_ok=True)
    kezdet = time.time()

    with ProcessPoolExecutor() as pool:
        print(f"Szimuláció: {n_fo} véletlen szállítmány ({SZALLITMANY['hossz_perc']} perc)...")
        futasok = szimulacios_sor(n_fo, cfg, pool=pool)
        print("1. érzékenység...")
        erz, ajanlott = erzekenyseg(futasok, cfg)
        ah = ajanlott["mert_hatar"] if ajanlott else valodi_hatar(cfg["riasztas"])
        print(f"2. összehasonlítás (ajánlott mért határ: {ah:g})...")
        ossz = osszehasonlitas(futasok, cfg, ah)
        print(f"3. beavatkozás ({n_mellek} kompresszorhibás szállítmány változatonként)...")
        beav = beavatkozas(n_mellek, cfg, pool)
        print(f"4. robusztusság ({n_mellek} szállítmány beállításonként)...")
        rob = robusztussag(n_mellek, cfg, pool, ah)

    osszefoglalo = {
        "datum": time.strftime("%Y-%m-%d %H:%M"), "futasido_s": round(time.time() - kezdet, 1),
        "szallitmany_beallitas": SZALLITMANY, "n_fo": n_fo, "n_mellek": n_mellek,
        "ajanlott_mert_hatar": ah,
        "osszehasonlitas": {n: {k: v for k, v in e.items() if k != "kesesek_s"} for n, e in ossz},
        "erzekenyseg": erz, "beavatkozas": beav, "robusztussag": rob,
    }
    (KI / "osszefoglalo.json").write_text(json.dumps(osszefoglalo, ensure_ascii=False, indent=2), encoding="utf-8")

    s = SZALLITMANY
    md = [f"# Kísérleti eredmények\n\nAutomatikusan generálva: `python experiments/kiserletek.py` "
          f"({osszefoglalo['datum']}, futásidő {osszefoglalo['futasido_s']} s).\n",
          f"Véletlen szállítmányok: {s['hossz_perc']} perc, átlagosan óránként {s['ajtonyitas_per_ora']} "
          f"ajtónyitás ({s['ajto_perc'][0]}–{s['ajto_perc'][1]} perc), {int(100 * s['hiba_valoszinuseg'])}% "
          f"eséllyel kompresszorhiba. Valódi határ: {cfg['riasztas']['hatar_C_perc']:g} °C·perc. "
          f"Késés: a riasztás ideje mínusz a valódi megszakadás ideje (negatív: előbb szólt). "
          f"95% CI: az arányokra Wilson-intervallum, az átlagra és a mediánra percentilis-bootstrap "
          f"(2000 újramintavétel).\n",
          f"## 1. Érzékenység: a halmozott szabály mért határa ({n_fo} szállítmány)\n",
          "![](1_erzekenyseg.png)\n",
          md_tabla(erz, [("mért határ", lambda r: szam(r["mert_hatar"], 1)),
                         ("téves / szállítmány", lambda r: szam(r["teves_per_szallitmany"])),
                         ("téves riasztást kapott szállítmány", lambda r: szazalek(r["teves_szallitmany_arany"])),
                         ("észlelt", lambda r: szazalek(r["eszlelesi_arany"])),
                         ("késés medián [perc]", lambda r: perc(r["keses_median_s"])),
                         ("késés max [perc]", lambda r: perc(r["keses_max_s"])),
                         ("≤ 120 s", lambda r: szazalek(r["legfeljebb_120s_arany"])),
                         ("≤ 120 s, 95% CI", lambda r: ci_szazalek(r["legfeljebb_120s_arany_ci95"]))]),
          f"\nAjánlott mért határ: **{ah:g} °C·perc** (a legnagyobb, amelynél a valódi megszakadások "
          f"legalább 95%-a 120 s-on belül jelezve van).\n",
          f"## 2. Összehasonlítás ({n_fo} szállítmány)\n", "![](2_osszehasonlitas.png)\n",
          md_tabla([lapos(e) | {"nev": n} for n, e in ossz],
                   [("változat", lambda r: r["nev"]),
                    ("téves / szállítmány (95% CI)", lambda r: f"{szam(r['teves_per_szallitmany'])} "
                                                              f"({r['teves_per_szallitmany_ci95'].replace('..', '–')})"),
                    ("téves riasztást kapott szállítmány (95% CI)", lambda r: f"{szazalek(r['teves_szallitmany_arany'])} "
                                                                             f"({ci_szazalek(r['teves_szallitmany_arany_ci95'])})"),
                    ("észlelt", lambda r: szazalek(r["eszlelesi_arany"])),
                    ("késés medián [perc] (95% CI)", lambda r: f"{perc(r['keses_median_s'])} "
                                                              f"({ci_perc(r['keses_median_s_ci95'])})"),
                    ("késés max [perc]", lambda r: perc(r["keses_max_s"])),
                    ("≤ 120 s (95% CI)", lambda r: f"{szazalek(r['legfeljebb_120s_arany'])} "
                                                  f"({ci_szazalek(r['legfeljebb_120s_arany_ci95'])})")]),
          f"\n## 3. Beavatkozás ({n_mellek} kompresszorhibás szállítmány változatonként)\n",
          "![](3_beavatkozas.png)\n",
          md_tabla(beav, [("változat", lambda r: r["valtozat"]),
                          ("valódi megszakadás", lambda r: f"{r['valodi_megszakadas']} / {r['szallitmany']}"),
                          ("megmentett (95% CI)", lambda r: f"{szazalek(r['megmentett_arany'])} "
                                                            f"({ci_szazalek(r['megmentett_arany_ci95'])})"),
                          ("H medián", lambda r: szam(r["valodi_H_median"])),
                          ("H max", lambda r: szam(r["valodi_H_max"])),
                          ("parancs / szállítmány", lambda r: szam(r["parancs_per_szallitmany"]))]),
          f"\n## 4. Robusztusság ({n_mellek} szállítmány beállításonként)\n", "![](4_robusztussag.png)\n",
          md_tabla(rob, [("paraméter", lambda r: r["parameter"]), ("érték", lambda r: r["ertek"]),
                         ("szabály", lambda r: r["szabaly"]),
                         ("téves / szállítmány", lambda r: szam(r["teves_per_szallitmany"])),
                         ("észlelt", lambda r: szazalek(r["eszlelesi_arany"])),
                         ("késés p95 [perc]", lambda r: perc(r["keses_p95_s"])),
                         ("≤ 120 s", lambda r: szazalek(r["legfeljebb_120s_arany"]))])]
    (KI / "EREDMENYEK.md").write_text("\n".join(md), encoding="utf-8")
    print(f"Kész ({osszefoglalo['futasido_s']} s). Eredmények: {KI / 'EREDMENYEK.md'}")


if __name__ == "__main__":
    main()
