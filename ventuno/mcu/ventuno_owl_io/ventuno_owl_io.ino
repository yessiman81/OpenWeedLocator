// ventuno_owl_io.ino - Sketch MCU (STM32H5) pour OWL sur Ventuno Q, phase 1.
// Expose au Linux (via Bridge / arduino-router) :
//   owl_set(pin, state)  -> digitalWrite D0..D7 (D0-D3 caméra gauche, D4-D7 caméra droite)
//   owl_all_off()        -> toutes les sorties OFF
//   owl_ping()           -> true
// Sécurité : une sortie restée ON plus de MAX_ON_MS est coupée par le MCU,
// même si Linux / OWL plante (OWL n'envoie pas de rafraîchissement pendant
// une pulvérisation continue, d'où une durée max plutôt qu'un heartbeat).
#include <Arduino_RouterBridge.h>

const int PINS[] = {D0, D1, D2, D3, D4, D5, D6, D7};
const int NPINS = sizeof(PINS) / sizeof(PINS[0]);
const unsigned long MAX_ON_MS = 5000;   // à adapter (0 = désactivé)

volatile unsigned long onSince[NPINS] = {0};
volatile bool isOn[NPINS] = {false};

int indexOf(int pin) {
  for (int i = 0; i < NPINS; i++) if (PINS[i] == pin) return i;
  return -1;
}

bool owl_set(int pin, bool state) {
  // OWL envoie le numéro Arduino (0..3) ; on l'accepte aussi comme index.
  int i = indexOf(pin);
  if (i < 0 && pin >= 0 && pin < NPINS) i = pin;
  if (i < 0) return false;
  digitalWrite(PINS[i], state ? HIGH : LOW);
  isOn[i] = state;
  onSince[i] = millis();
  return true;
}

bool owl_all_off() {
  for (int i = 0; i < NPINS; i++) { digitalWrite(PINS[i], LOW); isOn[i] = false; }
  return true;
}

bool owl_ping() { return true; }

void setup() {
  for (int i = 0; i < NPINS; i++) { pinMode(PINS[i], OUTPUT); digitalWrite(PINS[i], LOW); }
  Bridge.begin();
  Bridge.provide("owl_set", owl_set);
  Bridge.provide("owl_all_off", owl_all_off);
  Bridge.provide("owl_ping", owl_ping);
}

void loop() {
  if (MAX_ON_MS) {
    unsigned long now = millis();
    for (int i = 0; i < NPINS; i++)
      if (isOn[i] && now - onSince[i] > MAX_ON_MS) { digitalWrite(PINS[i], LOW); isOn[i] = false; }
  }
  delay(5);
}
