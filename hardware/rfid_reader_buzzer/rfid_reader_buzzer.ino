#include <SPI.h>
#include <MFRC522.h>

// Indicator pins requested:
// GREEN_LED -> 5
// RED_LED   -> 4
// BUZZER    -> 6
#define GREEN_LED 5
#define RED_LED 4
#define BUZZER 6

#define SS_PIN 10
#define RST_PIN 9

MFRC522 rfid(SS_PIN, RST_PIN);

const unsigned long HOST_FEEDBACK_TIMEOUT_MS = 5000;

const char* REGISTERED_UIDS[] = {
  // Borrower cards
  "57782315",
  "1A1597E1",
  "57207C33",
  "016B12AA",
  "174C7925",
  "8B0BEB4E",

  // Item tags
  "045C8202C12A81",
  "04598202C12A81",
  "045A8202C12A81",
  "045B8202C12A81",
};

const int REGISTERED_UID_COUNT = sizeof(REGISTERED_UIDS) / sizeof(REGISTERED_UIDS[0]);

void setup() {
  pinMode(GREEN_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);
  pinMode(BUZZER, OUTPUT);

  digitalWrite(GREEN_LED, LOW);
  digitalWrite(RED_LED, LOW);
  digitalWrite(BUZZER, LOW);

  Serial.begin(9600);
  SPI.begin();
  rfid.PCD_Init();

  Serial.println("===== CEBMS DJANGO RFID READER v2 =====");
  Serial.println("Reader ready. Scan a borrower card or item tag.");
  Serial.println("GREEN_LED=5 RED_LED=4 BUZZER=6");
  Serial.println("Django controls access feedback.");
  Serial.println("G = ACCESS GRANTED: green LED + short beep.");
  Serial.println("R = ACCESS DENIED: red LED + long beep.");
  readySignal();
}

void loop() {
  handleHostFeedback();

  if (!rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) {
    return;
  }

  String uid = readUid();
  Serial.print("UID: ");
  Serial.println(formatUidWithSpaces(uid));

  char feedback = waitForHostFeedback(HOST_FEEDBACK_TIMEOUT_MS);
  if (feedback == 'G') {
    accessGrantedSignal();
  } else if (feedback == 'R') {
    accessDeniedSignal();
  } else {
    noHostFeedbackSignal();
  }

  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
  delay(700);
}

void handleHostFeedback() {
  if (!Serial.available()) {
    return;
  }

  char command = Serial.read();
  if (command == 'G' || command == 'g') {
    Serial.println("ACCESS GRANTED");
    accessGrantedSignal();
  } else if (command == 'R' || command == 'r') {
    Serial.println("ACCESS DENIED");
    accessDeniedSignal();
  } else if (command == 'T' || command == 't') {
    readySignal();
  } else if (command == 'B' || command == 'b') {
    accessGrantedSignal();
    delay(500);
    accessDeniedSignal();
  }
}

char waitForHostFeedback(unsigned long timeoutMs) {
  unsigned long startedAt = millis();
  while (millis() - startedAt < timeoutMs) {
    if (Serial.available()) {
      char command = Serial.read();
      if (command == 'G' || command == 'g') {
        Serial.println("ACCESS GRANTED");
        return 'G';
      }
      if (command == 'R' || command == 'r') {
        Serial.println("ACCESS DENIED");
        return 'R';
      }
    }
  }
  return '\0';
}

String readUid() {
  String uid = "";
  for (byte i = 0; i < rfid.uid.size; i++) {
    if (rfid.uid.uidByte[i] < 0x10) {
      uid += "0";
    }
    uid += String(rfid.uid.uidByte[i], HEX);
  }
  uid.toUpperCase();
  return uid;
}

String formatUidWithSpaces(String uid) {
  String formatted = "";
  for (unsigned int i = 0; i < uid.length(); i += 2) {
    if (i > 0) {
      formatted += " ";
    }
    formatted += uid.substring(i, i + 2);
  }
  return formatted;
}

bool isRegistered(String uid) {
  for (int i = 0; i < REGISTERED_UID_COUNT; i++) {
    if (uid == REGISTERED_UIDS[i]) {
      return true;
    }
  }
  return false;
}

void noHostFeedbackSignal() {
  digitalWrite(GREEN_LED, LOW);
  digitalWrite(RED_LED, LOW);
  digitalWrite(BUZZER, LOW);
  noTone(BUZZER);
  Serial.println("No Django feedback received; no access signal shown.");
}

void readySignal() {
  digitalWrite(RED_LED, LOW);
  digitalWrite(GREEN_LED, HIGH);
  tone(BUZZER, 1500, 70);
  delay(90);
  noTone(BUZZER);
  digitalWrite(GREEN_LED, LOW);
}

void accessGrantedSignal() {
  digitalWrite(RED_LED, LOW);
  digitalWrite(GREEN_LED, HIGH);
  tone(BUZZER, 1800, 120);
  delay(180);
  noTone(BUZZER);
  digitalWrite(GREEN_LED, LOW);
}

void accessDeniedSignal() {
  digitalWrite(GREEN_LED, LOW);
  digitalWrite(RED_LED, HIGH);
  tone(BUZZER, 700, 600);
  delay(650);
  noTone(BUZZER);
  digitalWrite(RED_LED, LOW);
}
