#define GREEN_LED 5
#define RED_LED 4
#define BUZZER 6

void setup() {
  pinMode(GREEN_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);
  pinMode(BUZZER, OUTPUT);

  digitalWrite(GREEN_LED, LOW);
  digitalWrite(RED_LED, LOW);
  digitalWrite(BUZZER, LOW);

  Serial.begin(9600);
  Serial.println("RFID indicator pin test ready.");
  Serial.println("GREEN_LED=5 RED_LED=4 BUZZER=6");
  Serial.println("G = ACCESS GRANTED, R = ACCESS DENIED, T = ready beep, B = both.");

  readySignal();
}

void loop() {
  if (Serial.available()) {
    char command = Serial.read();

    if (command == 'G' || command == 'g') {
      accessGrantedSignal();
    }

    if (command == 'R' || command == 'r') {
      accessDeniedSignal();
    }

    if (command == 'T' || command == 't') {
      readySignal();
    }

    if (command == 'B' || command == 'b') {
      accessGrantedSignal();
      delay(500);
      accessDeniedSignal();
    }
  }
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
