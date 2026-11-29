"""Publikáló: a szimulált kamra + szenzor méréseit MQTT-n küldi.

A szimuláció 1 s-os lépésekben fut; amikor a szenzor mintát ad (10 s-onként),
a publikáló megvárja a hozzá tartozó valós időpontot (gyorsítással osztva),
majd elküldi az üzenetet. Kiesett mérést (szenzorhiba) nem küld el, így a
sorszámban hézag keletkezik, amit a feldolgozó észlel.

Last Will: csatlakozáskor beállítja, hogy ha a kapcsolat váratlanul megszakad,
a broker "offline" üzenetet küldjön az allapot topicra helyette.

Beavatkozás: feliratkozik a .../parancs topicra; a "tartalek_hutes" parancsra
be- vagy kikapcsolja a szimulált kamra tartalék hűtését (aktuátor). Így zárul a
hurok: mérés -> MQTT -> döntés -> MQTT -> beavatkozás -> a folyamat megváltozik.

Kiértékeléshez a VALÓDI (zajmentes) hőmérsékletet másodpercenként feljegyzi
(self.valodi), és a futás végén CSV-be írja. Ez nem megy ki MQTT-n: a
feldolgozó csak azt látja, amit egy valódi rendszer is látna.

Futtatás a repó gyökeréből (PYTHONPATH=src):
    python -m hutolanc.publikalo --forgatokonyv ajtonyitas
    python -m hutolanc.publikalo --forgatokonyv kompresszorhiba --gyorsitas 10
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path
import time

from . import beallitasok, uzenet
from .forgatokonyv import ELORE_DEFINIALT, Forgatokonyv
from .kamra import Hutokamra
from .mqtt_kliens import csatlakozik, uj_kliens
from .szenzor import HomersekletSzenzor


class Publikalo:
    def __init__(self, kliens, cfg: dict, szallitmany: str, fk: Forgatokonyv,
                 gyorsitas: float = 1.0, mag: int | None = None,
                 ora=time.time, alvas=time.sleep, naplo=print):
        self.kliens, self.cfg, self.szallitmany, self.fk = kliens, cfg, szallitmany, fk
        self.gyorsitas = gyorsitas
        self.ora, self.alvas, self.naplo = ora, alvas, naplo
        rng = random.Random(cfg["szimulacio"]["veletlen_mag"] if mag is None else mag)
        self.kamra = Hutokamra(cfg["kamra"], fk)
        self.szenzor = HomersekletSzenzor(cfg["szenzor"], cfg["kamra"]["kezdo_hom_C"], rng)
        el = cfg["mqtt"]["topic_elotag"]
        self.t_meres = uzenet.topic(el, szallitmany, "homerseklet")
        self.t_allapot = uzenet.topic(el, szallitmany, "allapot")
        self.t_parancs = uzenet.topic(el, szallitmany, "parancs")
        self.qos = cfg["mqtt"]["qos_meres"]
        self.elkuldott = 0
        self.kiesett = 0
        self.parancsok: list[tuple[float, bool]] = []
        self.valodi: list[tuple] = []  # (t_s, hom_C, ajto, hiba, tartalek) másodpercenként

    def elokeszit(self) -> None:
        """Last Will és parancsfogadás beállítása - a csatlakozás ELŐTT kell meghívni."""
        self.kliens.will_set(self.t_allapot, "offline", qos=1, retain=True)
        self.kliens.on_connect = lambda kliens, *_: kliens.subscribe(self.t_parancs, qos=1)
        self.kliens.on_message = self._parancs

    def _parancs(self, kliens, userdata, msg) -> None:
        try:
            p = json.loads(msg.payload)
            if p.get("parancs") != "tartalek_hutes" or not isinstance(p.get("be"), bool):
                raise ValueError(p)
        except ValueError as e:
            self.naplo(f"?? ismeretlen parancs eldobva: {e}")
            return
        self.kamra.tartalek_hutes_kapcsol(p["be"])
        self.parancsok.append((self.kamra.t_s, p["be"]))
        self.naplo(f"[{self.kamra.t_s / 60:6.1f} perc] >>> PARANCS: tartalék hűtés {'BE' if p['be'] else 'KI'}")

    def online(self) -> None:
        self.kliens.publish(self.t_allapot, "online", qos=1, retain=True)

    def futtat(self) -> None:
        dt = self.cfg["szimulacio"]["lepes_s"]
        sz = self.cfg["szenzor"]
        indulas = self.ora()
        while self.kamra.t_s < self.fk.hossz_s:
            a = self.kamra.lep(dt)
            self.valodi.append((a.t_s, a.hom_C, a.ajto_nyitva, a.kompresszor_hibas, a.tartalek_hutes))
            m = self.szenzor.lep(a.t_s, a.hom_C, dt)
            if m is None:
                continue
            # a mintához tartozó valós időpont kivárása
            var = indulas + a.t_s / self.gyorsitas - self.ora()
            if var > 0:
                self.alvas(var)
            if m.hom_C is None:
                self.kiesett += 1
                self.naplo(f"[{a.t_s / 60:6.1f} perc] #{m.sorszam:<5} szenzorkiesés, nincs küldés")
                continue
            payload = uzenet.meres_uzenet(self.szallitmany, sz["azonosito"], m.sorszam, a.t_s,
                                          self.ora(), m.hom_C, sz["pontossag_C"], sz["mintavetel_s"])
            self.kliens.publish(self.t_meres, payload, qos=self.qos)
            self.elkuldott += 1
            jelzo = ((" ajtó nyitva" if a.ajto_nyitva else "") + (" KOMPRESSZORHIBA" if a.kompresszor_hibas else "")
                     + (" tartalék hűtés" if a.tartalek_hutes else ""))
            self.naplo(f"[{a.t_s / 60:6.1f} perc] #{m.sorszam:<5} mért {m.hom_C:5.1f} °C "
                       f"(valódi {a.hom_C:5.2f} °C){jelzo}")


    def valodi_csv(self, ut: Path) -> None:
        ut.parent.mkdir(parents=True, exist_ok=True)
        with open(ut, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["t_s", "valodi_hom_C", "ajto_nyitva", "kompresszor_hibas", "tartalek_hutes"])
            for t, T, aj, hi, ta in self.valodi:
                w.writerow([round(t, 3), round(T, 4), int(aj), int(hi), int(ta)])


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Szimulált hűtőkamra méréseinek küldése MQTT-n.")
    ap.add_argument("--forgatokonyv", choices=sorted(ELORE_DEFINIALT), default="ajtonyitas")
    ap.add_argument("--szallitmany", default="kamion1")
    ap.add_argument("--gyorsitas", type=float, default=1.0,
                    help="1 = valós idő (10 s-onként egy mérés); 10 = tízszeres sebesség")
    ap.add_argument("--kieses", type=float, default=None, help="szenzorkiesés valószínűsége (0..1)")
    ap.add_argument("--mag", type=int, default=None)
    ap.add_argument("--valodi-csv", default=None,
                    help="a valódi hőmérséklet-idősor helye (alap: results/futas/<szallitmany>_valodi.csv)")
    a = ap.parse_args(argv)

    cfg = beallitasok.betolt()
    if a.kieses is not None:
        cfg["szenzor"]["kiesesi_valoszinuseg"] = a.kieses
    fk = ELORE_DEFINIALT[a.forgatokonyv]()
    kliens = uj_kliens(f"publikalo-{a.szallitmany}")
    pub = Publikalo(kliens, cfg, a.szallitmany, fk, a.gyorsitas, a.mag)
    pub.elokeszit()
    csatlakozik(kliens, cfg["mqtt"]["broker_cim"], cfg["mqtt"]["broker_port"])
    kliens.loop_start()
    pub.online()
    print(f"Publikálás: {pub.t_meres}, forgatókönyv: {fk.nev}, gyorsítás: {a.gyorsitas}x "
          f"(Ctrl+C a leállításhoz)")
    try:
        pub.futtat()
        print(f"Kész: {pub.elkuldott} üzenet elküldve, {pub.kiesett} szenzorkiesés, "
              f"{len(pub.parancsok)} parancs fogadva.")
        from .hoterheles import valodi_hatar, valodi_megszakadas
        r = cfg["riasztas"]
        mikor, H = valodi_megszakadas([(t, T) for t, T, *_ in pub.valodi], r["felso_hatar_C"], valodi_hatar(r))
        print(f"Valódi halmozott hőterhelés: {H:.2f} °C·perc (valódi határ {valodi_hatar(r)}); "
              + (f"a lánc ténylegesen megszakadt a {mikor / 60:.1f}. percben." if mikor is not None
                 else "a lánc ténylegesen NEM szakadt meg."))
        kliens.publish(pub.t_allapot, "offline", qos=1, retain=True).wait_for_publish(5)
        kliens.disconnect()
    except KeyboardInterrupt:
        # szándékosan bontás nélkül lépünk ki: a broker a Last Willt küldi ki
        print("\nMegszakítva.")
    finally:
        kliens.loop_stop()
        ut = Path(a.valodi_csv or f"results/futas/{a.szallitmany}_valodi.csv")
        pub.valodi_csv(ut)
        print(f"Valódi idősor (kiértékeléshez): {ut}")


if __name__ == "__main__":
    main()
