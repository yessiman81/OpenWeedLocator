# Architecture

## Le principe : ne changer que la couche matérielle

OWL est conçu pour un Raspberry Pi : il pilote ses relais avec `gpiozero` (`OutputDevice(pin='BOARD13')`). Sur le VENTUNO Q, ça ne peut pas marcher tel quel, pour deux raisons :

1. OWL considère toute carte **ARM64** comme un Raspberry Pi (`'aarch' in platform`) et tente d'utiliser la numérotation `BOARD`, propre au Pi.
2. Les broches **D0–D7** du VENTUNO Q n'appartiennent pas à Linux : elles sont pilotées par le **microcontrôleur STM32H5**. Linux doit lui envoyer un appel RPC (via le service `arduino-router`, appelé « Bridge »).

La solution : intercepter la création des relais à un seul endroit d'OWL et la confier à un nouveau module, `utils/ventuno_gpio.py`, qui expose **exactement la même interface** que `gpiozero.OutputDevice` (`on()`, `off()`, `close()`). Le reste d'OWL ne voit aucune différence.

```mermaid
flowchart LR
    subgraph Linux["Ubuntu (Dragonwing IQ8)"]
        CAM[AR0234 USB3] --> OWL["owl.py<br/>ExHSV / YOLO / ByteTrack"]
        OWL --> RC["RelayController<br/>(output_manager.py)"]
        RC --> VG["VentunoRelay<br/>(ventuno_gpio.py)"]
        VG -->|msgpack-RPC| AR[arduino-router]
    end
    subgraph MCU["STM32H5 (Zephyr)"]
        SK["ventuno_owl_io.ino<br/>owl_set / owl_all_off / owl_ping"]
    end
    AR -->|Bridge| SK
    SK --> D["D0–D7<br/>LEDs · relais · oscillo"]
    SK -.->|phase 3| CAN["CAN → ECU STM32G0"]
```

## Ce qui est modifié dans OWL

| Fichier | Changement | Effet si on n'est pas sur VENTUNO Q |
|---|---|---|
| `utils/output_manager.py` | +12 / −1 lignes : détection du VENTUNO Q, puis `VentunoRelay` à la place de `TestRelay` | Aucun : comportement d'origine |
| `owl.py` | +9 / −3 lignes : 3 variables d'environnement facultatives (`OWL_CAMERA_DEVICE`, `OWL_STREAM_PORT`, `OWL_CONTROLLER_INI`) | Aucun si elles sont absentes |
| `non_rpi_requirements.txt` | Dépendances hors Pi mises à jour (OWL v3 + `msgpack`, `gpiod`) | — |
| `utils/ventuno_gpio.py` | **Nouveau** | Pas importé hors VENTUNO Q |

**Jamais modifiés** : `GENERAL_CONFIG.ini`, le dashboard, MQTT, le GPS, YOLO, ExHSV, ByteTrack, les presets de sensibilité.

Tous les blocs ajoutés dans les fichiers d'OWL sont marqués `# VENTUNO HAL`, pour les retrouver facilement lors d'une mise à jour.

## Le détail du branchement dans `output_manager.py`

```python
# --- VENTUNO HAL (début) ---
try:
    from utils.ventuno_gpio import is_ventuno, VentunoRelay
    VENTUNO = is_ventuno()
except ImportError:
    VENTUNO = False
# --- VENTUNO HAL (fin) ---

def get_platform_config():
    if VENTUNO:   # pas de gpiozero/lgpio, buzzer et LEDs du Pi en mode test
        return True, None
    ...

# dans RelayControl.__init__, branche « mode test » :
self.relay_dict[relay] = VentunoRelay(relay, board_pin) if VENTUNO else TestRelay(board_pin)
```

On réutilise volontairement le **mode test** d'OWL : le buzzer et les LEDs d'état du Pi deviennent des objets factices, et seuls les relais sont remplacés par de vraies sorties.

## Les trois backends de sortie

`ventuno_gpio.py` choisit le backend avec `OWL_VENTUNO_BACKEND` :

| Backend | Sorties | Usage |
|---|---|---|
| `bridge` (défaut) | D0–D7 du STM32H5, via `arduino-router` | Cas normal |
| `gpiod` | Lignes GPIO Linux du connecteur 40 broches (libgpiod v2) | Si on préfère ne pas passer par le microcontrôleur |
| `mock` | Aucune, affiche ON/OFF dans le terminal | Développement sur PC |

Le choix de la broche se fait par **index de relais** (`OWL_VENTUNO_PINS=D0,D1,D2,D3`), pas par les numéros `BOARD` de `[Relays]` dans `GENERAL_CONFIG.ini`. Ces derniers restent dans le fichier (OWL les valide toujours) mais sont ignorés sur VENTUNO Q.

## Le sketch du microcontrôleur

`ventuno/mcu/ventuno_owl_io/ventuno_owl_io.ino` expose trois fonctions au Linux :

| Fonction | Rôle |
|---|---|
| `owl_set(pin, état)` | Allume ou éteint une sortie D0–D7 |
| `owl_all_off()` | Éteint tout |
| `owl_ping()` | Répond `true` (test de liaison) |

Sécurités et confort :
- **Coupure automatique** : une sortie restée active plus de `MAX_ON_MS` (5 s par défaut) est coupée par le microcontrôleur, même si Linux ou OWL plante.
- **Témoin sur la matrice LED** : la LED *i* de la ligne du haut s'allume avec la sortie D*i*. On peut donc tester sans rien câbler.

## Deux caméras = deux instances d'OWL

OWL traite une caméra par processus. On lance donc **deux instances**, exactement comme deux OWL montés sur une même rampe :

| Instance | Caméra | Largeur | Sorties | Flux vidéo | `device_id` MQTT |
|---|---|---|---|---|---|
| `owl@left` | AR0234 gauche | 0 – 1,5 m | D0–D3 | `:8001` | `owl-left` |
| `owl@right` | AR0234 droite | 1,5 – 3 m | D4–D7 | `:8002` | `owl-right` |

Chaque instance garde `relay_num = 4`. Elles partagent le même `GENERAL_CONFIG.ini` comme référence : `ventuno/make_camera_configs.py` en dérive une config par caméra. Les deux sont pilotées par le **dashboard networked** d'OWL, qui tourne sur le VENTUNO Q lui-même.

## Les outils du dossier `ventuno/`

| Fichier | Rôle |
|---|---|
| `preflight.py` | Contrôles avant démarrage : dépendances, config, stockage, microcontrôleur, caméras, réseau, conflits entre instances |
| `make_camera_configs.py` | Génère `config/ventuno_{left,right}.ini` et `config/ventuno_{left,right}_controller.ini` |
| `instances/{left,right}.env` | Réglages de chaque instance |
| `systemd/owl@.service` | Service systemd ; `preflight.py` est lancé avant chaque démarrage |
| `mcu/ventuno_owl_io/` | Sketch STM32H5 |
| `fake_router.py` | Faux `arduino-router` pour tester sans carte |
| `TUTO_MISE_EN_SERVICE.md` | Version texte de la page [Mise en service](Mise-en-service) |
| `wiki/` | Sources de ce wiki, publiées automatiquement par `.github/workflows/ventuno-wiki.yml` |
