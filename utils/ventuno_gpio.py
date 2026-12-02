"""
ventuno_gpio.py - Couche matérielle (HAL) Ventuno Q pour OpenWeedLocator.

But : remplacer gpiozero.OutputDevice (Raspberry Pi) par des sorties Ventuno Q
SANS modifier owl.py, GENERAL_CONFIG.ini, le dashboard, MQTT, GPS, YOLO, ExHSV,
ByteTrack. Seul utils/output_manager.py importe ce module.

Contrat respecté (identique à gpiozero.OutputDevice / TestRelay d'OWL) :
    relay.on()     relay.off()     relay.close()

Mapping par défaut (indépendant de [Relays] dans GENERAL_CONFIG.ini) :
    relais 0 -> D0, relais 1 -> D1, relais 2 -> D2, relais 3 -> D3
Les numéros BOARD de [Relays] (13/15/16/18) sont conservés dans l'INI (ils
restent validés par ConfigValidator) mais ne sont pas utilisés sur Ventuno :
c'est l'INDEX du relais (clé de [Relays]) qui choisit la broche Dn.

Backends (variable d'environnement OWL_VENTUNO_BACKEND) :
    bridge : D0..D3 sont des broches du MCU STM32H5 -> appel RPC via
             arduino-router (msgpack-RPC sur socket UNIX). Nécessite le sketch
             ventuno_owl_io.ino sur le MCU. (défaut)
    gpiod  : lignes GPIO Linux du MPU (header 40 broches) via libgpiod v2.
             Mapping obligatoire : OWL_VENTUNO_GPIOD="gpiochip4:12,gpiochip4:13,..."
    mock   : aucune E/S, affiche ON/OFF (développement sur PC).

Autres variables :
    OWL_HAL=ventuno              force l'activation (sinon détection device-tree)
    OWL_VENTUNO_PINS=D0,D1,D2,D3 broches MCU par index de relais
    OWL_VENTUNO_SOCKET=/var/run/arduino-router.sock
    OWL_VENTUNO_ACTIVE_LOW=0     1 = logique inversée (cartes relais actives bas)

Évolution prévue : un backend "can" implémentera la même interface on()/off()
-> aucune modification d'OWL. Rampe de 3 m, 60 voies de 50 mm, 3 ECU de 20 voies :
    ECU1 voies 1-20, ECU2 voies 21-40, ECU3 voies 41-60.
Les 2 caméras (1,5 m = 30 voies chacune) ne s'alignent pas sur les ECU :
la caméra gauche pilote ECU1 + voies 21-30 d'ECU2, la droite voies 31-40
d'ECU2 + ECU3. La correspondance voie -> (ECU, canal) doit donc se faire dans
ce backend, pas dans OWL.
"""

from __future__ import annotations

import itertools
import logging
import os
import socket
import threading

logger = logging.getLogger(__name__)

DEFAULT_PINS = ["D0", "D1", "D2", "D3"]
DEFAULT_SOCKET = "/var/run/arduino-router.sock"
RPC_METHOD = "owl_set"          # doit correspondre à Bridge.provide() du sketch
RPC_ALL_OFF = "owl_all_off"
RPC_PING = "owl_ping"


# --------------------------------------------------------------------------
# Détection de plate-forme
# --------------------------------------------------------------------------
def is_ventuno() -> bool:
    """True si OWL tourne sur Ventuno Q (ou si OWL_HAL=ventuno est forcé)."""
    hal = os.environ.get("OWL_HAL", "").strip().lower()
    if hal:
        return hal == "ventuno"
    try:
        with open("/proc/device-tree/model", "r") as f:
            model = f.read().lower()
        return "ventuno" in model
    except OSError:
        return False


def _env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(int(default))).strip().lower() in ("1", "true", "yes", "on")


def _pin_for_relay(relay_index: int) -> str:
    pins = [p.strip() for p in os.environ.get("OWL_VENTUNO_PINS", ",".join(DEFAULT_PINS)).split(",") if p.strip()]
    if relay_index >= len(pins):
        raise ValueError(
            f"Relais {relay_index} sans broche Ventuno : OWL_VENTUNO_PINS={pins} "
            f"(relay_num/[Relays] demande plus de sorties que mappées)")
    return pins[relay_index]


def _pin_number(pin: str) -> int:
    """'D3' -> 3 (numérotation Arduino côté MCU)."""
    p = pin.upper()
    return int(p[1:]) if p.startswith("D") else int(p)


# --------------------------------------------------------------------------
# Client msgpack-RPC minimal pour arduino-router (Bridge MPU <-> MCU)
# --------------------------------------------------------------------------
class _RouterClient:
    """Une seule connexion partagée par tous les relais, protégée par un verrou
    (RelayController appelle on()/off() depuis un thread par relais)."""

    _instance = None
    _instance_lock = threading.Lock()

    def __init__(self, path: str, timeout: float = 0.5):
        import msgpack  # pip install msgpack
        self._msgpack = msgpack
        self._path = path
        self._timeout = timeout
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self._sock = None
        self._unpacker = None
        self._connect()

    @classmethod
    def get(cls) -> "_RouterClient":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls(os.environ.get("OWL_VENTUNO_SOCKET", DEFAULT_SOCKET))
            return cls._instance

    def _connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self._timeout)
        s.connect(self._path)
        self._sock = s
        self._unpacker = self._msgpack.Unpacker(raw=False)

    def call(self, method: str, *params):
        with self._lock:
            for attempt in (1, 2):              # 1 reconnexion automatique
                try:
                    msgid = next(self._ids) & 0xFFFFFFFF
                    self._sock.sendall(self._msgpack.packb([0, msgid, method, list(params)]))
                    while True:
                        for msg in self._unpacker:
                            # réponse msgpack-RPC : [1, msgid, error, result]
                            if isinstance(msg, (list, tuple)) and len(msg) == 4 and msg[0] == 1 and msg[1] == msgid:
                                if msg[2]:
                                    raise RuntimeError(f"RPC {method} : {msg[2]}")
                                return msg[3]
                        chunk = self._sock.recv(4096)
                        if not chunk:
                            raise ConnectionError("arduino-router a fermé la connexion")
                        self._unpacker.feed(chunk)
                except (OSError, ConnectionError):
                    if attempt == 2:
                        raise
                    logger.warning("Bridge Ventuno : reconnexion à %s", self._path)
                    try:
                        self._sock.close()
                    except OSError:
                        pass
                    self._connect()


