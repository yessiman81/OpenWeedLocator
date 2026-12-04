# Configuration

Toute la configuration propre au VENTUNO Q passe par des **variables d'environnement**, regroupées dans un fichier `.env` par instance. `GENERAL_CONFIG.ini` reste le fichier de réglage d'OWL que tu connais (sensibilité, algorithme, zone d'actionnement…).

## Les fichiers d'instance

`ventuno/instances/left.env` :

```ini
# Caméra GAUCHE (0 - 1,5 m) - instance OWL n°1
OWL_HAL=ventuno
OWL_CONFIG=config/ventuno_left.ini
OWL_CONTROLLER_INI=config/ventuno_left_controller.ini
OWL_CAMERA_DEVICE=/dev/v4l/by-path/A_REMPLACER-video-index0
OWL_STREAM_PORT=8001
OWL_VENTUNO_BACKEND=bridge
OWL_VENTUNO_PINS=D0,D1,D2,D3
```

`ventuno/instances/right.env` est identique, avec `ventuno_right`, le port `8002` et les broches `D4,D5,D6,D7`.

> [!IMPORTANT]
> Remplace `A_REMPLACER` par le vrai chemin de chaque caméra (`ls -l /dev/v4l/by-path/`). Les deux AR0234 sont identiques : seul le **port USB** permet de les distinguer, donc chaque caméra doit toujours rester branchée sur le même port. N'utilise pas `/dev/video0`, qui correspond souvent au matériel vidéo interne du Qualcomm.

## Toutes les variables

| Variable | Défaut | Rôle |
|---|---|---|
| `OWL_HAL` | auto (`/proc/device-tree/model` contient « ventuno ») | `ventuno` force la couche VENTUNO Q, `none` la désactive |
| `OWL_CONFIG` | — | Config OWL de l'instance (utilisée par systemd et `preflight.py`) |
| `OWL_CONTROLLER_INI` | `config/CONTROLLER.ini` | Fichier MQTT / réseau / GPS de l'instance |
| `OWL_CAMERA_DEVICE` | `/dev/video0` (comportement d'origine) | Chemin `/dev/v4l/by-path/...`, numéro, ou URL de flux |
| `OWL_STREAM_PORT` | `8001` | Port du flux vidéo MJPEG |
| `OWL_VENTUNO_BACKEND` | `bridge` | `bridge`, `gpiod` ou `mock` (voir [Architecture](Architecture#les-trois-backends-de-sortie)) |
| `OWL_VENTUNO_PINS` | `D0,D1,D2,D3` | Broche pour chaque index de relais |
| `OWL_VENTUNO_SOCKET` | `/var/run/arduino-router.sock` | Socket de `arduino-router` |
| `OWL_VENTUNO_GPIOD` | — | `gpiochipN:ligne,...` pour chaque relais (backend `gpiod`) |
| `OWL_VENTUNO_ACTIVE_LOW` | `0` | `1` pour les cartes relais actives à l'état bas |

## Générer les configs des deux caméras

À refaire **après chaque modification de `GENERAL_CONFIG.ini`** :

```bash
python ventuno/make_camera_configs.py --width 1920 --height 1200 --save-dir /media/owl/DATA
```

| Option | Rôle |
|---|---|
| `--width`, `--height` | Résolution de l'AR0234 (1920×1200, 1920×1080 ou 1280×720) |
| `--save-dir` | Dossier d'enregistrement des images |
| `--log-fps` | OWL affiche ses images/s dans le terminal |

Si `config/CONTROLLER.ini` existe (créé par l'installation du dashboard), il sert de base ; sinon c'est `CONTROLLER_TEMPLATE.ini`.

## Lancer une instance

À la main, pour un essai :

```bash
set -a; . ventuno/instances/left.env; set +a
python ventuno/preflight.py --pulse
python owl.py --config $OWL_CONFIG
```

En service, au démarrage de la carte :

```bash
sed -e "s#/home/owl#$HOME#g" -e "s#^User=owl#User=$USER#" ventuno/systemd/owl@.service \
  | sudo tee /etc/systemd/system/owl@.service
sudo systemctl daemon-reload
sudo systemctl enable --now owl@left owl@right
journalctl -u owl@left -f
```

Si `preflight.py` détecte un problème, le service ne démarre pas et la raison s'affiche dans `journalctl`.

> [!NOTE]
> Avec MQTT activé, la détection reste **désactivée au démarrage** tant que le dashboard ne l'active pas : c'est le comportement normal d'OWL. Pour un essai sans dashboard :
> `mosquitto_pub -t owl/owl-left/commands -m '{"action":"set_detection_enable","value":true}'`

## GPS RTK

En mode networked, c'est le **contrôleur** (le dashboard) qui gère le GPS, pas chaque instance : il écoute les trames NMEA sur le port TCP 8500. Pour un GPS série branché sur le VENTUNO Q, active `[GPS] enable = True` dans le `CONTROLLER.ini` du dashboard, puis relaie les trames :

```bash
socat /dev/serial/by-id/<gps>,b115200,raw,echo=0 TCP:localhost:8500
```

Ne fais **pas** lire le même port série par les deux instances : les trames seraient partagées entre elles, donc corrompues.

## Câblage des sorties

| Sortie | Instance | Bande d'image | Témoin matrice LED |
|---|---|---|---|
| D0 | gauche | 1re bande (à gauche) | LED 1, ligne du haut |
| D1 | gauche | 2e bande | LED 2 |
| D2 | gauche | 3e bande | LED 3 |
| D3 | gauche | 4e bande (à droite) | LED 4 |
| D4–D7 | droite | bandes 1 à 4 | LEDs 5 à 8 |

> [!WARNING]
> Les sorties du STM32H5 fournissent **quelques mA en 3,3 V**. Pour un relais ou une électrovanne, passe toujours par un transistor ou un module relais optocouplé. D0 et D1 servent aussi à `Serial1` (RX/TX) : ne l'utilise pas dans le sketch.
