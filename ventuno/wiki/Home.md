# OpenWeedLocator sur Arduino VENTUNO Q

**Détection de mauvaises herbes et pulvérisation localisée avec OpenWeedLocator v3, sur une carte Arduino VENTUNO Q (Qualcomm Dragonwing IQ8 + STM32H5).**

[![OWL](https://img.shields.io/badge/OpenWeedLocator-v3.0.0-2e7d32)](https://github.com/geezacoleman/OpenWeedLocator)
[![Carte](https://img.shields.io/badge/Carte-Arduino%20VENTUNO%20Q-00979D)](https://docs.arduino.cc/hardware/ventuno-q)
[![Branche](https://img.shields.io/badge/branche-ventuno--hal-blue)](https://github.com/yessiman81/OpenWeedLocator/tree/ventuno-hal)
[![Phase](https://img.shields.io/badge/phase-1%20%E2%80%94%20essais%20D0%E2%80%93D7-orange)](Feuille-de-route)
[![Licence](https://img.shields.io/badge/licence-MIT-yellow)](https://github.com/yessiman81/OpenWeedLocator/blob/ventuno-hal/LICENSE)

> [!NOTE]
> Ceci est une **adaptation communautaire, non officielle**, d'[OpenWeedLocator](https://github.com/geezacoleman/OpenWeedLocator) (OWL), le projet open source de Guy Coleman et de ses contributeurs. Pour OWL lui-même (principe, algorithmes, montage sur Raspberry Pi), la référence reste la [documentation officielle](https://docs.openweedlocator.org).

---

## En bref

OWL est un système de détection de mauvaises herbes par caméra. À l'origine, il tourne sur Raspberry Pi : il repère le vert dans l'image (ou utilise un modèle YOLO) et déclenche des électrovannes par relais, pour ne pulvériser que là où il y a une plante.

Cette version fait tourner **OWL v3 presque sans modification** sur un **Arduino VENTUNO Q**. Seule la **couche matérielle** (les sorties relais) est remplacée :

| On garde tel quel | On remplace |
|---|---|
| `GENERAL_CONFIG.ini`, dashboard web, MQTT, GPS | Les GPIO du Raspberry Pi (`gpiozero`)… |
| Algorithmes ExHSV, YOLO, ByteTrack, presets de sensibilité | …par les broches **D0–D7** du microcontrôleur STM32H5 du VENTUNO Q |
| Architecture système d'OWL | (via `utils/ventuno_gpio.py`, un seul fichier nouveau) |

Au total, **3 fichiers d'OWL sont touchés, pour environ 25 lignes**, et tout le reste est ajouté dans un dossier `ventuno/` séparé. Les mises à jour d'OWL officiel s'intègrent donc facilement (voir [Suivre OWL officiel](Suivre-OWL-officiel)).

## Le matériel visé

<p align="center">
  <img src="images/architecture-systeme.png" alt="Architecture système : 2 caméras AR0234 en USB 3.0 vers le Ventuno Q (OpenWeedLocator + GPS RTK), puis bus CAN 500 kbit/s vers 3 ECU de 20 voies, chacun pilotant 20 buses sur 1 m de rampe" width="400">
</p>

<p align="center"><em>Architecture cible (phase 3). En phase 1, le CAN est remplacé par les sorties de test D0–D7 du VENTUNO Q.</em></p>

- **Calculateur** : Arduino VENTUNO Q (Linux ARM64, NPU Qualcomm Hexagon)
- **Caméras** : 2 × Arducam AR0234 USB3, chacune couvrant 1,5 m
- **GPS** : récepteur RTK (série ou TCP)
- **Sorties de test (phase 1)** : LEDs, relais optocouplés, oscilloscope sur D0–D7
- **Pulvérisation (phase 3)** : 3 ECU STM32G0 de 20 voies chacun (ECU1 : 0–1 m, ECU2 : 1–2 m, ECU3 : 2–3 m), reliés par un bus CAN à 500 kbit/s

## Par où commencer ?

| Tu veux… | Va sur |
|---|---|
| **Mettre en service une carte, pas à pas** | 👉 [Mise en service](Mise-en-service) |
| Comprendre comment c'est construit | [Architecture](Architecture) |
| Régler les variables, les deux caméras, le GPS | [Configuration](Configuration) |
| Résoudre un problème | [Dépannage](Depannage) |
| Savoir ce qui arrive ensuite (NPU, CAN) | [Feuille de route](Feuille-de-route) |
| Intégrer une nouvelle version d'OWL | [Suivre OWL officiel](Suivre-OWL-officiel) |

## Démarrage express (si tu connais déjà OWL)

```bash
git clone -b ventuno-hal https://github.com/yessiman81/OpenWeedLocator ~/owl && cd ~/owl
python3 -m venv ~/.virtualenvs/owl && source ~/.virtualenvs/owl/bin/activate
pip install -r non_rpi_requirements.txt
sudo apt install -y mosquitto v4l-utils
# Flasher ventuno/mcu/ventuno_owl_io sur le STM32H5 (Arduino App Lab), puis :
OWL_HAL=ventuno python -m utils.ventuno_gpio          # chenillard D0→D3
python ventuno/make_camera_configs.py --width 1920 --height 1200
python ventuno/preflight.py --env ventuno/instances/left.env --pulse
```

La première fois, suis plutôt la [Mise en service](Mise-en-service) complète : elle valide chaque étape avant de passer à la suivante.

## État du projet

| Phase | Contenu | État |
|---|---|---|
| 1 | OWL v3 sur VENTUNO Q, 2 caméras, sorties D0–D7 | ✅ code prêt, essais en cours |
| 2 | Inférence YOLO sur le NPU Hexagon (QNN) | 🔜 à venir |
| 3 | Sorties CAN vers 3 ECU STM32G0 (60 voies) | 📋 planifié |

## Contribuer

- **Un bug, une question ?** Ouvre une [issue](https://github.com/yessiman81/OpenWeedLocator/issues) en joignant la sortie de `preflight.py` (voir [Dépannage](Depannage#signaler-un-problème)).
- **Une amélioration ?** Fais une pull request vers la branche `ventuno-hal`. Règle d'or : **ne pas modifier le pipeline d'OWL**, tout ce qui est propre au VENTUNO Q va dans `utils/ventuno_gpio.py` ou `ventuno/`.

## Crédits et licence

OpenWeedLocator © Guy Coleman et contributeurs, sous licence MIT. Cette adaptation est distribuée sous la même licence. Arduino, VENTUNO, Qualcomm, Dragonwing et Hexagon sont des marques de leurs propriétaires respectifs.
