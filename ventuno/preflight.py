#!/usr/bin/env python3
"""
preflight.py - Contrôles avant démarrage d'OWL sur Ventuno Q (1 ou 2 caméras).

Usage (depuis la racine OWL, dans le venv owl) :
    python ventuno/preflight.py --env ventuno/instances/left.env
    python ventuno/preflight.py --env ventuno/instances/left.env --env ventuno/instances/right.env   # contrôle croisé
    python ventuno/preflight.py --env ventuno/instances/left.env --pulse                        # + impulsion sur chaque sortie

Code retour : 0 = OK (avertissements possibles), 1 = au moins un échec bloquant.
Utilisé aussi par systemd (ExecStartPre) pour empêcher un démarrage voué à l'échec.
"""
from __future__ import annotations

import argparse
import configparser
import glob
import importlib
import os
import shutil
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

GREEN, ORANGE, RED, BOLD, NC = "\033[32m", "\033[33m", "\033[31m", "\033[1m", "\033[0m"
if not sys.stdout.isatty():
    GREEN = ORANGE = RED = BOLD = NC = ""


class Report:
    def __init__(self):
        self.fails = 0
        self.warns = 0

    def ok(self, msg):
        print(f"  {GREEN}[OK]  {NC} {msg}")

    def warn(self, msg, fix=None):
        self.warns += 1
        print(f"  {ORANGE}[WARN]{NC} {msg}" + (f"\n         -> {fix}" if fix else ""))

    def fail(self, msg, fix=None):
        self.fails += 1
        print(f"  {RED}[FAIL]{NC} {msg}" + (f"\n         -> {fix}" if fix else ""))

    def section(self, title):
        print(f"\n{BOLD}{title}{NC}")


def load_env_file(path: str) -> dict:
    env = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


# ---------------------------------------------------------------------------
def check_python(r: Report):
    r.section("Python / dépendances")
    if sys.version_info < (3, 10):
        r.fail(f"Python {sys.version.split()[0]} : OWL v3 demande >= 3.10")
    else:
        r.ok(f"Python {sys.version.split()[0]} ({sys.executable})")
    if not os.environ.get("VIRTUAL_ENV"):
        r.warn("Aucun virtualenv actif", "source ~/.virtualenvs/owl/bin/activate")
    mods = {
        "cv2": "opencv-contrib-python", "numpy": "numpy", "gpiozero": "gpiozero",
        "serial": "pyserial", "paho.mqtt.client": "paho-mqtt", "flask": "flask",
        "psutil": "psutil", "piexif": "piexif", "blessed": "blessed", "PIL": "Pillow",
        "msgpack": "msgpack",
    }
    for mod, pkg in mods.items():
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", "")
            r.ok(f"{mod} {ver}".strip())
        except Exception as e:
            r.fail(f"import {mod} impossible : {e}", f"pip install {pkg}  (ou pip install -r non_rpi_requirements.txt)")


