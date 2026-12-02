// ventuno_owl_io.ino - Sketch MCU (STM32H5) pour OWL sur Ventuno Q, phase 1.
// Expose au Linux (via Bridge / arduino-router) :
//   owl_set(pin, state)  -> digitalWrite D0..D7 (D0-D3 caméra gauche, D4-D7 caméra droite)
//   owl_all_off()        -> toutes les sorties OFF
//   owl_ping()           -> true
// Sécurité : une sortie restée ON plus de MAX_ON_MS est coupée par le MCU,
// même si Linux / OWL plante (OWL n'envoie pas de rafraîchissement pendant
// une pulvérisation continue, d'où une durée max plutôt qu'un heartbeat).
//
// Témoin visuel sur la matrice LED de la carte : la LED n° i de la ligne du
// HAUT s'allume en même temps que la sortie i (D0 -> 1re LED en haut à gauche,
// D1 -> 2e LED, ...). Aucun changement côté Linux / OWL.
// Si la bibliothèque de la matrice est absente, le sketch compile quand même
// et les sorties D0-D7 fonctionnent normalement (matrice désactivée).
#include <Arduino_RouterBridge.h>

// ------------------------------------------------------------------ matrice
#define USE_LED_MATRIX 1          // 0 = désactiver complètement la matrice

#if USE_LED_MATRIX && __has_include(<Arduino_LED_Matrix.h>)
  #include <Arduino_LED_Matrix.h>
  #define HAS_MATRIX 1
#else
  #define HAS_MATRIX 0
#endif

// Matrice 8x13 pilotée par le STM32H5 (doc Arduino "VENTUNO Q LED Matrix Guide").
// Une seule couleur : on ne règle que la luminosité (setGrayscaleBits(3) -> 0..7).
const int MATRIX_ROWS = 8;
const int MATRIX_COLS = 13;
const int MATRIX_TOP_ROW = 0;     // ligne utilisée : 0 = en haut
const uint8_t MATRIX_ON = 7;      // intensité max avec setGrayscaleBits(3)

#if HAS_MATRIX
Arduino_LED_Matrix matrix;
uint8_t frame[MATRIX_ROWS * MATRIX_COLS];
#endif
volatile bool matrixDirty = true; // redessin fait dans loop(), jamais depuis un appel Bridge

// ------------------------------------------------------------------ sorties
const int PINS[] = {D0, D1, D2, D3, D4, D5, D6, D7};
const int NPINS = sizeof(PINS) / sizeof(PINS[0]);
const unsigned long MAX_ON_MS = 5000;   // à adapter (0 = désactivé)

volatile unsigned long onSince[NPINS] = {0};
volatile bool isOn[NPINS] = {false};

// Dessine la ligne du haut : LED i allumée <=> sortie i active.
void matrixShow() {
#if HAS_MATRIX
  for (int i = 0; i < MATRIX_ROWS * MATRIX_COLS; i++) frame[i] = 0;
  for (int i = 0; i < NPINS && i < MATRIX_COLS; i++)
    if (isOn[i]) frame[MATRIX_TOP_ROW * MATRIX_COLS + i] = MATRIX_ON;
  matrix.draw(frame);
#endif
}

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
  matrixDirty = true;
  return true;
}

bool owl_all_off() {
  for (int i = 0; i < NPINS; i++) { digitalWrite(PINS[i], LOW); isOn[i] = false; }
  matrixDirty = true;
  return true;
}

bool owl_ping() { return true; }

void setup() {
  for (int i = 0; i < NPINS; i++) { pinMode(PINS[i], OUTPUT); digitalWrite(PINS[i], LOW); }
#if HAS_MATRIX
  matrix.begin();
  matrix.setGrayscaleBits(3);
  // Test de démarrage : la ligne du haut s'allume 0,5 s (sorties D0-D7 non touchées).
  for (int i = 0; i < MATRIX_ROWS * MATRIX_COLS; i++) frame[i] = 0;
  for (int i = 0; i < NPINS && i < MATRIX_COLS; i++) frame[MATRIX_TOP_ROW * MATRIX_COLS + i] = MATRIX_ON;
  matrix.draw(frame);
  delay(500);
#endif
  matrixShow();
  Bridge.begin();
  Bridge.provide("owl_set", owl_set);
  Bridge.provide("owl_all_off", owl_all_off);
  Bridge.provide("owl_ping", owl_ping);
}

void loop() {
  if (MAX_ON_MS) {
    unsigned long now = millis();
    for (int i = 0; i < NPINS; i++)
      if (isOn[i] && now - onSince[i] > MAX_ON_MS) {
        digitalWrite(PINS[i], LOW);
        isOn[i] = false;
        matrixDirty = true;
      }
  }
  if (matrixDirty) {
    matrixDirty = false;
    matrixShow();
  }
  delay(5);
}
