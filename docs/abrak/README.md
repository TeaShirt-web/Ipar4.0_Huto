# Tervek és ábrák

A források szövegfájlok (`.dot`: Graphviz, `.mmd`: Mermaid), mellettük a kész PNG és SVG.
Újrarenderelés: `./render.sh` (Graphviz és Mermaid CLI kell hozzá).

| # | Ábra | Mit mutat | Forrás |
|---|---|---|---|
| 1 | Architektúra | szenzorok, adatok, beavatkozási és interakciós pontok, hálózati szolgáltatások | `1_architektura.dot` |
| 2 | Nulladrendű adatfolyam-ábra | a rendszer egy folyamatként, külső entitások, adattár, adatfolyamok | `2_dfd0.dot` |
| 3 | SysML bdd | a blokkok, összetételük és fontos értékeik mértékegységgel; CPS-besorolás a sztereotípiában | `3_sysml_bdd.mmd` |
| 4 | SysML ibd | a részek portjai és az áramló elemek (MQTT-topicok) | `4_sysml_ibd.dot` |
| 5 | SysML stm | a riasztási állapotgép és a tartalékhűtés-vezérlő | `5_sysml_allapotgep.dot` |
| 6 | SysML sd | egy mérés útja a riasztásig és a beavatkozásig, Last Will | `6_sysml_szekvencia.mmd` |
| 7 | SysML req | követelmények (K1–K6), az őket teljesítő blokkok és az igazoló tesztek, kísérletek | `7_sysml_kovetelmenyek.dot` |

## 1. Architektúra
![](1_architektura.png)

## 2. Nulladrendű adatfolyam-ábra
![](2_dfd0.png)

## 3. SysML blokkdefiníciós diagram
![](3_sysml_bdd.png)

## 4. SysML belső blokkdiagram
![](4_sysml_ibd.png)

## 5. SysML állapotgép
![](5_sysml_allapotgep.png)

## 6. SysML szekvenciadiagram
![](6_sysml_szekvencia.png)

## 7. SysML követelménydiagram
![](7_sysml_kovetelmenyek.png)