def check_config(r: Report, cfg_path: Path, env: dict):
    r.section(f"Configuration : {cfg_path.relative_to(ROOT) if cfg_path.is_relative_to(ROOT) else cfg_path}")
    if not cfg_path.exists():
        r.fail("fichier introuvable", "python ventuno/make_camera_configs.py")
        return None
    try:
        from utils.config_manager import ConfigValidator
        cfg = ConfigValidator.load_and_validate_config(cfg_path)
        r.ok("validation ConfigValidator OK")
    except Exception as e:
        r.fail(f"validation échouée : {e}")
        cfg = configparser.ConfigParser()
        cfg.read(cfg_path)
    # Comme owl.py : le fichier contrôleur (MQTT / réseau / GPS) est lu en dernier et prime.
    ctrl_rel = env.get("OWL_CONTROLLER_INI", "config/CONTROLLER.ini")
    if (ROOT / ctrl_rel).exists():
        cfg.read(ROOT / ctrl_rel)
        r.ok(f"fichier contrôleur : {ctrl_rel} (mode {cfg.get('Network', 'mode', fallback='?')})")
    elif "OWL_CONTROLLER_INI" in env:
        r.fail(f"OWL_CONTROLLER_INI = {ctrl_rel} introuvable", "python ventuno/make_camera_configs.py")
    else:
        r.warn(f"{ctrl_rel} absent : MQTT/dashboard et GPS désactivés")
    relay_num = cfg.getint("System", "relay_num", fallback=0)
    relays = len(cfg["Relays"]) if cfg.has_section("Relays") else 0
    if relay_num > relays:
        r.fail(f"relay_num = {relay_num} mais seulement {relays} entrées dans [Relays]")
    else:
        r.ok(f"relay_num = {relay_num}, [Relays] = {relays} entrées")
    algo = cfg.get("System", "algorithm", fallback="?")
    r.ok(f"algorithm = {algo}")
    if algo.startswith("gog"):
        try:
            importlib.import_module("ultralytics")
            r.ok("ultralytics installé")
        except ImportError:
            r.fail("algorithm GoG mais ultralytics absent", "pip install -r requirements-gog.txt")
        model_path = ROOT / cfg.get("GreenOnGreen", "model_path", fallback="models")
        found = list(model_path.glob("*.pt")) + list(model_path.glob("*_ncnn_model")) + list(model_path.glob("*.param"))
        (r.ok if found else r.fail)(f"modèle(s) dans {model_path} : {len(found)}")
    if cfg.get("Controller", "controller_type", fallback="none") != "none":
        r.fail("controller_type != none : les boutons gpiozero (Pi) ne sont pas supportés sur Ventuno",
               "mettre controller_type = none (pilotage par le dashboard)")
    return cfg


def check_storage(r: Report, cfg):
    r.section("Stockage des images")
    mqtt = cfg.getboolean("MQTT", "enable", fallback=False)
    sample = cfg.getboolean("DataCollection", "image_sample_enable", fallback=False)
    if not (mqtt or sample):
        r.ok("MQTT et enregistrement désactivés : aucun support USB requis")
        return
    save_dir = cfg.get("DataCollection", "save_directory", fallback="owl_data")
    if os.path.isabs(save_dir) and os.path.ismount(save_dir) and os.access(save_dir, os.W_OK):
        r.ok(f"save_directory = {save_dir} (point de montage inscriptible)")
        return
    drives = [d for d in glob.glob("/media/*/*") if os.path.ismount(d) and os.access(d, os.W_OK)]
    if drives:
        r.ok(f"support USB inscriptible trouvé : {drives[0]}")
        free = shutil.disk_usage(drives[0]).free / 1e9
        (r.ok if free > 2 else r.warn)(f"espace libre : {free:.1f} Go")
        return
    r.fail(f"save_directory = '{save_dir}' n'est pas un point de montage et aucune clé USB sous /media/<user>/",
           "OWL resterait BLOQUÉ au démarrage (attente USB infinie). Brancher/monter une clé USB, "
           "ou mettre save_directory = <point de montage absolu> dans le .ini de la caméra, "
           "ou [MQTT] enable = False pour un essai")