# --------------------------------------------------------------------------
# Sorties : même interface que gpiozero.OutputDevice
# --------------------------------------------------------------------------
class _BaseOutput:
    def __init__(self, relay_index: int, board_pin=None, active_high: bool = True):
        self.relay_index = relay_index
        self.board_pin = board_pin          # conservé pour les logs uniquement
        self.active_high = active_high
        self.value = 0

    def _write(self, level: int):
        raise NotImplementedError

    def on(self):
        self._write(1 if self.active_high else 0)
        self.value = 1

    def off(self):
        self._write(0 if self.active_high else 1)
        self.value = 0

    @property
    def is_active(self) -> bool:
        return bool(self.value)

    def close(self):
        try:
            self.off()
        except Exception as e:  # ne jamais bloquer l'arrêt d'OWL
            logger.warning("Ventuno : échec off() relais %s à la fermeture : %s", self.relay_index, e)


class BridgeOutput(_BaseOutput):
    """Broche Dn du MCU STM32H5, pilotée via Bridge RPC."""

    def __init__(self, relay_index, board_pin=None, active_high=True):
        super().__init__(relay_index, board_pin, active_high)
        self.pin = _pin_for_relay(relay_index)
        self._num = _pin_number(self.pin)
        self._rpc = _RouterClient.get()
        self.off()
        logger.info("Ventuno relais %d -> %s (MCU, Bridge) [INI BOARD%s ignoré]", relay_index, self.pin, board_pin)

    def _write(self, level):
        self._rpc.call(RPC_METHOD, self._num, bool(level))


class GpiodOutput(_BaseOutput):
    """Ligne GPIO Linux du MPU via libgpiod v2 (paquet python 'gpiod' >= 2.0)."""

    def __init__(self, relay_index, board_pin=None, active_high=True):
        super().__init__(relay_index, board_pin, active_high)
        import gpiod
        from gpiod.line import Direction, Value
        self._Value = Value
        spec = os.environ.get("OWL_VENTUNO_GPIOD", "")
        entries = [e.strip() for e in spec.split(",") if e.strip()]
        if relay_index >= len(entries):
            raise ValueError("OWL_VENTUNO_GPIOD doit lister chip:line pour chaque relais, "
                             "ex. 'gpiochip4:12,gpiochip4:13,gpiochip4:14,gpiochip4:15'")
        chip, line = entries[relay_index].split(":")
        self.pin = f"{chip}:{line}"
        self._line = int(line)
        self._req = gpiod.request_lines(
            f"/dev/{chip}" if not chip.startswith("/") else chip,
            consumer=f"owl-relay{relay_index}",
            config={self._line: gpiod.LineSettings(direction=Direction.OUTPUT, output_value=Value.INACTIVE)},
        )
        self.off()
        logger.info("Ventuno relais %d -> %s (gpiod)", relay_index, self.pin)

    def _write(self, level):
        self._req.set_value(self._line, self._Value.ACTIVE if level else self._Value.INACTIVE)

    def close(self):
        super().close()
        self._req.release()


class MockOutput(_BaseOutput):
    def __init__(self, relay_index, board_pin=None, active_high=True):
        super().__init__(relay_index, board_pin, active_high)
        self.pin = _pin_for_relay(relay_index)

    def _write(self, level):
        print(f"[VENTUNO-MOCK] relais {self.relay_index} ({self.pin}) -> {level}")


_BACKENDS = {"bridge": BridgeOutput, "gpiod": GpiodOutput, "mock": MockOutput}


def VentunoRelay(relay_index: int, board_pin=None):
    """Fabrique appelée par RelayControl à la place de OutputDevice(pin='BOARDxx')."""
    backend = os.environ.get("OWL_VENTUNO_BACKEND", "bridge").strip().lower()
    if backend not in _BACKENDS:
        raise ValueError(f"OWL_VENTUNO_BACKEND inconnu : {backend} (choix : {', '.join(_BACKENDS)})")
    active_high = not _env_bool("OWL_VENTUNO_ACTIVE_LOW", False)
    return _BACKENDS[backend](relay_index, board_pin, active_high=active_high)


# --------------------------------------------------------------------------
# Test autonome :  python -m utils.ventuno_gpio  (depuis la racine OWL)
# --------------------------------------------------------------------------
if __name__ == "__main__":
    import time
    logging.basicConfig(level=logging.INFO)
    print(f"is_ventuno={is_ventuno()} backend={os.environ.get('OWL_VENTUNO_BACKEND', 'bridge')}")
    relays = [VentunoRelay(i) for i in range(4)]
    try:
        print("Chenillard D0->D3 (3 tours)")
        for _ in range(3):
            for r in relays:
                r.on(); time.sleep(0.25); r.off()
        print("Impulsions 150 ms (= actuation_duration) sur D0 pour l'oscilloscope")
        for _ in range(10):
            relays[0].on(); time.sleep(0.15); relays[0].off(); time.sleep(0.35)
    finally:
        for r in relays:
            r.close()
        print("Toutes les sorties OFF")
