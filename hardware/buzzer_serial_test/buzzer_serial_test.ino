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
  delay(500);

  Serial.println("LED/buzzer serial test ready.");
  Serial.println("GREEN_LED=5 RED_LED=4 BUZZER=6");
  Serial.println("Send G for ACCESS GRANTED: green LED + short beep.");
  Serial.println("Send R for ACCESS DENIED: red LED + long beep.");
  Serial.println("Send T for a neutral ready beep, B for both.");
  readySignal();
}

void loop() {
  if (!Serial.available()) {
    return;
  }

  char command = Serial.read();
  if (command == 'G' || command == 'g') {
    accessGrantedSignal();
  } else if (command == 'R' || command == 'r') {
    accessDeniedSignal();
  } else if (command == 'T' || command == 't') {
    readySignal();
  } else if (command == 'B' || command == 'b') {
    testAll();
  }
}

void testAll() {
  accessGrantedSignal();
  delay(500);
  accessDeniedSignal();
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
  tone(BUZZER, 1800, 150);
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
