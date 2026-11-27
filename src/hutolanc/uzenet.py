"""Az MQTT-üzenetek formátuma és ellenőrzése.

Egy mérési üzenet nem csak a számot hordozza, hanem a jelentését is
(az "adat eredete"): mértékegység, forrás, pontosság, mintavételi idő,
valamint sorszám (üzenetvesztés észlelése) és küldési időbélyeg (késleltetésmérés).

Példa:
{
  "v": 1,
  "szallitmany": "kamion1",
  "szenzor": "T1-hatso",
  "sorszam": 42,
  "szim_ido_s": 420.0,
  "kuldes_ido": 1764260000.123,
  "homerseklet": 5.3,
  "mertekegyseg": "°C",
  "pontossag_C": 0.5,
  "mintavetel_s": 10.0
}

Topicok (elotag = "hutolanc"):
  hutolanc/<szallitmany>/homerseklet   mérések            (publikáló -> feldolgozó, műszerfal)
  hutolanc/<szallitmany>/allapot       "online"/"offline" (megőrzött; az "offline"-t Last Willként a broker küldi)
  hutolanc/<szallitmany>/riasztas      riasztások         (3. rész)
  hutolanc/<szallitmany>/parancs       beavatkozás        (3. rész)
"""
from __future__ import annotations

import json
import math

VERZIO = 1
MERTEKEGYSEG = "°C"
ESZSZERU_TARTOMANY_C = (-40.0, 60.0)  # ezen kívül biztosan szenzorhiba

KOTELEZO = {
    "v": int, "szallitmany": str, "szenzor": str, "sorszam": int,
    "szim_ido_s": (int, float), "kuldes_ido": (int, float), "homerseklet": (int, float),
    "mertekegyseg": str, "pontossag_C": (int, float), "mintavetel_s": (int, float),
}


class ErvenytelenUzenet(ValueError):
    pass


def topic(elotag: str, szallitmany: str, fajta: str) -> str:
    return f"{elotag}/{szallitmany}/{fajta}"


def meres_uzenet(szallitmany: str, szenzor: str, sorszam: int, szim_ido_s: float,
                 kuldes_ido: float, homerseklet: float, pontossag_C: float,
                 mintavetel_s: float) -> bytes:
    return json.dumps({
        "v": VERZIO, "szallitmany": szallitmany, "szenzor": szenzor, "sorszam": sorszam,
        "szim_ido_s": round(szim_ido_s, 3), "kuldes_ido": round(kuldes_ido, 6),
        "homerseklet": homerseklet, "mertekegyseg": MERTEKEGYSEG,
        "pontossag_C": pontossag_C, "mintavetel_s": mintavetel_s,
    }, ensure_ascii=False).encode("utf-8")


def meres_beolvas(payload: bytes | str) -> dict:
    """JSON -> dict, a formátum és az értékek ellenőrzésével. Hibánál ErvenytelenUzenet."""
    try:
        m = json.loads(payload)
    except (ValueError, UnicodeDecodeError) as e:
        raise ErvenytelenUzenet(f"nem JSON: {e}") from None
    if not isinstance(m, dict):
        raise ErvenytelenUzenet("nem JSON-objektum")
    for kulcs, tipus in KOTELEZO.items():
        if kulcs not in m:
            raise ErvenytelenUzenet(f"hiányzó mező: {kulcs}")
        if isinstance(m[kulcs], bool) or not isinstance(m[kulcs], tipus):
            raise ErvenytelenUzenet(f"rossz típusú mező: {kulcs}")
    if m["v"] != VERZIO:
        raise ErvenytelenUzenet(f"ismeretlen verzió: {m['v']}")
    if m["mertekegyseg"] != MERTEKEGYSEG:
        raise ErvenytelenUzenet(f"rossz mértékegység: {m['mertekegyseg']}")
    t = float(m["homerseklet"])
    if not math.isfinite(t) or not ESZSZERU_TARTOMANY_C[0] <= t <= ESZSZERU_TARTOMANY_C[1]:
        raise ErvenytelenUzenet(f"valószerűtlen hőmérséklet: {t}")
    if m["sorszam"] < 1:
        raise ErvenytelenUzenet("a sorszám 1-től indul")
    return m
