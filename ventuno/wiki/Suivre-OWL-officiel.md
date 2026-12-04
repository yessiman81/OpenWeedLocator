# Suivre OWL officiel

Cette adaptation est construite pour rester **à jour avec OpenWeedLocator officiel** sans effort : elle ne touche qu'environ 25 lignes dans 3 fichiers d'OWL, toutes marquées `# VENTUNO HAL`.

## Les branches du dépôt

| Branche | Contenu |
|---|---|
| `main` | Copie exacte d'OWL officiel ([geezacoleman/OpenWeedLocator](https://github.com/geezacoleman/OpenWeedLocator)) |
| `ventuno-hal` | `main` + les commits VENTUNO Q. **C'est la branche à utiliser.** |
| `backup/...` | Sauvegardes avant une opération risquée (rebase…) |

## Intégrer une nouvelle version d'OWL (mainteneurs)

```bash
cd ~/owl
git remote add upstream https://github.com/geezacoleman/OpenWeedLocator   # une seule fois

# 1. Mettre main à jour avec OWL officiel
git checkout main
git fetch upstream
git merge --ff-only upstream/main
git push origin main

# 2. Sauvegarder, puis rejouer les commits VENTUNO Q par-dessus
git branch backup/ventuno-hal-$(date +%Y%m%d) ventuno-hal
git checkout ventuno-hal
git rebase main
```

### En cas de conflit

Les conflits ne peuvent concerner que les blocs `# VENTUNO HAL` de `owl.py` et `utils/output_manager.py`. Pour chacun :

1. garder **la nouvelle version d'OWL** ;
2. y remettre le bloc `# VENTUNO HAL` au même endroit logique (création des relais, ouverture de la caméra, port du flux, lecture de `CONTROLLER.ini`) ;
3. `git add <fichier>` puis `git rebase --continue`.

### Vérifier puis publier

```bash
python -m py_compile owl.py utils/output_manager.py utils/ventuno_gpio.py
OWL_HAL=ventuno OWL_VENTUNO_BACKEND=mock python -m utils.ventuno_gpio
python ventuno/preflight.py --env ventuno/instances/left.env
git push --force-with-lease origin ventuno-hal
```

## Mettre à jour une carte déjà installée (utilisateurs)

```bash
cd ~/owl && source ~/.virtualenvs/owl/bin/activate
sudo systemctl stop owl@left owl@right
git fetch origin && git reset --hard origin/ventuno-hal
pip install -r non_rpi_requirements.txt
python ventuno/make_camera_configs.py --width 1920 --height 1200
python ventuno/preflight.py --env ventuno/instances/left.env --env ventuno/instances/right.env
sudo systemctl start owl@left owl@right
```

> [!CAUTION]
> `git reset --hard` efface les modifications locales des fichiers suivis. Avant de mettre à jour, sauvegarde tes fichiers `ventuno/instances/*.env` (ils contiennent les chemins de tes caméras) et tes réglages de `GENERAL_CONFIG.ini`, puis remets-les en place.

## Modifier ce wiki

Les pages sont dans [`ventuno/wiki/`](https://github.com/yessiman81/OpenWeedLocator/tree/ventuno-hal/ventuno/wiki) sur la branche `ventuno-hal`. À chaque push qui les modifie, le workflow `Ventuno - publier le wiki` les copie dans le wiki. **Ne modifie pas les pages directement dans l'interface du wiki** : elles seraient écrasées au prochain push.

## Règles pour contribuer

- **Ne pas modifier le pipeline d'OWL** (détection, tracking, dashboard, MQTT, GPS).
- Tout ce qui est propre au VENTUNO Q va dans `utils/ventuno_gpio.py` ou dans `ventuno/`.
- Si une modification d'un fichier d'OWL est inévitable : la plus courte possible, entourée de `# VENTUNO HAL`, et sans effet quand on n'est pas sur VENTUNO Q.
- Une correction utile à tous les OWL (pas seulement au VENTUNO Q) mérite d'être proposée au projet officiel.
