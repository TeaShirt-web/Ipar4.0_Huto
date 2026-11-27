"""Feldolgozó (feliratkozó): fogadja és értelmezi a méréseket.

Az adatút megbízhatóságának figyelése és mérése (2. rész):
  - üzenetellenőrzés (formátum, mértékegység, valószerű érték),
  - üzenetvesztés észlelése a sorszámhézagokból,
  - duplikált üzenetek kiszűrése (QoS 1-nél előfordulhat),
  - végpontok közötti késleltetés mérése (küldési és fogadási időbélyeg),
  - csend figyelése: ha a megadott ideig nem jön adat, "nincs adat" állapot,
  - a publikáló online/offline állapotának követése (Last Will),
  - minden üzenet naplózása CSV-be.
Döntés és beavatkozás (3. rész), szállítmányonként:
  - a két riasztási szabály kiértékelése (küszöb és halmozott hőterhelés),
  - állapotváltozáskor riasztás publikálása (.../riasztas),
  - minden mérés után a feldolgozott állapot publikálása (.../feldolgozott, a műszerfalnak),
  - a halmozott szabály figyelmeztetésére tartalék hűtés vezérlése (.../parancs).

Az MQTT-től független logika a Feldolgozo osztályban van (így MQTT nélkül is
tesztelhető); az MQTT-hez kötést a MqttFeldolgozo végzi.

Futtatás a repó gyökeréből (PYTHONPATH=src):
    python -m hutolanc.feldolgozo
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import threading
import time
from pathlib import Path

from . import beallitasok, uzenet
from .hoterheles import FIGYELMEZTETES, MEGSZAKADT, RENDBEN, TartalekVezerlo, szabalyok_cfg_bol
from .mqtt_kliens import csatlakozik, uj_kliens

NAPLO_MEZOK = ["fogadas_ido", "szallitmany", "sorszam", "szim_ido_s", "homerseklet",
               "kesleltetes_ms", "kimaradt", "eredmeny", "hiba",
               "H_C_perc", "kuszob_allapot", "halmozott_allapot", "parancs"]


class SzallitmanyAllapot:
    def __init__(self):
        self.utolso_sorszam = 0
        self.utolso_fogadas: float | None = None
        self.utolso_hom: float | None = None
        self.nincs_adat = False
        self.online: bool | None = None
        self.kuszob = self.halmozott = self.vezerlo = None
        self.elso: dict[str, float] = {}  # (szabály:állapot) -> első előfordulás szim. ideje


class Feldolgozo:
    def __init__(self, csend_idotullepes_s: float, naplo_fajl: Path | None = None, kiir=print,
                 riasztas_cfg: dict | None = None, beavatkozas_cfg: dict | None = None,
                 kimenet=None):
        """riasztas_cfg nélkül csak az adatutat figyeli (2. rész).
        kimenet(fajta, szallitmany, adat): az üzenetek kiküldése (MQTT-n a MqttFeldolgozo köti be)."""
        self.csend_s = csend_idotullepes_s
        self.kiir = kiir
        self.riasztas_cfg = riasztas_cfg
        self.beavatkozas_cfg = beavatkozas_cfg if beavatkozas_cfg and beavatkozas_cfg.get("engedelyezve") else None
        self.kimenet = kimenet or (lambda *_: None)
        self.sz: dict[str, SzallitmanyAllapot] = {}
        self.fogadott = self.ervenytelen = self.duplikalt = self.kimaradt = 0
        self.kesleltetesek_ms: list[float] = []
        self.esemenyek: list[tuple[float, str, str]] = []
        self._zar = threading.Lock()
        self._naplo_f = self._naplo_w = None
        if naplo_fajl:
            naplo_fajl.parent.mkdir(parents=True, exist_ok=True)
            self._naplo_f = open(naplo_fajl, "w", newline="", encoding="utf-8")
            self._naplo_w = csv.DictWriter(self._naplo_f, fieldnames=NAPLO_MEZOK)
            self._naplo_w.writeheader()

    # --- események ----------------------------------------------------------------
    def _esemeny(self, most: float, szallitmany: str, szoveg: str) -> None:
        self.esemenyek.append((most, szallitmany, szoveg))
        self.kiir(f"!! {szallitmany}: {szoveg}")

    def _naploz(self, sor: dict) -> None:
        if self._naplo_w:
            self._naplo_w.writerow(sor)
            self._naplo_f.flush()

    # --- mérés fogadása -------------------------------------------------------------
    def meres(self, payload: bytes, most: float) -> dict:
        """Egy mérési üzenet feldolgozása. Visszaadja, mi történt vele."""
        with self._zar:
            try:
                m = uzenet.meres_beolvas(payload)
            except uzenet.ErvenytelenUzenet as e:
                self.ervenytelen += 1
                sor = {"fogadas_ido": round(most, 6), "eredmeny": "ervenytelen", "hiba": str(e)}
                self._naploz(sor)
                self.kiir(f"?? érvénytelen üzenet eldobva: {e}")
                return sor

            szid = m["szallitmany"]
            a = self._allapot(szid)
            kesl_ms = (most - m["kuldes_ido"]) * 1000.0
            sor = {"fogadas_ido": round(most, 6), "szallitmany": szid, "sorszam": m["sorszam"],
                   "szim_ido_s": m["szim_ido_s"], "homerseklet": m["homerseklet"],
                   "kesleltetes_ms": round(kesl_ms, 3), "kimaradt": 0, "eredmeny": "ok", "hiba": ""}

            if m["sorszam"] <= a.utolso_sorszam:
                self.duplikalt += 1
                sor["eredmeny"] = "duplikalt"
                self._naploz(sor)
                return sor

            hezag = m["sorszam"] - a.utolso_sorszam - 1
            if a.utolso_sorszam and hezag > 0:
                self.kimaradt += hezag
                sor["kimaradt"] = hezag
                self._esemeny(most, szid, f"{hezag} üzenet kimaradt "
                                          f"(#{a.utolso_sorszam + 1}–#{m['sorszam'] - 1})")
            if a.nincs_adat:
                a.nincs_adat = False
                self._esemeny(most, szid, "ismét érkezik adat")

            a.utolso_sorszam = m["sorszam"]
            a.utolso_fogadas = most
            a.utolso_hom = m["homerseklet"]
            self.fogadott += 1
            self.kesleltetesek_ms.append(kesl_ms)
            kiegeszites = self._dont(a, m, most, sor) if self.riasztas_cfg else ""
            self._naploz(sor)
            self.kiir(f"{szid} #{m['sorszam']:<5} {m['homerseklet']:5.1f} °C  "
                      f"[{m['szim_ido_s'] / 60:6.1f} perc]  késleltetés {kesl_ms:6.1f} ms{kiegeszites}")
            return sor

    def _allapot(self, szid: str) -> SzallitmanyAllapot:
        a = self.sz.get(szid)
        if a is None:
            a = self.sz[szid] = SzallitmanyAllapot()
            if self.riasztas_cfg:
                a.kuszob, a.halmozott = szabalyok_cfg_bol(self.riasztas_cfg)
            if self.beavatkozas_cfg:
                a.vezerlo = TartalekVezerlo(self.beavatkozas_cfg["be_C"], self.beavatkozas_cfg["ki_C"])
        return a

    def _dont(self, a: SzallitmanyAllapot, m: dict, most: float, sor: dict) -> str:
        """A riasztási szabályok és a beavatkozás egy mérésre. A sort kiegészíti."""
        szid, t, T = m["szallitmany"], m["szim_ido_s"], m["homerseklet"]
        d_k = a.kuszob.frissit(t, T)
        d_h = a.halmozott.frissit(t, T)
        for d in (d_k, d_h):
            if d.valtozott:
                if d.allapot != RENDBEN:
                    a.elso.setdefault(f"{d.szabaly}:{d.allapot}", t)
                self.kimenet("riasztas", szid, {
                    "v": 1, "szallitmany": szid, "szabaly": d.szabaly, "allapot": d.allapot,
                    "H_C_perc": round(d_h.H_C_perc, 3), "hatar_C_perc": a.halmozott.hatar,
                    "homerseklet": T, "szim_ido_s": t, "kuldes_ido": most})
                if d.szabaly == "halmozott" or d.allapot == MEGSZAKADT:
                    jel = {MEGSZAKADT: "RIASZTÁS", FIGYELMEZTETES: "FIGYELMEZTETÉS"}.get(d.allapot, "rendben")
                    self._esemeny(most, szid, f"[{d.szabaly}] {jel}: {d.allapot} "
                                              f"(H = {d_h.H_C_perc:.2f} °C·perc, T = {T} °C, {t / 60:.1f}. perc)")
        parancs = None
        if a.vezerlo is not None:
            parancs = a.vezerlo.frissit(d_h.allapot, T)
            if parancs is not None:
                self.kimenet("parancs", szid, {"v": 1, "parancs": "tartalek_hutes", "be": parancs,
                                               "szim_ido_s": t, "kuldes_ido": most})
                self._esemeny(most, szid, f"BEAVATKOZÁS: tartalék hűtés {'BE' if parancs else 'KI'}")
        self.kimenet("feldolgozott", szid, {
            "v": 1, "szallitmany": szid, "sorszam": m["sorszam"], "szim_ido_s": t, "homerseklet": T,
            "H_C_perc": round(d_h.H_C_perc, 3), "hatar_C_perc": a.halmozott.hatar,
            "figyelmeztetes_C_perc": a.halmozott.figy,
            "kuszob_allapot": d_k.allapot, "halmozott_allapot": d_h.allapot,
            "kuszob_riasztasok": a.kuszob.riasztasok,
            "tartalek_hutes": bool(a.vezerlo and a.vezerlo.be), "kesleltetes_ms": sor["kesleltetes_ms"],
            "kimaradt_osszes": self.kimaradt, "kuldes_ido": most})
        sor.update(H_C_perc=round(d_h.H_C_perc, 4), kuszob_allapot=d_k.allapot,
                   halmozott_allapot=d_h.allapot, parancs="" if parancs is None else ("be" if parancs else "ki"))
        return f"  H={d_h.H_C_perc:6.2f}  küszöb:{d_k.allapot:<10} halmozott:{d_h.allapot}"

    def allapot_uzenet(self, szallitmany: str, payload: bytes, most: float) -> None:
        """A publikáló online/offline jelzése (offline = Last Will vagy szabályos leállás)."""
        with self._zar:
            a = self._allapot(szallitmany)
            online = payload.decode("utf-8", "replace").strip() == "online"
            if a.online != online:
                a.online = online
                self._esemeny(most, szallitmany, "publikáló ONLINE" if online else "publikáló OFFLINE")

    def csend_ellenoriz(self, most: float) -> None:
        """Rendszeresen hívandó: jelez, ha egy szállítmányról túl régóta nem jött adat."""
        with self._zar:
            for szid, a in self.sz.items():
                if a.utolso_fogadas is None or a.nincs_adat:
                    continue
                if most - a.utolso_fogadas > self.csend_s:
                    a.nincs_adat = True
                    self._esemeny(most, szid, f"NINCS ADAT: {most - a.utolso_fogadas:.0f} s óta csend")

    # --- összesítés -------------------------------------------------------------
    def osszesites(self) -> dict:
        k = sorted(self.kesleltetesek_ms)

        def kvantilis(q):
            return round(k[min(len(k) - 1, int(q * len(k)))], 3) if k else None

        return {
            "fogadott": self.fogadott, "ervenytelen": self.ervenytelen,
            "duplikalt": self.duplikalt, "kimaradt": self.kimaradt,
            "vesztesi_arany": round(self.kimaradt / (self.fogadott + self.kimaradt), 4)
            if self.fogadott + self.kimaradt else 0.0,
            "kesleltetes_ms": {
                "min": round(k[0], 3) if k else None,
                "median": round(statistics.median(k), 3) if k else None,
                "p95": kvantilis(0.95), "p99": kvantilis(0.99),
                "max": round(k[-1], 3) if k else None,
            },
            "esemenyek": len(self.esemenyek),
            "szallitmanyok": {
                szid: {
                    "kuszob_riasztasok": a.kuszob.riasztasok if a.kuszob else None,
                    "halmozott_allapot": a.halmozott.allapot if a.halmozott else None,
                    "H_C_perc": round(a.halmozott.h.H, 3) if a.halmozott else None,
                    "elso_esemenyek_szim_s": a.elso,
                } for szid, a in self.sz.items()
            },
        }

    def lezar(self) -> None:
        if self._naplo_f:
            self._naplo_f.close()
            self._naplo_f = self._naplo_w = None


class MqttFeldolgozo:
    """A Feldolgozo MQTT-hez kötése."""

    def __init__(self, kliens, cfg: dict, feldolgozo: Feldolgozo, ora=time.time):
        self.kliens, self.f, self.ora = kliens, feldolgozo, ora
        el = cfg["mqtt"]["topic_elotag"]
        self.elotag = el
        feldolgozo.kimenet = self._kuld
        self.feliratkozasok = [(f"{el}/+/homerseklet", cfg["mqtt"]["qos_meres"]),
                               (f"{el}/+/allapot", 1)]
        kliens.on_connect = self._csatlakozott
        kliens.on_message = self._uzenet

    def _kuld(self, fajta: str, szallitmany: str, adat: dict) -> None:
        # riasztás, parancs: QoS 1 (nem veszhet el); feldolgozott: QoS 0 (a következő úgyis jön)
        qos = 0 if fajta == "feldolgozott" else 1
        self.kliens.publish(uzenet.topic(self.elotag, szallitmany, fajta),
                            json.dumps(adat, ensure_ascii=False), qos=qos, retain=(fajta == "feldolgozott"))

    def _csatlakozott(self, kliens, *_):
        # újracsatlakozáskor is lefut, így a feliratkozás nem vész el
        for t, q in self.feliratkozasok:
            kliens.subscribe(t, qos=q)

    def _uzenet(self, kliens, userdata, msg):
        most = self.ora()
        fajta = msg.topic.rsplit("/", 1)[-1]
        if fajta == "homerseklet":
            self.f.meres(msg.payload, most)
        elif fajta == "allapot":
            self.f.allapot_uzenet(msg.topic.split("/")[-2], msg.payload, most)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="MQTT-feldolgozó: mérések fogadása és ellenőrzése.")
    ap.add_argument("--naplo", default="results/futas/feldolgozo_naplo.csv")
    ap.add_argument("--osszesites", default="results/futas/feldolgozo_osszesites.json")
    ap.add_argument("--csend-s", type=float, default=None,
                    help="ennyi másodperc adatcsend után 'nincs adat' (alap: a konfigurációból)")
    ap.add_argument("--beavatkozas-nelkul", action="store_true",
                    help="tartalék hűtés vezérlése nélkül (összehasonlításhoz)")
    a = ap.parse_args(argv)

    cfg = beallitasok.betolt()
    csend = a.csend_s if a.csend_s is not None else cfg["riasztas"]["csend_idotullepes_s"]
    f = Feldolgozo(csend, Path(a.naplo), riasztas_cfg=cfg["riasztas"],
                   beavatkozas_cfg=None if a.beavatkozas_nelkul else cfg["beavatkozas"])
    kliens = uj_kliens("feldolgozo")
    MqttFeldolgozo(kliens, cfg, f)
    csatlakozik(kliens, cfg["mqtt"]["broker_cim"], cfg["mqtt"]["broker_port"])
    kliens.loop_start()
    print(f"Feldolgozó fut, feliratkozva: {cfg['mqtt']['topic_elotag']}/+/homerseklet  (Ctrl+C a leállításhoz)")
    try:
        while True:
            time.sleep(1.0)
            f.csend_ellenoriz(time.time())
    except KeyboardInterrupt:
        pass
    finally:
        kliens.loop_stop()
        kliens.disconnect()
        f.lezar()
        o = f.osszesites()
        Path(a.osszesites).parent.mkdir(parents=True, exist_ok=True)
        Path(a.osszesites).write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding="utf-8")
        print("\nÖsszesítés:", json.dumps(o, ensure_ascii=False, indent=2))
        print(f"Napló: {a.naplo}\nÖsszesítés: {a.osszesites}")


if __name__ == "__main__":
    main()