def check_hal(r: Report, env: dict, relay_num: int, pulse: bool):
    r.section("Couche matérielle Ventuno (relais)")
    os.environ.update(env)
    from utils import ventuno_gpio as vg
    if not vg.is_ventuno():
        r.fail("Ventuno non détecté : OWL utiliserait gpiozero/lgpio (Pi) et planterait",
               "ajouter OWL_HAL=ventuno dans le fichier .env")
        return
    r.ok("HAL Ventuno active")
    backend = os.environ.get("OWL_VENTUNO_BACKEND", "bridge")
    pins = [p.strip() for p in os.environ.get("OWL_VENTUNO_PINS", ",".join(vg.DEFAULT_PINS)).split(",") if p.strip()]
    if len(pins) < relay_num:
        r.fail(f"{len(pins)} broches ({','.join(pins)}) pour relay_num = {relay_num}", "compléter OWL_VENTUNO_PINS")
    else:
        r.ok(f"backend = {backend}, broches = {','.join(pins[:relay_num])}")
    if backend == "bridge":
        sock = os.environ.get("OWL_VENTUNO_SOCKET", vg.DEFAULT_SOCKET)
        if not os.path.exists(sock):
            r.fail(f"socket arduino-router absent : {sock}",
                   "vérifier le service : systemctl status arduino-router (ou le chemin OWL_VENTUNO_SOCKET)")
            return
        if not os.access(sock, os.R_OK | os.W_OK):
            r.fail(f"pas de droits sur {sock}", "ajouter l'utilisateur au groupe propriétaire du socket (ls -l)")
            return
        try:
            client = vg._RouterClient.get()
            if client.call(vg.RPC_PING) is not True:
                raise RuntimeError("réponse inattendue")
            r.ok("MCU joignable : owl_ping OK (sketch ventuno_owl_io chargé)")
        except Exception as e:
            r.fail(f"owl_ping échoue : {e}", "flasher ventuno/mcu/ventuno_owl_io sur le STM32H5")
            return
    if pulse:
        try:
            for i in range(relay_num):
                out = vg.VentunoRelay(i)
                t0 = time.perf_counter()
                out.on()
                lat = (time.perf_counter() - t0) * 1000
                time.sleep(0.2)
                out.off()
                (r.ok if lat < 10 else r.warn)(f"relais {i} -> {out.pin} : impulsion 200 ms, latence commande {lat:.1f} ms")
        except Exception as e:
            r.fail(f"impulsion impossible : {e}")


def _v4l_info(dev: str):
    name = Path(dev).name
    sys_dir = Path("/sys/class/video4linux") / name
    label = (sys_dir / "name").read_text().strip() if (sys_dir / "name").exists() else "?"
    try:
        driver = os.path.basename(os.readlink(sys_dir / "device" / "driver"))
    except OSError:
        driver = "?"
    return label, driver


def check_camera(r: Report, env: dict, cfg):
    r.section("Caméra")
    dev = env.get("OWL_CAMERA_DEVICE", "").strip()
    if not dev:
        r.fail("OWL_CAMERA_DEVICE non défini : OWL ouvrirait /dev/video0, qui sur Qualcomm est souvent un "
               "nœud interne (camss/venus), pas l'AR0234",
               "ls -l /dev/v4l/by-id/  puis OWL_CAMERA_DEVICE=/dev/v4l/by-id/usb-...-video-index0")
        return None
    # Même règle que owl.py : numéro -> /dev/videoN, chemin existant -> résolu, sinon (URL) tel quel.
    if dev.isdigit():
        real = f"/dev/video{dev}"
    elif "://" in dev:
        real = dev
    else:
        real = os.path.realpath(dev)
    if "://" not in real and not os.path.exists(real):
        r.fail(f"{dev} introuvable (caméra débranchée ?)", "ls -l /dev/v4l/by-id/ ; v4l2-ctl --list-devices")
        return None
    if real.startswith("/dev/video"):
        label, driver = _v4l_info(real)
        msg = f"{dev} -> {real} : '{label}', pilote {driver}"
        (r.ok if driver in ("uvcvideo", "?") else r.fail)(
            msg, None if driver in ("uvcvideo", "?") else "ce n'est pas une caméra USB UVC")
        if dev.isdigit() or not dev.startswith("/dev/v4l/by-"):
            r.warn("chemin non stable : l'ordre /dev/videoN peut changer au redémarrage",
                   "utiliser /dev/v4l/by-id/... ou /dev/v4l/by-path/... (deux AR0234 identiques -> by-path)")
    else:
        r.warn(f"{real} n'est pas un périphérique V4L2 (fichier vidéo de test ?)")
    try:
        import cv2
        w = cfg.getint("Camera", "resolution_width", fallback=640)
        h = cfg.getint("Camera", "resolution_height", fallback=480)
        cap = cv2.VideoCapture(real)
        if not cap.isOpened():
            r.fail(f"OpenCV ne peut pas ouvrir {real} (occupé par une autre instance ?)", "fuser -v " + real)
            return real
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
        ok, frame = False, None
        t0 = time.time()
        for _ in range(10):
            ok, frame = cap.read()
        fps = 10 / max(time.time() - t0, 1e-3)
        aw, ah = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        if not ok or frame is None:
            r.fail(f"aucune image lue sur {real}")
            return real
        r.ok(f"image lue : {frame.shape[1]}x{frame.shape[0]}, ~{fps:.0f} img/s")
        if (aw, ah) != (w, h):
            r.warn(f"résolution demandée {w}x{h} (valeur IMX296 Pi), obtenue {aw}x{ah}",
                   "AR0234 : 1920x1200 / 1920x1080 / 1280x720 - régler resolution_* dans le .ini de la caméra")
    except Exception as e:
        r.fail(f"test OpenCV impossible : {e}")
    return real


