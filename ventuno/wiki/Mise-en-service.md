# Mise en service pas à pas

> [!TIP]
> Compte environ **2 à 3 heures** pour les parties A à D. Tu n'as besoin que d'une caméra pour commencer ; la deuxième arrive en partie E.

Ce tutoriel se fait dans l'ordre, sans sauter d'étape. À la fin de chaque partie, une case
**✅ Validation** indique ce que tu dois obtenir avant de passer à la suite.
Si une étape échoue, arrête-toi, garde la sortie de la commande et consulte la page [Dépannage](Depannage).

- **Partie A** : premier démarrage et mise à jour du Ventuno Q
- **Partie B** : test de la caméra AR0234 (sans OWL)
- **Partie C** : installation d'OWL et test des sorties D0–D3
- **Partie D** : premier essai OWL avec la caméra
- **Partie E** : essai complet avec MQTT, puis les deux caméras et le démarrage automatique

> Dans les commandes, `<nom>` est le nom donné à la carte et `<user>` l'utilisateur Linux.
> Sur l'UNO Q, l'utilisateur est `arduino` ; pour le Ventuno Q, certaines sources indiquent `ubuntu`.
> Vérifie le tien avec `whoami` (étape A3).

---

## Partie A : premier démarrage et mise à jour

### A1. Matériel nécessaire
- L'alimentation recommandée par Arduino pour le Ventuno Q : une alimentation trop faible
  provoque des redémarrages dès que la caméra USB3 et le NPU travaillent.
- Pour le premier démarrage, au choix :
  - **mode ordinateur (SBC)** : écran, clavier et souris branchés sur la carte ;
  - **par le réseau** : un PC avec Arduino App Lab installé.
- Une connexion Wi-Fi ou Ethernet avec accès à Internet (indispensable pour les mises à jour).
- Une clé USB (utile en partie E).
- **Ne branche pas encore la caméra.**

