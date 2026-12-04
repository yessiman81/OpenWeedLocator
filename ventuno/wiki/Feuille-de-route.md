# Feuille de route

La stratégie : avancer par petites étapes, chacune validée avant la suivante, sans jamais toucher au pipeline d'OWL. Chaque nouveauté s'ajoute derrière une interface qu'OWL utilise déjà.

| Étape | Objectif | Point d'accroche dans OWL | État |
|---|---|---|---|
| 1 | OWL v3 tourne sur VENTUNO Q, 2 caméras, sorties D0–D7 | Création des relais (`output_manager.py`) | ✅ code prêt, essais en cours |
| 2 | Inférence YOLO sur le NPU Hexagon (QNN) | Chargement du modèle | 🔜 à venir |
| 3 | Mesure des images/s, deux caméras actives en même temps | — | 🔜 |
| 4 | ExHSV et ByteTrack inchangés, validés avec le nouveau détecteur | — | 🔜 |
| 5 | Sorties CAN vers les ECU STM32G0 (60 voies) | Aucun : nouveau backend `can` dans `ventuno_gpio.py` | 📋 planifié |

## Étape 2 : YOLO sur le NPU Hexagon

Le principe est le même que pour les sorties : **un seul point d'accroche**, là où OWL charge le modèle Ultralytics.

- Exporter le modèle YOLO en ONNX.
- L'exécuter sur le NPU, soit avec ONNX Runtime et son moteur d'exécution QNN, soit avec un modèle compilé via les outils Qualcomm (QAIRT / AI Hub).
- L'envelopper dans une classe qui renvoie **les mêmes boîtes que YOLO**, pour qu'ExHSV, ByteTrack et le reste du pipeline n'y voient aucune différence.
- Garder le chemin CPU d'origine comme repli si le NPU n'est pas disponible.

Les images/s se mesurent avec **les deux caméras actives en même temps**, pas une seule.

## Étape 5 : passage au CAN

### La rampe

<p align="center"><img src="images/architecture-systeme.png" alt="Architecture système cible : Ventuno Q relié par CAN 500 kbit/s à 3 ECU de 20 voies" width="400"></p>

- Largeur : **3 m**, **60 voies** de 50 mm.
- **3 ECU STM32G0 de 20 voies** : ECU1 = voies 1–20, ECU2 = voies 21–40, ECU3 = voies 41–60.
- Chaque caméra couvre 1,5 m, soit **30 voies**. Chaque instance OWL passera de `relay_num = 4` à `relay_num = 30`.

### La correspondance voies → ECU

Les deux caméras ne s'alignent pas sur les ECU : la limite entre caméras tombe **au milieu d'ECU2**.

| Instance | Voies de rampe | ECU et canaux |
|---|---|---|
| `owl@left` (relais 0–29) | 1 – 30 | ECU1 canaux 1–20 + ECU2 canaux 1–10 |
| `owl@right` (relais 0–29) | 31 – 60 | ECU2 canaux 11–20 + ECU3 canaux 1–20 |

Cette correspondance se fait **dans le backend `can`** (ou dans le sketch du STM32H5), jamais dans OWL. OWL continue d'appeler `relay.on()` / `relay.off()` sur ses 30 relais, sans savoir qu'il y a des ECU derrière.

### Le chemin des commandes

```
OWL → VentunoRelay.on() → Bridge RPC → STM32H5 ──CAN 500 kbit/s──► ECU1 / ECU2 / ECU3 (STM32G0)
       (inchangé)          (inchangé)    (sketch : trames CAN au lieu de digitalWrite)
```

Points à vérifier avant de démarrer :
- présence d'un transceiver CAN sur la carte, sinon module externe sur le connecteur UNO ;
- format des trames attendu par les ECU (le bus est prévu à 500 kbit/s) ;
- sécurité équivalente à `MAX_ON_MS` côté ECU (coupure si plus de trame reçue).
