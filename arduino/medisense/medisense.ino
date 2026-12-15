// MediSense eğitim prototipi. Yatak çıkışı kararını bilgisayar verir.
const byte TRIG = 9, ECHO = 10, GREEN = 6, RED = 7, BUZZER = 8;
bool alarmActive = false, playing = false, validEcho = false;
unsigned long alarmStart = 0, lastSample = 0, lastHeartbeat = 0;

void readCommands() {
  static char line[3];
  static byte length = 0;
  while (Serial.available()) {
    char c = Serial.read();
    if (c != '\n') {
      if (length < sizeof(line)) line[length] = c;
      if (length <= sizeof(line)) ++length; // Uzun satırı sonuna kadar yok say.
      continue;
    }
    if ((length == 2 || (length == 3 && line[2] == '\r')) && line[0] == 'A') {
      if (line[1] == '1' && !alarmActive) {
        alarmStart = millis();
        alarmActive = true;
      } else if (line[1] == '0') {
        alarmActive = false;
      }
    }
    length = 0;
  }
}

void updateOutputs() {
  digitalWrite(RED, alarmActive);
  digitalWrite(GREEN, validEcho && !alarmActive);
  unsigned long phase = (millis() - alarmStart) % 1800UL;
  bool play = alarmActive && phase < 900 && phase % 300 < 180;
  if (playing != play) {
    playing = play;
    digitalWrite(BUZZER, play); // Aktif buzzer: sabit HIGH en yüksek sesi verir, tone() gerekmez.
  }
}

void measure() {
  digitalWrite(TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG, LOW);
  unsigned long us = pulseInLong(ECHO, HIGH, 30000UL);
  validEcho = us >= 116 && us <= 23200;
  Serial.print(F("D,"));
  if (validEcho) Serial.print(us / 58.0, 1);
  else Serial.print(-1);
  Serial.write('\n');
}

void setup() {
  pinMode(TRIG, OUTPUT);
  pinMode(ECHO, INPUT);
  pinMode(GREEN, OUTPUT);
  pinMode(RED, OUTPUT);
  pinMode(BUZZER, OUTPUT);
  Serial.begin(9600);
}

void loop() {
  readCommands();
  updateOutputs();
  if (millis() - lastHeartbeat >= 1000) {
    lastHeartbeat = millis();
    Serial.print(F("H\n"));
  }
  if (millis() - lastSample >= 100) {
    lastSample = millis();
    measure();
  }
}
