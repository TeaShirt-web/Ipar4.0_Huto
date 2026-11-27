"""Vékony réteg a paho-mqtt köré.

- Érthető hibaüzenetet ad, ha a paho-mqtt nincs telepítve.
- A paho-mqtt 1.x és 2.x változatával is működik (a 2.x-ben megváltozott a
  Client létrehozása és a visszahívások aláírása).
"""
from __future__ import annotations


def uj_kliens(kliens_azonosito: str):
    try:
        import paho.mqtt.client as mqtt
    except ImportError:
        raise SystemExit("A paho-mqtt nincs telepítve. Futtasd: pip install -r requirements.txt") from None
    if hasattr(mqtt, "CallbackAPIVersion"):  # paho-mqtt 2.x
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=kliens_azonosito)
    return mqtt.Client(client_id=kliens_azonosito)  # paho-mqtt 1.x


def csatlakozik(kliens, cim: str, port: int, keepalive: int = 30) -> None:
    try:
        kliens.connect(cim, port, keepalive)
    except OSError as e:
        raise SystemExit(
            f"Nem sikerült csatlakozni a brokerhez ({cim}:{port}): {e}\n"
            "Fut a Mosquitto? Lásd a README 'MQTT-adatút' részét.") from None
