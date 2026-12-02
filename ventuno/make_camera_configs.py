#!/usr/bin/env python3
"""
make_camera_configs.py - Génère, pour chaque caméra (left / right) :
    config/ventuno_<side>.ini             <- config/GENERAL_CONFIG.ini  (inchangé)
    config/ventuno_<side>_controller.ini  <- config/CONTROLLER.ini, sinon CONTROLLER_TEMPLATE.ini
Le fichier contrôleur porte MQTT / réseau / GPS : chaque instance y reçoit son
device_id (owl-left / owl-right) et le mode 'networked' (topics owl/<device_id>/...),
sinon les deux instances partageraient les mêmes topics MQTT.

Seules quelques clés sont remplacées ; commentaires et autres réglages sont
conservés, donc une mise à jour officielle de GENERAL_CONFIG.ini se propage en
relançant ce script.

    python ventuno/make_camera_configs.py                     # valeurs par défaut
    python ventuno/make_camera_configs.py --width 1920 --height 1200 --save-dir /media/owl/DATA
"""
import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "config" / "GENERAL_CONFIG.ini"
CTRL = ROOT / "config" / "CONTROLLER.ini"
CTRL_TEMPLATE = ROOT / "config" / "CONTROLLER_TEMPLATE.ini"


def override(text: str, section: str, key: str, value, src=SRC) -> str:
    """Remplace 'key = ...' dans [section] (ajoute la clé si absente)."""
    pattern = re.compile(rf"(^\[{re.escape(section)}\][^\[]*?^){re.escape(key)}\s*=.*?$", re.M | re.S)
    if pattern.search(text):
        return pattern.sub(lambda m: f"{m.group(1)}{key} = {value}", text, count=1)
    sec = re.compile(rf"^\[{re.escape(section)}\]\s*$", re.M)
    if not sec.search(text):
        raise SystemExit(f"Section [{section}] absente de {src}")
    return sec.sub(lambda m: f"{m.group(0)}\n{key} = {value}", text, count=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--width", type=int, help="resolution_width (ex. 1920 pour AR0234)")
    ap.add_argument("--height", type=int, help="resolution_height (ex. 1200 pour AR0234)")
    ap.add_argument("--save-dir", help="save_directory absolu (point de montage)")
    ap.add_argument("--log-fps", action="store_true", help="affiche les images/s dans le terminal (log_fps = True)")
    ap.add_argument("--broker", default="localhost", help="broker_ip MQTT (défaut localhost)")
    args = ap.parse_args()

    base = SRC.read_text()
    ctrl_src = CTRL if CTRL.exists() else CTRL_TEMPLATE
    ctrl_base = ctrl_src.read_text()
    for side in ("left", "right"):
        c = ctrl_base
        c = override(c, "MQTT", "device_id", f"owl-{side}", ctrl_src)
        c = override(c, "MQTT", "broker_ip", args.broker, ctrl_src)
        c = override(c, "Network", "mode", "networked", ctrl_src)
        c = override(c, "Network", "controller_ip", args.broker, ctrl_src)
        out = ROOT / "config" / f"ventuno_{side}_controller.ini"
        out.write_text(f"# GÉNÉRÉ par ventuno/make_camera_configs.py depuis {ctrl_src.name} - caméra {side}.\n" + c)
        print(f"écrit : {out.relative_to(ROOT)}")

        t = base
        t = override(t, "DataCollection", "camera_name", side)
        if args.width:
            t = override(t, "Camera", "resolution_width", args.width)
        if args.height:
            t = override(t, "Camera", "resolution_height", args.height)
        if args.log_fps:
            t = override(t, "DataCollection", "log_fps", "True")
        if args.save_dir:
            t = override(t, "DataCollection", "save_directory", args.save_dir)
        header = (f"# GÉNÉRÉ par ventuno/make_camera_configs.py depuis GENERAL_CONFIG.ini - caméra {side}.\n"
                  f"# Ne pas éditer : modifier GENERAL_CONFIG.ini ou les options du script, puis relancer.\n")
        out = ROOT / "config" / f"ventuno_{side}.ini"
        out.write_text(header + t)
        print(f"écrit : {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
