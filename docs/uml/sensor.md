# MediSense | UML: sensör katmanı (Mert)

Kod: `medisense/sensor.py`. Testler: `tests/test_sensor.py`. Kartla deneme: `arduino/sensor_dene.py`.

Sensör katmanı ölçüm toplar ve karta komut iletir. Qt uygulamasında [Python köprüsü](../../medisense/kopru.py) ölçümü arayüze aktarır. Bu sürümde 201/A masa deneyinin eşiklerini [MediSense.html](../../MediSense.html) içindeki `usbSample` değerlendirir. Kararın `TakipYoneticisi` sınıfına taşınması planlanıyor.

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

    SensorKaynagi <|-- ArduinoSensor
    SensorKaynagi <|-- SimuleSensor
    SensorKaynagi ..> Olcum : üretir
    ArduinoSensor --> SeriBaglanti : okur
    ArduinoCikis --> SeriBaglanti : yazar
```

- **Kalıtım ve soyutlama:** `ArduinoSensor` ve `SimuleSensor`, `SensorKaynagi` sınıfından türetilir. İkisi de ölçümü `Olcum` nesnesiyle aktarır.
- **Paylaşılan port:** `ArduinoSensor` ve `ArduinoCikis` aynı `SeriBaglanti` nesnesini kullanır. Bir seri port aynı anda tek kez açılabilir. Yazma bir kilitle korunur, çünkü okuma ayrı bir thread'de çalışır.

## 2. Durumlar

| Sensörün söylediği | Nasıl anlaşılır |
|---|---|
| Geçerli ölçüm | `D,<cm>`, 2–400 cm arası → `Olcum.gecerli = True` |
| Geçersiz ölçüm | `D,-1` ya da aralık dışı → `Olcum.gecerli = False`. Yankı alınmazsa masa deneyindeki bekleme süresi sıfırlanır. Bu değer tek başına yatak çıkışı sayılmaz. |
| Bağlantı yok | 3 sn boyunca karttan hiç satır gelmedi → `baglanti_var_mi() = False` |

## 3. Sıra diyagramı: USB çekilip tekrar takılınca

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