def check_network(r: Report, env: dict, cfg):
    r.section("Réseau (MQTT, flux vidéo)")
    port = int(env.get("OWL_STREAM_PORT", 8001))
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("0.0.0.0", port))
        r.ok(f"port flux MJPEG {port} libre")
    except OSError:
        r.warn(f"port {port} déjà utilisé : flux vidéo désactivé pour cette instance (non bloquant)",
               "OWL_STREAM_PORT différent par caméra (8001 / 8002), ou une instance déjà lancée")
    finally:
        s.close()
    if cfg.getboolean("MQTT", "enable", fallback=False):
        host = cfg.get("MQTT", "broker_ip", fallback="localhost")
        bport = cfg.getint("MQTT", "broker_port", fallback=1883)
        try:
            socket.create_connection((host, bport), timeout=2).close()
            r.ok(f"broker MQTT joignable {host}:{bport}")
        except OSError:
            r.warn(f"broker MQTT injoignable {host}:{bport} : dashboard désactivé (non bloquant)",
                   "sudo apt install mosquitto && sudo systemctl enable --now mosquitto")
        did = cfg.get("MQTT", "device_id", fallback="auto")
        mode = cfg.get("Network", "mode", fallback="standalone")
        r.ok(f"mode réseau = {mode}")
        r.ok(f"device_id = {did}" + (f" (-> {socket.gethostname()})" if did == "auto" else ""))
    else:
        r.ok("MQTT désactivé")
    gps = cfg.get("GPS", "source", fallback="none").lower()
    if gps == "serial":
        port = cfg.get("GPS", "port", fallback="/dev/ttyUSB1")
        if os.path.exists(port):
            r.ok(f"GPS série : {port}" + ("" if os.access(port, os.R_OK) else " (PAS de droit de lecture : groupe dialout)"))
        else:
            r.fail(f"GPS série : {port} introuvable", "ls -l /dev/serial/by-id/ et corriger [GPS] port")
    else:
        r.ok(f"GPS source = {gps}")


def check_system(r: Report):
    r.section("Système")
    logs = ROOT / "logs"
    try:
        logs.mkdir(exist_ok=True)
        (r.ok if os.access(logs, os.W_OK) else r.fail)(f"dossier logs inscriptible : {logs}")
    except OSError as e:
        r.fail(f"dossier logs : {e}")
    free = shutil.disk_usage(ROOT).free / 1e9
    (r.ok if free > 1 else r.warn)(f"espace disque libre : {free:.1f} Go")
    try:
        model = Path("/proc/device-tree/model").read_text().strip("\x00\n")
        r.ok(f"carte : {model}")
    except OSError:
        r.warn("modèle de carte inconnu (/proc/device-tree/model absent)")


