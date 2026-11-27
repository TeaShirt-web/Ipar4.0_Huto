"""Publikáló: a szimulált kamra + szenzor méréseit MQTT-n küldi.

A szimuláció 1 s-os lépésekben fut; amikor a szenzor mintát ad (10 s-onként),
a publikáló megvárja a hozzá tartozó valós időpontot (gyorsítással osztva),
majd elküldi az üzenetet. Kiesett mérést (szenzorhiba) nem küld el, így a
sorszámban hézag keletkezik, amit a feldolgozó észlel.

Last Will: csatlakozáskor beállítja, hogy ha a kapcsolat váratlanul megszakad,
a broker "offline" üzenetet küldjön az allapot topicra helyette.

Futtatás a repó gyökeréből (PYTHONPATH=src):
    python -m hutolanc.publikalo --forgatokonyv ajtonyitas
    python -m hutolanc.publikalo --forgatokonyv kompresszorhiba --gyorsitas 10
"""
from __future__ import annotations

import argparse
import random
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
        self.qos = cfg["mqtt"]["qos_meres"]
        self.elkuldott = 0
        self.kiesett = 0

    def elokeszit(self) -> None:
        """Last Will beállítása - a csatlakozás ELŐTT kell meghívni."""
        self.kliens.will_set(self.t_allapot, "offline", qos=1, retain=True)

    def online(self) -> None:
        self.kliens.publish(self.t_allapot, "online", qos=1, retain=True)

    def futtat(self) -> None:
        dt = self.cfg["szimulacio"]["lepes_s"]
        sz = self.cfg["szenzor"]
        indulas = self.ora()
        while self.kamra.t_s < self.fk.hossz_s:
            a = self.kamra.lep(dt)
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
            jelzo = (" ajtó nyitva" if a.ajto_nyitva else "") + (" KOMPRESSZORHIBA" if a.kompresszor_hibas else "")
            self.naplo(f"[{a.t_s / 60:6.1f} perc] #{m.sorszam:<5} mért {m.hom_C:5.1f} °C "
                       f"(valódi {a.hom_C:5.2f} °C){jelzo}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Szimulált hűtőkamra méréseinek küldése MQTT-n.")
    ap.add_argument("--forgatokonyv", choices=sorted(ELORE_DEFINIALT), default="ajtonyitas")
    ap.add_argument("--szallitmany", default="kamion1")
    ap.add_argument("--gyorsitas", type=float, default=1.0,
                    help="1 = valós idő (10 s-onként egy mérés); 10 = tízszeres sebesség")
    ap.add_argument("--kieses", type=float, default=None, help="szenzorkiesés valószínűsége (0..1)")
    ap.add_argument("--mag", type=int, default=None)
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
        print(f"Kész: {pub.elkuldott} üzenet elküldve, {pub.kiesett} szenzorkiesés.")
        kliens.publish(pub.t_allapot, "offline", qos=1, retain=True).wait_for_publish(5)
        kliens.disconnect()
    except KeyboardInterrupt:
        # szándékosan bontás nélkül lépünk ki: a broker a Last Willt küldi ki
        print("\nMegszakítva.")
    finally:
        kliens.loop_stop()


if __name__ == "__main__":
    main()
