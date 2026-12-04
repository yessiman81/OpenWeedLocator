# Dépannage

> [!TIP]
> Premier réflexe : lancer `python ventuno/preflight.py --env ventuno/instances/left.env` (ajouter `--env ventuno/instances/right.env` pour les deux caméras). Il détecte la plupart des problèmes ci-dessous et indique quoi faire.

## Symptômes fréquents

| Symptôme | Cause probable | Action |
|---|---|---|
| `Unable to read from video source` | Mauvais `/dev/video*`, ou caméra débranchée | Refaire l'étape [B3](Mise-en-service#b3-trouver-le-chemin-de-la-caméra) et utiliser le chemin `by-path` |
| 5 à 10 images/s seulement | Caméra en USB 2, ou format YUYV | Autre port ou câble ([B2](Mise-en-service#b2-brancher-la-caméra)) ; essayer 1280×720 |
| `owl_ping` échoue | Sketch non chargé, ou `arduino-router` arrêté | Refaire [C5](Mise-en-service#c5-programmer-le-microcontrôleur-stm32h5) ; `systemctl status arduino-router` |
| `Permission denied` sur le socket | Droits sur `/var/run/arduino-router.sock` | `ls -l /var/run/arduino-router.sock`, ajouter l'utilisateur au groupe indiqué |
| OWL semble figé au démarrage | MQTT activé et aucune clé USB montée | Monter une clé ([E1](Mise-en-service#e1-stockage-des-images-obligatoire-dès-que-mqtt-est-activé)) ou faire l'essai sans MQTT (partie D) |
| Aucune LED ne s'allume avec MQTT | Détection désactivée (normal au démarrage) | L'activer depuis le dashboard ou avec `mosquitto_pub` ([E3](Mise-en-service#e3-contrôle-puis-lancement-de-la-caméra-gauche)) |
| Une sortie reste allumée puis s'éteint seule au bout de 5 s | OWL ou Linux a planté pendant une pulvérisation | C'est la sécurité du microcontrôleur (`MAX_ON_MS`) : consulter les logs d'OWL |
| La carte redémarre quand la caméra et le NPU travaillent | Alimentation trop faible | Utiliser l'alimentation recommandée par Arduino |

## Pièges détectés par `preflight.py`

| Problème | Ce qui se passerait sans le contrôle |
|---|---|
| Pas de clé USB sous `/media/<user>/` et `save_directory` qui n'est pas un point de montage (avec MQTT activé) | **OWL reste bloqué au démarrage, sans message** (sur un Pi, ce sont les LEDs qui signalent l'erreur) |
| `OWL_CAMERA_DEVICE` absent | OWL ouvre `/dev/video0`, qui n'est pas l'AR0234 |
| Même `device_id`, ou mode `standalone` avec deux instances | Topics MQTT partagés : commandes mélangées, déconnexions en boucle |
| Même GPS série lu par les deux instances | Trames NMEA partagées entre les deux, donc corrompues |
| Résolution IMX296 (1456×1088) demandée à l'AR0234 | Résolution différente de celle attendue |
| `controller_type` différent de `none` | Boutons `gpiozero` (propres au Pi) indisponibles |
| Socket `arduino-router` absent, ou sketch non flashé | Relais inopérants |

## Tester les sorties sans OWL

```bash
# À blanc, sur n'importe quel PC
OWL_HAL=ventuno OWL_VENTUNO_BACKEND=mock python -m utils.ventuno_gpio

# Sur la carte : chenillard D0→D3 puis 10 impulsions de 150 ms sur D0
OWL_HAL=ventuno python -m utils.ventuno_gpio

# Idem pour la caméra droite
OWL_HAL=ventuno OWL_VENTUNO_PINS=D4,D5,D6,D7 python -m utils.ventuno_gpio
```

À l'oscilloscope, la durée des impulsions doit valoir environ `actuation_duration` (0,15 s) et la gigue rester sous 5 ms.

Test de sécurité : un `kill -9` sur OWL pendant qu'une sortie est active → le microcontrôleur la coupe au bout de 5 s.

## Où sont les logs ?

| Quoi | Commande |
|---|---|
| OWL lancé à la main | `tail -50 logs/owl.jsonl` |
| OWL en service | `journalctl -u owl@left -n 100` |
| Liaison avec le microcontrôleur | `journalctl -u arduino-router -n 50` |
| Messages MQTT | `mosquitto_sub -t 'owl/#' -v` |

## Signaler un problème

Ouvre une [issue](https://github.com/yessiman81/OpenWeedLocator/issues) en indiquant :

1. le modèle de carte et les versions : sorties de `cat /proc/device-tree/model`, `lsb_release -a`, `python3 --version` ;
2. la caméra : sorties de `v4l2-ctl --list-devices` et `v4l2-ctl -d <caméra> --list-formats-ext` ;
3. la sortie complète de `python ventuno/preflight.py ...` ;
4. les 50 dernières lignes d'OWL : `tail -50 logs/owl.jsonl` ;
5. la branche et le commit : `git log --oneline -1`.
