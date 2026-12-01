# OWL v3.0.0 → Ventuno Q : couche matérielle (phase 1)

## Contenu
| Fichier | Rôle |
|---|---|
| `utils/ventuno_gpio.py` | **Nouveau** : backend Ventuno (bridge MCU / gpiod / mock), même interface que `gpiozero.OutputDevice` |
| `utils/output_manager.py` | **Seule modification** d'un fichier OWL : `utils/output_manager.py` (+12/−1) |
| `ventuno/mcu/ventuno_owl_io/ventuno_owl_io.ino` | Sketch STM32H5 : `owl_set`, `owl_all_off`, `owl_ping`, coupure de sécurité |
| `ventuno/fake_router.py` | Faux arduino-router pour tester sans carte |

Fichiers OWL **non modifiés** : `owl.py`, `GENERAL_CONFIG.ini` (`relay_num = 4`, `[Relays] 0=13 1=15 2=16 3=18`),
dashboard, MQTT, GPS, YOLO/`greenongreen.py`, ExHSV, ByteTrack, sensitivity, `config_manager.py`, `input_manager.py`.

## Installation
```bash
git clone -b ventuno-hal https://github.com/yessiman81/OpenWeedLocator owl && cd owl
# utils/ventuno_gpio.py déjà inclus
# patch output_manager.py déjà appliqué
pip install -r non_rpi_requirements.txt          # Ventuno / non-Pi : inclut msgpack (Bridge) et gpiozero
pip install -r requirements-gog.txt              # optionnel : YOLO (Green-on-Green)
```
Flasher `ventuno/mcu/ventuno_owl_io` sur le MCU (App Lab ou arduino-cli).

## Variables d'environnement
| Variable | Défaut | Rôle |
|---|---|---|
| `OWL_HAL` | auto (`/proc/device-tree/model` contient « ventuno ») | `ventuno` force la HAL, `none` la désactive |
| `OWL_VENTUNO_BACKEND` | `bridge` | `bridge`, `gpiod` ou `mock` |
| `OWL_VENTUNO_PINS` | `D0,D1,D2,D3` | broche par index de relais |
| `OWL_VENTUNO_SOCKET` | `/var/run/arduino-router.sock` | socket arduino-router |
| `OWL_VENTUNO_GPIOD` | — | `gpiochipN:ligne,...` (backend gpiod) |
| `OWL_VENTUNO_ACTIVE_LOW` | `0` | `1` pour les cartes relais actives à l'état bas |

## Procédure de test D0–D3
0. **À blanc, sur PC** : `OWL_HAL=ventuno OWL_VENTUNO_BACKEND=mock python -m utils.ventuno_gpio`
1. **Vérifier le Bridge** : `ls -l /var/run/arduino-router.sock` (droits de l'utilisateur `owl`)
2. **Chenillard + impulsions** : `OWL_HAL=ventuno python -m utils.ventuno_gpio`
   - LEDs (avec résistance de 330 Ω) sur D0..D3 : chenillard 250 ms, 3 tours
   - Oscilloscope sur D0 : 10 impulsions de 150 ms, période 500 ms
   - Mesurer la gigue (jitter) du front montant : la latence du Bridge doit rester < 5 ms
3. **Chaîne OWL complète sans caméra** : `python owl.py --input images/ --show-display`
   - Placer une plante verte à gauche, puis à droite de l'image → D0 … D3 s'allument selon la bande (largeur/4)
   - Durée à l'oscilloscope ≈ `actuation_duration` (0,15 s), retard ≈ `delay`
4. **Avec une AR0234** (`camera_type = auto` → USB, car pas de picamera) : `python owl.py`
5. **Sécurité** : tuer OWL (`kill -9`) pendant une sortie ON → le MCU coupe au bout de `MAX_ON_MS` (5 s)
6. **Non-régression** : `pytest tests/test_output_manager.py` (23 tests OK, HAL inactive hors Ventuno)

Attention : sur les cartes Arduino, D0/D1 servent souvent à `Serial1` (RX/TX). Ne pas utiliser Serial1 dans le sketch.
Les sorties MCU fournissent quelques mA en 3,3 V : passer par un transistor ou un module relais optocouplé.
