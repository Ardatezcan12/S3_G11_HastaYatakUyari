# MediSense | UML: sensör katmanı (Mert)

Kod: `medisense/sensor.py`. Testler: `tests/test_sensor.py`. Kartla deneme: `arduino/sensor_dene.py`.

Sensör katmanı ölçüm toplar ve karta komut iletir; karar vermez. Qt uygulamasında [Python köprüsü](../../medisense/kopru.py) her ölçümü hem ekrana hem de Oğuz'un [`TakipYoneticisi`](../../medisense/takip.py) sınıfına iletir. Hastanın yataktan kalktığına `TakipYoneticisi` karar verir (20 / 25 cm, 1 / 3 sn); alarm açılınca köprü `sensor_alarmi` sinyalini yayınlar ve arayüz `ArduinoCikis` ile karta `A1` gönderir. Tarayıcıdaki önizlemede Python olmadığı için aynı eşikleri `MediSense.html` içindeki `usbSample` uygular.

## 1. Sınıf diyagramı

```mermaid
classDiagram
    class Olcum {
        <<dataclass>>
        +mesafe_cm: float | None
        +zaman: datetime
        +gecerli: bool
    }

    class SensorKaynagi {
        <<abstract>>
        +yatak_id
        +oku() Olcum | None
        +baglanti_var_mi() bool
        +kapat()
    }

    class ArduinoSensor {
        +baglanti: SeriBaglanti
        +olcum_geldi: fonksiyon(Olcum)
        +kart_hazir: fonksiyon()
        +baslat()
        +satir_isle(satir)
        -_dongu()
    }

    class SimuleSensor {
        +hasta_yatakta: bool
        +arizali: bool
        +bagli: bool
        +hasta_kalkti()
        +hasta_dondu()
        +ariza_ver()
        +baglantiyi_kes()
    }

    class SeriBaglanti {
        +port: str
        +hiz: int
        +ac()
        +kapat()
        +acik_mi() bool
        +satir_oku() str
        +yaz(komut) bool
    }

    class ArduinoCikis {
        +yatak_id
        +alarm_acik: bool
        +alarm_ac(yatak_id) bool
        +alarm_kapat(yatak_id) bool
        +durumu_yeniden_gonder()
    }

    class Kopru {
        +sensor_alarmi: Signal(str)
        +arduino_bagla(port) str
        +arduino_kes() str
        +arduino_alarm(acik) str
        +sensor_durumu() str
        -_olcum_ilet(Olcum)
    }

    class TakipYoneticisi {
        +olcum_geldi(yatak_id, Olcum) Uyari | None
        +baglanti_koptu(yatak_id)
        +mudahale_edildi(yatak_id, hemsire_id, zaman)
    }

    SensorKaynagi <|-- ArduinoSensor
    SensorKaynagi <|-- SimuleSensor
    SensorKaynagi ..> Olcum : üretir
    ArduinoSensor --> SeriBaglanti : okur
    ArduinoCikis --> SeriBaglanti : yazar
    Kopru --> ArduinoSensor : başlatır
    Kopru --> ArduinoCikis : A1 / A0
    Kopru --> TakipYoneticisi : ölçümü iletir
```

- **Kalıtım ve soyutlama:** `ArduinoSensor` ve `SimuleSensor`, `SensorKaynagi` sınıfından türetilir. İkisi de ölçümü `Olcum` nesnesiyle aktarır.
- **Paylaşılan port:** `ArduinoSensor` ve `ArduinoCikis` aynı `SeriBaglanti` nesnesini kullanır. Bir seri port aynı anda tek kez açılabilir. Yazma bir kilitle korunur, çünkü okuma ayrı bir thread'de çalışır.
- **Thread ile arayüz:** Okuma thread'i ölçümü köprüye verir. Köprü `TakipYoneticisi` çağrılarını bir kilitle (`threading.Lock`) korur, çünkü arayüz de aynı nesneyi ana thread'den sorgular. Sinyaller (`arduino_olcum`, `sensor_alarmi`) Qt tarafından arayüze ana thread üzerinden iletilir.

## 2. Durumlar

| Sensörün söylediği | Nasıl anlaşılır |
|---|---|
| Geçerli ölçüm | `D,<cm>`, 2–400 cm arası → `Olcum.gecerli = True` |
| Geçersiz ölçüm | `D,-1` ya da aralık dışı → `Olcum.gecerli = False`. Tek başına yatak çıkışı sayılmaz. 1 sn boyunca yalnızca geçersiz ölçüm gelirse `TakipYoneticisi` yatağı **arıza** sayar, ekranda "Sensör arızası" görünür. |
| Bağlantı yok | 3 sn boyunca karttan hiç satır gelmedi → `baglanti_var_mi() = False`. Köprü `TakipYoneticisi.baglanti_koptu()` çağırır, ekranda "Bağlantı yok" görünür. Yeni ölçüm gelince kendiliğinden düzelir. |

## 3. Sıra diyagramı: hasta yataktan kalkınca

```mermaid
sequenceDiagram
    participant K as Kart (UNO)
    participant S as ArduinoSensor (thread)
    participant Q as Kopru
    participant T as TakipYoneticisi
    participant A as Arayüz
    participant C as ArduinoCikis

    loop 100 ms'de bir
        K-->>S: D,<cm>
        S->>Q: olcum_geldi(Olcum)
        Q->>A: arduino_olcum(cm)
        Q->>T: olcum_geldi(yatak, Olcum)
    end
    Note over T: önce ≥1 sn yakın (≤20 cm), sonra ≥3 sn uzak (≥25 cm)
    T-->>Q: Uyari
    Q->>A: sensor_alarmi("201A")
    A->>Q: arduino_alarm(true)
    Q->>C: alarm_ac() → A1
    Note over A: Hemşire "Müdahale edildi"ye basar
    A->>Q: arduino_alarm(false), sensor_uyarisini_kapat()
    Q->>C: alarm_kapat() → A0
    Q->>T: mudahale_edildi() (kilit açılır)
```

## 4. Sıra diyagramı: USB çekilip tekrar takılınca

```mermaid
sequenceDiagram
    participant T as Okuma thread'i
    participant B as SeriBaglanti
    participant K as Kart (UNO)
    participant C as ArduinoCikis

    Note over K: Alarm açıkken USB çekildi
    T->>B: satir_oku()
    B-->>T: hata
    T->>B: kapat()
    Note over T: 3 sn satır yok → baglanti_var_mi() = False
    loop 2 sn'de bir
        T->>B: ac()
    end
    Note over K: Port açılınca kart sıfırlanır, alarm kapalı başlar
    K-->>T: H (ilk satır)
    T->>C: kart_hazir() → durumu_yeniden_gonder()
    C->>B: yaz("A1")
    B->>K: A1
    Note over K: LED ve buzzer yeniden açık
```
