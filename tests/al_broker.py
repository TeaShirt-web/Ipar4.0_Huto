"""Memóriában futó ál-broker a tesztekhez (nem kell hozzá Mosquitto vagy paho-mqtt).

A paho-mqtt kliens azon részét utánozza, amit a projekt használ:
connect, subscribe, publish, will_set, on_connect, on_message, loop_start/stop,
disconnect. Kezeli a '+' és '#' helyettesítő karaktereket, a megőrzött (retained)
üzeneteket és a Last Willt (váratlan kapcsolatvesztéskor).
Opcionálisan mesterséges késleltetést, üzenetvesztést és duplikálást is tud
(hálózati hibainjektálás).
"""
from __future__ import annotations

import random
from dataclasses import dataclass


def illeszkedik(minta: str, topic: str) -> bool:
    m, t = minta.split("/"), topic.split("/")
    for i, resz in enumerate(m):
        if resz == "#":
            return True
        if i >= len(t) or (resz != "+" and resz != t[i]):
            return False
    return len(m) == len(t)


@dataclass
class Uzenet:
    topic: str
    payload: bytes
    qos: int = 0
    retain: bool = False


class _Info:
    def wait_for_publish(self, timeout=None):
        return True


class AlBroker:
    def __init__(self, kesleltetes_s: float = 0.0, vesztes: float = 0.0,
                 duplikalas: float = 0.0, rng: random.Random | None = None, ora=None):
        self.kliensek: list[AlKliens] = []
        self.megorzott: dict[str, Uzenet] = {}
        self.kesleltetes_s, self.vesztes, self.duplikalas = kesleltetes_s, vesztes, duplikalas
        self.rng = rng or random.Random(0)
        self.ora = ora  # ha van, a késleltetést az órához adja (AlOra)
        self.osszes = 0

    def kliens(self, azonosito: str = "") -> "AlKliens":
        k = AlKliens(self, azonosito)
        return k

    def tovabbit(self, u: Uzenet, kuldo: "AlKliens | None" = None) -> None:
        self.osszes += 1
        if u.retain:
            self.megorzott[u.topic] = u
        if self.vesztes and self.rng.random() < self.vesztes:
            return
        peldany = 2 if self.duplikalas and self.rng.random() < self.duplikalas else 1
        if self.ora is not None and self.kesleltetes_s:
            self.ora.halad(self.kesleltetes_s)
        for k in list(self.kliensek):
            if any(illeszkedik(m, u.topic) for m in k.feliratkozasok):
                for _ in range(peldany):
                    k._kezbesit(u)


class AlKliens:
    def __init__(self, broker: AlBroker, azonosito: str):
        self.broker, self.azonosito = broker, azonosito
        self.feliratkozasok: dict[str, int] = {}
        self.will: Uzenet | None = None
        self.on_connect = None
        self.on_message = None
        self.csatlakozva = False

    # --- paho-szerű felület ---
    def will_set(self, topic, payload=None, qos=0, retain=False):
        self.will = Uzenet(topic, _bajt(payload), qos, retain)

    def connect(self, host="localhost", port=1883, keepalive=60):
        self.csatlakozva = True
        self.broker.kliensek.append(self)
        if self.on_connect:
            self.on_connect(self, None, {}, 0, None)

    def subscribe(self, topic, qos=0):
        self.feliratkozasok[topic] = qos
        for u in list(self.broker.megorzott.values()):
            if illeszkedik(topic, u.topic):
                self._kezbesit(u)

    def publish(self, topic, payload=None, qos=0, retain=False):
        self.broker.tovabbit(Uzenet(topic, _bajt(payload), qos, retain), self)
        return _Info()

    def loop_start(self):
        pass

    def loop_stop(self):
        pass

    def disconnect(self):
        """Szabályos bontás: a Last Will NEM megy ki."""
        self._levalaszt()

    # --- tesztsegéd ---
    def kapcsolat_megszakad(self):
        """Váratlan kapcsolatvesztés: a broker kiküldi a Last Willt."""
        self._levalaszt()
        if self.will:
            self.broker.tovabbit(self.will)

    def _levalaszt(self):
        if self in self.broker.kliensek:
            self.broker.kliensek.remove(self)
        self.csatlakozva = False

    def _kezbesit(self, u: Uzenet):
        if self.on_message:
            self.on_message(self, None, u)


def _bajt(p) -> bytes:
    if p is None:
        return b""
    return p if isinstance(p, bytes) else str(p).encode("utf-8")


class AlOra:
    """Állítható óra: a tesztekben nem kell valóban várni."""

    def __init__(self, kezdet: float = 1_000_000.0):
        self.t = kezdet

    def __call__(self) -> float:
        return self.t

    def halad(self, s: float) -> None:
        self.t += s

    alszik = halad
