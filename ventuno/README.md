# OWL v3.0.0 → Ventuno Q : couche matérielle (phase 1, 2 caméras)

> **Première mise en service : suivre [TUTO_MISE_EN_SERVICE.md](TUTO_MISE_EN_SERVICE.md).**
> Documentation complète : [wiki du dépôt](https://github.com/yessiman81/OpenWeedLocator/wiki) (sources dans [`wiki/`](wiki/)).

## Principe
Une instance OWL par caméra, comme deux OWL sur une rampe :

| Instance | Caméra | Largeur | Sorties | Flux vidéo | MQTT `device_id` |
|---|---|---|---|---|---|
| `owl@left`  | AR0234 gauche | 0 – 1,5 m | D0–D3 | :8001 | `owl-left`  |
| `owl@right` | AR0234 droite | 1,5 – 3 m | D4–D7 | :8002 | `owl-right` |

Chaque instance garde `relay_num = 4`. Les deux sont pilotées par le dashboard
**networked** d'OWL (topics `owl/<device_id>/...`), qui tourne sur le Ventuno.

## Contenu
| Fichier | Rôle |
|---|---|
| `utils/ventuno_gpio.py` | **Nouveau** : backend Ventuno (bridge MCU / gpiod / mock), même interface que `gpiozero.OutputDevice` |
| `utils/output_manager.py` | **Modifié** (+12/−1) : relais Ventuno à la place des relais de test |
| `owl.py` | **Modifié** (+9/−3), uniquement via des variables d'environnement, sans effet si elles sont absentes : `OWL_CAMERA_DEVICE`, `OWL_STREAM_PORT`, `OWL_CONTROLLER_INI` |
| `non_rpi_requirements.txt` | Dépendances non-Pi mises à jour pour OWL v3 + Ventuno |
| `ventuno/preflight.py` | Contrôles avant démarrage (dépendances, config, stockage, MCU, caméras, réseau, conflits entre instances) |
| `ventuno/make_camera_configs.py` | Génère `config/ventuno_{left,right}.ini` et `config/ventuno_{left,right}_controller.ini` |
| `ventuno/instances/{left,right}.env` | Réglages de chaque instance (caméra, broches, ports, fichiers de config) |
| `ventuno/systemd/owl@.service` | Service systemd : `owl@left`, `owl@right` (le contrôle preflight s'exécute avant chaque démarrage) |
| `ventuno/mcu/ventuno_owl_io/ventuno_owl_io.ino` | Sketch STM32H5 : `owl_set`, `owl_all_off`, `owl_ping` sur D0–D7, coupure de sécurité |
| `ventuno/fake_router.py` | Faux arduino-router pour tester sans carte |

**Non modifiés** : `GENERAL_CONFIG.ini` (référence des deux caméras), dashboard, MQTT, GPS, YOLO, ExHSV, ByteTrack, sensitivity.

## Installation
```bash
git clone -b ventuno-hal https://github.com/yessiman81/OpenWeedLocator ~/owl && cd ~/owl
python3 -m venv ~/.virtualenvs/owl && source ~/.virtualenvs/owl/bin/activate
pip install -r non_rpi_requirements.txt
pip install -r requirements-gog.txt                 # optionnel : YOLO
sudo apt install mosquitto v4l-utils                # broker MQTT local + outils caméra
```
Flasher `ventuno/mcu/ventuno_owl_io` sur le MCU (App Lab ou arduino-cli).

## Mise en service des 2 caméras
1. **Identifier les caméras.** Elles sont identiques, donc on les distingue par leur port USB :
   ```bash
   v4l2-ctl --list-devices
   ls -l /dev/v4l/by-path/
   ```
   Reporter le chemin `...-video-index0` de chaque caméra dans `ventuno/instances/left.env` et `right.env`
   (`OWL_CAMERA_DEVICE`). **Ne pas utiliser `/dev/video0`** : sur Qualcomm, ce nœud correspond souvent au
   matériel vidéo interne. Brancher toujours chaque caméra sur le même port USB.
2. **Générer les configs** (à refaire après chaque mise à jour de `GENERAL_CONFIG.ini`) :
   ```bash
   python ventuno/make_camera_configs.py --width 1920 --height 1200 --save-dir /media/owl/DATA
   ```
   Si `config/CONTROLLER.ini` existe (après l'installation du dashboard), il sert de base ;
   sinon `CONTROLLER_TEMPLATE.ini` est utilisé.
3. **Contrôler** (les deux instances ensemble, avec une impulsion sur chaque sortie) :
   ```bash
   python ventuno/preflight.py --env ventuno/instances/left.env --env ventuno/instances/right.env --pulse
   ```
   Il ne doit rester aucun `[FAIL]`.
4. **Lancer à la main** pour un essai :
   ```bash
   set -a; . ventuno/instances/left.env; set +a; python owl.py --config $OWL_CONFIG
   ```
5. **Services** :
   ```bash
   sudo cp ventuno/systemd/owl@.service /etc/systemd/system/ && sudo systemctl daemon-reload
   sudo systemctl enable --now owl@left owl@right
   ```
6. Activer la détection depuis le dashboard networked. Au démarrage, la détection reste désactivée tant
   que le dashboard ne l'active pas : c'est le comportement normal d'OWL.

## Pièges détectés par `preflight.py`
| Problème | Conséquence sans contrôle |
|---|---|
| Pas de clé USB sous `/media/<user>/` et `save_directory` qui n'est pas un point de montage (avec MQTT activé) | **OWL reste bloqué au démarrage, sans message** (sur un Pi, ce sont les LEDs qui signalent l'erreur) |
| `OWL_CAMERA_DEVICE` absent | OWL ouvre `/dev/video0`, qui n'est pas l'AR0234 |
| Même `device_id` ou mode `standalone` avec 2 instances | Topics MQTT partagés : commandes mélangées, déconnexions en boucle |
| Même GPS série lu par les 2 instances | Trames NMEA partagées entre les deux, donc corrompues |
| Résolution IMX296 (1456×1088) demandée à l'AR0234 | Résolution différente de celle attendue |
| `controller_type` différent de `none` | Boutons gpiozero (propres au Pi) indisponibles |
| Socket arduino-router absent, ou sketch non flashé | Relais inopérants |

## GPS RTK
En mode networked, c'est le contrôleur qui gère le GPS (serveur NMEA TCP, port 8500), pas chaque instance.
Pour un GPS série branché sur le Ventuno, relayer les trames vers ce serveur
(`[GPS] enable = True` dans le CONTROLLER.ini du dashboard), par exemple :
```bash
socat /dev/serial/by-id/<gps>,b115200,raw,echo=0 TCP:localhost:8500
```

## Variables d'environnement
| Variable | Défaut | Rôle |
|---|---|---|
| `OWL_HAL` | auto (`/proc/device-tree/model` contient « ventuno ») | `ventuno` force la HAL, `none` la désactive |
| `OWL_CAMERA_DEVICE` | `/dev/video0` (comportement d'origine) | chemin `/dev/v4l/by-path/...`, numéro, ou URL de flux |
| `OWL_STREAM_PORT` | `8001` | port du flux MJPEG |
| `OWL_CONTROLLER_INI` | `config/CONTROLLER.ini` | fichier MQTT / réseau / GPS de l'instance |
| `OWL_CONFIG` | — | config de l'instance (utilisée par systemd et preflight) |
| `OWL_VENTUNO_BACKEND` | `bridge` | `bridge`, `gpiod` ou `mock` |
| `OWL_VENTUNO_PINS` | `D0,D1,D2,D3` | broche par index de relais |
| `OWL_VENTUNO_SOCKET` | `/var/run/arduino-router.sock` | socket arduino-router |
| `OWL_VENTUNO_GPIOD` | — | `gpiochipN:ligne,...` (backend gpiod) |
| `OWL_VENTUNO_ACTIVE_LOW` | `0` | `1` pour les cartes relais actives à l'état bas |

## Tests matériels D0–D7
- À blanc, sur PC : `OWL_HAL=ventuno OWL_VENTUNO_BACKEND=mock python -m utils.ventuno_gpio`
- Chenillard et impulsions : `OWL_HAL=ventuno python -m utils.ventuno_gpio` (D0–D3 ; pour D4–D7, ajouter `OWL_VENTUNO_PINS=D4,D5,D6,D7`)
- Oscilloscope : la durée doit valoir environ `actuation_duration` (0,15 s) et la gigue rester sous 5 ms
- Sécurité : un `kill -9` pendant qu'une sortie est ON → le MCU la coupe au bout de `MAX_ON_MS` (5 s)

Attention : D0/D1 servent souvent à `Serial1` (RX/TX), ne pas utiliser Serial1 dans le sketch.
Les sorties MCU fournissent quelques mA en 3,3 V : passer par un transistor ou un module relais optocouplé.