### A2. Premier démarrage
1. Branche l'écran, le clavier et la souris (ou relie la carte au PC qui a App Lab), puis l'alimentation.
2. Suis l'assistant de configuration :
   - **nom de la carte** : par exemple `ventuno` (la carte sera joignable à l'adresse `ventuno.local`) ;
   - **réseau** : Wi-Fi ou Ethernet ;
   - **mot de passe** de l'utilisateur Linux : choisis un vrai mot de passe et note-le.
     Il sert aussi pour SSH et App Lab.
3. Si App Lab propose une mise à jour de la carte au premier lancement, **accepte-la et
   laisse-la aller jusqu'au bout**, sans débrancher la carte.

### A3. Se connecter en SSH depuis le PC
Sur le PC (PowerShell, terminal Mac ou Linux) :
```bash
ssh <user>@<nom>.local
```
Si `<nom>.local` ne répond pas, utilise l'adresse IP affichée par ta box ou par `ip a` sur la carte.

Une fois connecté :
```bash
whoami
```
```bash
cat /proc/device-tree/model; echo
```
```bash
lsb_release -a; uname -r; python3 --version
```
📝 **Note les 3 résultats** : utilisateur, modèle de carte, versions d'Ubuntu et de Python.

### A4. Mettre le système à jour
```bash
sudo apt update && sudo apt full-upgrade -y
```
```bash
sudo reboot
```
Après le redémarrage (environ 1 minute), reconnecte-toi en SSH, puis vérifie le service de
communication avec le microcontrôleur :
```bash
systemctl status arduino-router --no-pager
```
```bash
ls -l /var/run/arduino-router.sock
```

### ✅ Validation A
- [ ] `ssh <user>@<nom>.local` fonctionne
- [ ] `/proc/device-tree/model` contient « Ventuno » (sinon, note le texte exact)
- [ ] `arduino-router` est `active (running)` et le fichier `/var/run/arduino-router.sock` existe
- [ ] Python ≥ 3.10

---

## Partie B : test de la caméra AR0234 (sans OWL)

### B1. Outils et droits
```bash
sudo apt install -y v4l-utils ffmpeg
```
```bash
sudo usermod -aG video,dialout $USER
```
Déconnecte-toi (`exit`) puis reconnecte-toi en SSH pour que les groupes soient pris en compte.
Ensuite :
```bash
groups
```
→ la liste doit contenir `video` et `dialout`.

### B2. Brancher la caméra
1. Branche l'AR0234 sur un **port USB 3** (souvent bleu), directement, sans hub.
2. Vérifie que la carte la reconnaît :
```bash
lsusb
```
→ une ligne Arducam (ou équivalent) doit apparaître.
```bash
sudo dmesg | tail -20
```
→ cherche `uvcvideo` et `SuperSpeed` (USB 3). Si tu vois `high-speed` à la place, la caméra
est en USB 2 : essaie un autre port ou un autre câble.

### B3. Trouver le chemin de la caméra
```bash
v4l2-ctl --list-devices
```
```bash
ls -l /dev/v4l/by-path/ /dev/v4l/by-id/
```
- La caméra apparaît sous un nom Arducam/AR0234, avec un ou deux `/dev/videoN`.
  **Le premier `/dev/videoN` de la caméra est le bon**, il correspond à `...-video-index0`.
- Les autres `/dev/video*` (sans rapport avec la caméra USB) appartiennent au processeur Qualcomm
  et ne doivent pas être utilisés.
- 📝 **Note le chemin `/dev/v4l/by-path/...-video-index0`** : c'est celui qu'OWL utilisera.
  Il correspond au port USB physique, donc la caméra doit toujours rester sur ce même port.

Pour la suite de cette partie, on le met dans une variable :
```bash
CAM=/dev/v4l/by-path/COLLER_ICI-video-index0
```

### B4. Formats disponibles
```bash
v4l2-ctl -d $CAM --list-formats-ext
```
📝 Note les résolutions disponibles en `MJPG` et en `YUYV`, et leurs fréquences d'image.
L'AR0234 propose en général 1920×1200, 1920×1080 et 1280×720.

### B5. Mesurer le débit d'images
```bash
v4l2-ctl -d $CAM --set-fmt-video=width=1920,height=1200,pixelformat=MJPG --stream-mmap --stream-count=300
```
→ la commande affiche des lignes `... fps`. 📝 Note la valeur stable (attendue : 30 à 60 img/s en USB 3).

### B6. Capturer une image
```bash
ffmpeg -f v4l2 -input_format mjpeg -video_size 1920x1200 -i $CAM -frames:v 1 ~/test_camera.jpg
```
Récupère l'image sur ton PC pour la regarder (commande à taper sur le PC) :
```bash
scp <user>@<nom>.local:~/test_camera.jpg .
```
En mode ordinateur (écran branché sur la carte), tu peux aussi voir la vidéo en direct :
```bash
ffplay -f v4l2 -input_format mjpeg -video_size 1920x1200 $CAM
```
Profites-en pour régler la mise au point de l'objectif à la hauteur de travail prévue.

### ✅ Validation B
- [ ] `lsusb` voit la caméra, et `dmesg` indique `uvcvideo` et USB 3 (SuperSpeed)
- [ ] le chemin `/dev/v4l/by-path/...-video-index0` est noté
- [ ] le débit mesuré est d'au moins 25 img/s en 1920×1200 MJPG
- [ ] `test_camera.jpg` est nette et correctement exposée

---

## Partie C : installation d'OWL et test des sorties

### C1. Paquets système
```bash
sudo apt install -y git python3-venv python3-dev mosquitto mosquitto-clients socat
```

### C2. Récupérer la version VENTUNO Q d'OWL
```bash
git clone -b ventuno-hal https://github.com/yessiman81/OpenWeedLocator ~/owl
```
```bash
cd ~/owl && git log --oneline -3
```

### C3. Environnement Python
```bash
python3 -m venv ~/.virtualenvs/owl
```
```bash
source ~/.virtualenvs/owl/bin/activate
```
```bash
pip install --upgrade pip && pip install -r non_rpi_requirements.txt
```
Cela peut prendre plusieurs minutes. Vérification :
```bash
python -c "import cv2, numpy, msgpack, gpiozero; print('OpenCV', cv2.__version__, '- numpy', numpy.__version__)"
```
> À chaque nouvelle connexion SSH, il faut réactiver l'environnement :
> `source ~/.virtualenvs/owl/bin/activate && cd ~/owl`

### C4. Test des sorties sans matériel
```bash
OWL_HAL=ventuno OWL_VENTUNO_BACKEND=mock python -m utils.ventuno_gpio
```
→ affiche `[VENTUNO-MOCK] relais 0 (D0) -> 1` etc. Cela valide le code, sans aucune sortie réelle.

### C5. Programmer le microcontrôleur (STM32H5)
Sur le Ventuno, les broches D0–D7 sont pilotées par le microcontrôleur. Il doit exécuter
le sketch [`ventuno/mcu/ventuno_owl_io/ventuno_owl_io.ino`](https://github.com/yessiman81/OpenWeedLocator/blob/ventuno-hal/ventuno/mcu/ventuno_owl_io/ventuno_owl_io.ino).

1. Ouvre **Arduino App Lab**, sur la carte en mode ordinateur ou sur le PC relié à la carte.
2. Crée une nouvelle App nommée `owl-io`.
3. Remplace le contenu du sketch de l'App par celui de `ventuno_owl_io.ino`
   (lien ci-dessus, bouton **Raw** pour copier le texte).
4. Laisse la partie Python de l'App telle qu'elle est.
5. Lance l'App (bouton Run) et attends la fin de la compilation et du transfert.
6. ⚠️ À vérifier sur ta carte : que le sketch reste actif quand l'App est arrêtée et après un
   redémarrage. Si App Lab propose une option de démarrage automatique de l'App, active-la.

Au démarrage du sketch, **la ligne du haut de la matrice LED s'allume 0,5 s** : c'est le
signe que le sketch tourne (bibliothèque `Arduino_LED_Matrix`, matrice 8×13, voir le guide
Arduino « VENTUNO Q LED Matrix Guide »). Pour régler la luminosité, modifie `MATRIX_ON` (1 à 7).

Vérification depuis le terminal SSH :
```bash
OWL_HAL=ventuno python - <<'EOF'
from utils.ventuno_gpio import _RouterClient
print("owl_ping ->", _RouterClient.get().call("owl_ping"))
EOF
```
→ doit afficher `owl_ping -> True`.

### C6. Câbler le banc de test des sorties
- Pour chaque sortie D0, D1, D2 et D3 : une LED en série avec une résistance de 330 Ω, reliée à GND.
- Branche l'oscilloscope sur D0, la masse de la sonde sur GND.

> [!WARNING]
> **Pas de relais 12 V directement sur une broche** : il faut passer par un transistor ou un
> module relais optocouplé. Les broches fournissent quelques mA en 3,3 V.

### C7. Test réel des sorties
```bash
OWL_HAL=ventuno python -m utils.ventuno_gpio
```
→ chenillard D0→D3 (3 tours), puis 10 impulsions de 150 ms sur D0.
Sur la matrice LED, la LED n° 1 de la ligne du haut s'allume avec D0, la n° 2 avec D1, etc.
(D4–D7 → LED n° 5 à 8). On peut donc faire ce test sans câbler de LEDs.
À l'oscilloscope : des impulsions d'environ 150 ms, avec un début régulier (gigue inférieure à 5 ms).

Test de sécurité : pendant une impulsion, tape `Ctrl+C` → toutes les sorties doivent s'éteindre.
Sinon, le microcontrôleur les coupe tout seul au bout de 5 s.

### ✅ Validation C
- [ ] `pip install` s'est terminé sans erreur
- [ ] `owl_ping -> True`
- [ ] chenillard visible sur les 4 LEDs, et sur les 4 premières LEDs du haut de la matrice
- [ ] impulsions d'environ 150 ms à l'oscilloscope

---

## Partie D : premier essai OWL avec une caméra

Pour ce premier essai, on désactive volontairement MQTT et le dashboard. La détection démarre
alors directement (`detection_enable = True` dans `GENERAL_CONFIG.ini`), sans clé USB à prévoir.

### D1. Renseigner la caméra gauche
```bash
nano ventuno/instances/left.env
```
Remplace la ligne `OWL_CAMERA_DEVICE=...A_REMPLACER...` par le chemin noté en B3, puis enregistre
(`Ctrl+O`, `Entrée`, `Ctrl+X`).

### D2. Générer les configs avec la résolution de l'AR0234
```bash
python ventuno/make_camera_configs.py --width 1920 --height 1200 --log-fps
```
(Si B5 a montré un débit trop faible en 1920×1200, prends `--width 1280 --height 720`.
L'option `--log-fps` fait afficher les images/s par OWL.)

### D3. Contrôle avant démarrage
```bash
set -a; . ventuno/instances/left.env; set +a; unset OWL_CONTROLLER_INI
```
```bash
python ventuno/preflight.py --pulse
```
→ il doit afficher `Résultat : 0 échec(s)`. Des `[WARN]` sont acceptables (lis-les quand même).
L'option `--pulse` allume brièvement chaque sortie D0–D3.

### D4. Lancer OWL
```bash
python owl.py --config $OWL_CONFIG
```
En mode ordinateur, ajoute `--show-display` pour voir l'image et les détections à l'écran.
(Sans MQTT, le flux vidéo web n'est pas lancé : il arrive en partie E.)

### D5. Test de détection
- Pose la caméra au-dessus d'un sol brun ou gris, puis passe une feuille verte ou une plante sous l'objectif.
- L'image est découpée en 4 bandes verticales : à gauche → **D0**, puis D1, D2, et à droite → **D3**.
- La LED de la bande correspondante doit s'allumer environ 0,15 s.
- `Ctrl+C` arrête OWL proprement, et toutes les sorties s'éteignent.

### ✅ Validation D
- [ ] OWL démarre sans `ERROR` ni `CRITICAL`
- [ ] la bonne LED s'allume selon la position de la plante
- [ ] 📝 note les images/s affichées par OWL dans le terminal (ligne `Approximate FPS`)

---

## Partie E : essai complet (MQTT, deux caméras, démarrage automatique)

### E1. Stockage des images (obligatoire dès que MQTT est activé)
Sinon, OWL attend indéfiniment une clé USB. Branche une clé USB, puis :
```bash
lsblk -f
```
Repère la partition de la clé (par exemple `sda1`), puis :
```bash
sudo mkdir -p /media/$USER/OWL && sudo mount -o uid=$USER,gid=$USER /dev/sda1 /media/$USER/OWL
```
(Si la clé est formatée en ext4, enlève `-o uid=...,gid=...` et fais
`sudo chown $USER: /media/$USER/OWL` après le montage.)

### E2. Configs avec MQTT
```bash
python ventuno/make_camera_configs.py --width 1920 --height 1200
```
```bash
sudo systemctl enable --now mosquitto
```

### E3. Contrôle puis lancement de la caméra gauche
```bash
python ventuno/preflight.py --env ventuno/instances/left.env --pulse
```
```bash
set -a; . ventuno/instances/left.env; set +a; python owl.py --config $OWL_CONFIG
```
Flux vidéo depuis le navigateur du PC : `http://<nom>.local:8001/stream.mjpg`

Dans un **second terminal SSH**, active la détection (c'est ce que fera le dashboard) :
```bash
mosquitto_pub -t owl/owl-left/commands -m '{"action":"set_detection_enable","value":true}'
```
Et pour suivre l'état publié par OWL :
```bash
mosquitto_sub -t 'owl/#' -v
```

### E4. Deuxième caméra (quand tu l'auras)
1. Branche-la sur un **autre port USB 3**, puis refais B3 à B6 pour elle.
2. Renseigne son chemin dans `ventuno/instances/right.env`.
3. Câble 4 LEDs supplémentaires sur D4–D7, et mets à jour le sketch `owl-io` dans App Lab
   (il gère déjà D0–D7).
4. Contrôle croisé des deux instances :
```bash
python ventuno/preflight.py --env ventuno/instances/left.env --env ventuno/instances/right.env --pulse
```

### E5. Démarrage automatique
```bash
sed -e "s#/home/owl#$HOME#g" -e "s#^User=owl#User=$USER#" ventuno/systemd/owl@.service | sudo tee /etc/systemd/system/owl@.service
```
```bash
sudo systemctl daemon-reload && sudo systemctl enable --now owl@left
```
```bash
journalctl -u owl@left -f
```
(Ajoute `owl@right` quand la deuxième caméra est en place.) Si le contrôle préalable échoue,
le service ne démarre pas : la raison est affichée dans `journalctl`.

---

## Dépannage rapide
La liste complète est sur la page [Dépannage](Depannage).

| Symptôme | Cause probable | Action |
|---|---|---|
| `Unable to read from video source` | mauvais `/dev/video*` ou caméra débranchée | refaire B3, utiliser le chemin `by-path` |
| 5 à 10 img/s seulement | caméra en USB 2, ou format YUYV | autre port ou câble (B2) ; résolution 1280×720 |
| `owl_ping` échoue | sketch non chargé, ou `arduino-router` arrêté | refaire C5 ; `systemctl status arduino-router` |
| `Permission denied` sur le socket | droits sur le socket | `ls -l /var/run/arduino-router.sock`, ajouter `<user>` au groupe indiqué |
| OWL semble figé au démarrage | MQTT activé et aucune clé USB montée | E1, ou faire l'essai D (sans MQTT) |
| Aucune LED ne s'allume avec MQTT | détection désactivée (normal au démarrage) | `mosquitto_pub ... set_detection_enable` (E3) |

## Signaler un problème
Ouvre une [issue](https://github.com/yessiman81/OpenWeedLocator/issues) en joignant :
- les sorties de A3, B3, B4 et B5 ;
- la sortie complète de `python ventuno/preflight.py ...` ;
- les 50 dernières lignes d'OWL : `tail -50 logs/owl.jsonl`.

---
**Étape suivante :** une fois tout validé, règle finement tes deux instances avec la page [Configuration](Configuration).