def cross_check(r: Report, instances: list[dict]):
    r.section("Contrôle croisé des instances (2 caméras)")
    def dup(key, label, default=None):
        vals = [i.get(key, default) for i in instances]
        if len(set(vals)) < len(vals):
            r.fail(f"{label} identique entre instances : {vals}")
        else:
            r.ok(f"{label} distincts : {vals}")
    dup("camera", "caméras")
    dup("OWL_STREAM_PORT", "ports flux", "8001")
    dup("device_id", "MQTT device_id")
    pins = [set(i.get("OWL_VENTUNO_PINS", "D0,D1,D2,D3").split(",")[: i["relay_num"]]) for i in instances]
    shared = set.intersection(*pins) if len(pins) > 1 else set()
    if shared and all(i.get("OWL_VENTUNO_BACKEND", "bridge") != "mock" for i in instances):
        r.fail(f"broches partagées entre caméras : {sorted(shared)}", "gauche D0-D3, droite D4-D7")
    else:
        r.ok("aucune broche partagée")
    if any(i.get("device_id") == "auto" for i in instances):
        r.fail("device_id = auto avec 2 instances : même identifiant MQTT -> déconnexions en boucle",
               "python ventuno/make_camera_configs.py (device_id owl-left / owl-right)")
    if any(i["mqtt"] and i["mode"] != "networked" for i in instances):
        r.fail("MQTT en mode standalone avec 2 instances : topics owl/state partagés, commandes mélangées",
               "mode = networked (make_camera_configs.py) + dashboard controller/networked")
    serial_gps = [i.get("gps_port") for i in instances if i.get("gps") == "serial"]
    if len(serial_gps) > 1 and len(set(serial_gps)) == 1:
        r.fail(f"les 2 instances lisent le même GPS série {serial_gps[0]} : trames NMEA partagées/corrompues",
               "un seul lecteur : relayer le GPS vers le contrôleur networked (port NMEA TCP 8500)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", action="append", help="fichier .env d'une instance (répéter pour 2 caméras)")
    ap.add_argument("--pulse", action="store_true", help="impulsion de 200 ms sur chaque sortie")
    ap.add_argument("--skip-camera", action="store_true", help="ne pas ouvrir la caméra (instance déjà lancée)")
    args = ap.parse_args()
    os.chdir(ROOT)

    r = Report()
    check_system(r)
    check_python(r)
    instances = []
    for env_path in args.env or [None]:
        env = load_env_file(env_path) if env_path else {k: v for k, v in os.environ.items() if k.startswith("OWL_")}
        cfg_rel = env.get("OWL_CONFIG", "config/GENERAL_CONFIG.ini")
        print(f"\n{BOLD}========== Instance : {env_path or 'environnement courant'} ({cfg_rel}) =========={NC}")
        cfg = check_config(r, ROOT / cfg_rel, env)
        if cfg is None:
            continue
        relay_num = cfg.getint("System", "relay_num", fallback=4)
        check_storage(r, cfg)
        check_hal(r, env, relay_num, args.pulse)
        cam = None if args.skip_camera else check_camera(r, env, cfg)
        check_network(r, env, cfg)
        instances.append({**env, "camera": cam or env.get("OWL_CAMERA_DEVICE"), "relay_num": relay_num,
                          "device_id": cfg.get("MQTT", "device_id", fallback="auto"),
                          "mqtt": cfg.getboolean("MQTT", "enable", fallback=False),
                          "mode": cfg.get("Network", "mode", fallback="standalone"),
                          "gps": cfg.get("GPS", "source", fallback="none").lower(),
                          "gps_port": cfg.get("GPS", "port", fallback="")})
    if len(instances) > 1:
        cross_check(r, instances)

    print(f"\n{BOLD}Résultat : {r.fails} échec(s), {r.warns} avertissement(s){NC}")
    if r.fails:
        print(f"{RED}OWL ne doit pas être démarré tant que les [FAIL] ne sont pas corrigés.{NC}")
    sys.exit(1 if r.fails else 0)


if __name__ == "__main__":
    main()
