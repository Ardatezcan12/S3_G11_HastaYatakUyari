# MediSense | UML: yatak takibi ve uyarılar

MBP 207 · S3 G11 · Hazırlayan: Oğuz Kaan Kutal

Kod: `medisense/takip.py`. Testler: `tests/test_takip.py`. Üç bölümün birleşik çizimi: [sinif_diyagrami.pdf](../../sinif_diyagrami.pdf).

| Sınıf | Görevi |
|---|---|
| `Uyari` | Bir yataktan kalkma olayı: başlangıç, müdahale, süre, seviye ve sonuç |
| `Sonuc` | "Ne oldu?" formundaki kalkma nedenleri (`Enum`) |
| `Yatak` | Takip edilen yatak. Aynı anda en fazla bir açık uyarısı olur. |
| `YatakDurumu` | Yatağın ekranda görünen beş durumu (`Enum`) |
| `Izleme` | Bir yatağın son ölçümleri: hangi bölgede, ne zamandan beri |
| `TakipYoneticisi` | Ölçümlere bakar, yataktan kalkma kararını verir ve uyarı açar |

Gösterim: `+` herkese açık, `-` sınıf içi, `$` statik üye. Dolu baklava sahipliği (bileşim), boş baklava toplamayı (aggregation) gösterir.

## 1. Sınıf diyagramı

```mermaid
classDiagram
    direction LR

    class TakipYoneticisi {
        -_yataklar: dict
        -_izlemeler: dict
        +TakipYoneticisi(yataklar)
        +yatak(yatak_id) Yatak
        +hazir_mi(yatak_id) bool
        -_bolge_bul(olcum)$ str
        +olcum_geldi(yatak_id, olcum) Uyari | None
        +baglanti_koptu(yatak_id) None
        +mudahale_edildi(yatak_id, hemsire_id, zaman) Uyari | None
        +aktif_uyarilar() list~Uyari~
    }

    class Yatak {
        <<dataclass>>
        +yatak_id: int
        +oda_no: str
        +yatak_no: str
        +hasta_id: int | None
        +hemsire_id: int | None
        +acik_uyari: Uyari | None
        +arizali: bool = False
        +baglanti_var: bool = True
        +etiket() str
        +durum() YatakDurumu
        +alarm_baslat(zaman) Uyari | None
        +mudahale_et(hemsire_id, zaman) Uyari | None
    }

    class Uyari {
        <<dataclass>>
        +yatak_id: int
        +baslangic: datetime
        +mudahale: datetime | None
        +hemsire_id: int | None
        +uyari_id: int | None
        +sonuc: Sonuc | None
        +yaralanma: str | None
        +hekime_bildirildi: bool = False
        +not_metni: str | None
        +acik_mi() bool
        +mudahale_et(hemsire_id, zaman) bool
        +sure_sn() int | None
        +degerlendirme(hizli_sn=15, kritik_sn=45) str | None
        +sonuc_kaydet(sonuc, yaralanma, hekime_bildirildi, not_metni) None
    }

    class Izleme {
        <<dataclass>>
        +hazir: bool = False
        +bolge: str | None
        +bolge_basi: datetime | None
        +son_zaman: datetime | None
        +isle(bolge, zaman) float
    }

    class YatakDurumu {
        <<enumeration>>
        BOS
        IZLENIYOR
        ALARM
        ARIZA
        BAGLANTI_YOK
    }

    class Sonuc {
        <<enumeration>>
        TUVALET
        SU
        YURUYUS
        HUZURSUZ
        DUSME
        YANLIS
        DIGER
    }

    class Olcum {
        <<sensor.py>>
    }

    TakipYoneticisi o-- "1..*" Yatak : takip eder
    TakipYoneticisi *-- "1..*" Izleme : yatak başına bir
    TakipYoneticisi ..> Olcum : değerlendirir
    Yatak *-- "0..1" Uyari : acik_uyari
    Yatak ..> YatakDurumu : durum()
    Uyari --> "0..1" Sonuc : sonuc
```

**Tasarım kararları**

- *Kapsülleme:* Uyarıyı yalnızca `Yatak.alarm_baslat` açar, yalnızca `Yatak.mudahale_et` kapatır. Ölçümler açık uyarıyı kapatamaz. Hasta geri dönse de alarmın sürmesi bu kuraldan gelir.
- *Tek olay, tek kayıt:* Açık uyarı varken `alarm_baslat` yenisini oluşturmaz, var olanı döndürür.
- *Sensörden bağımsızlık:* `TakipYoneticisi` yalnızca `Olcum` nesnesini bilir. Ölçümün gerçek karttan mı simülasyondan mı geldiği fark etmez. Testler bu yüzden Arduino olmadan çalışır.
- *Süre ile sonuç ayrı:* Süre, müdahale anında kesinleşir. `sonuc_kaydet` sonradan çağrılır ve süreyi değiştirmez.
- *Thread güvenliği:* Ölçümler ayrı bir thread'den, müdahale ekrandan gelir. `Kopru` bu çağrıları `threading.Lock` ile sıraya koyar.

## 2. Durum diyagramı: bir yatak

```mermaid
stateDiagram-v2
    state "BOŞ" as BOS
    state "İZLENİYOR" as IZ
    state "ALARM" as AL
    state "ARIZA" as AR
    state "BAĞLANTI YOK" as BY

    [*] --> BOS
    BOS --> IZ : hasta yatırıldı
    IZ --> BOS : hasta taburcu edildi
    IZ --> AL : hasta kalktı (3 sn)
    AL --> AL : hasta geri döndü (alarm sürer)
    AL --> IZ : Müdahale edildi
    IZ --> AR : 1 sn geçersiz ölçüm
    AR --> IZ : geçerli ölçüm
    IZ --> BY : 3 sn veri yok
    BY --> IZ : yeniden ölçüm geldi
```

Alarm için hasta önce en az 1 sn yatakta görülmeli, sonra 3 sn boyunca 25 cm ve üstü ölçülmelidir. Alarm açıkken arıza ya da bağlantı kopması olursa yatak ALARM durumunda kalır. Müdahaleden sonra sensör hâlâ bozuksa ARIZA ya da BAĞLANTI YOK görünür.

| Bölge | Mesafe | Anlamı |
|---|---|---|
| yakın | 20 cm ve altı | Hasta yatakta |
| ara | 20–25 cm arası | Karar verilmez, süre baştan sayılır |
| uzak | 25 cm ve üstü | Hasta kalkmış olabilir |
| geçersiz | ölçüm yok | Arıza sayılır, "hasta kalktı" sayılmaz |

Bu değerler 201/A masa deneyine aittir ([arduino/README.md](../../arduino/README.md)).

## 3. Sıra diyagramı: hasta kalkıyor, hemşire müdahale ediyor

Sunum sorusu: "Hasta geri döndüğünde alarm neden açık kalıyor, müdahale süresi nasıl takip ediliyor?"

```mermaid
sequenceDiagram
    participant S as ArduinoSensor
    participant K as Kopru
    participant T as TakipYoneticisi
    participant Y as Yatak
    participant UI as MediSense.html
    participant DB as Veritabani

    loop yaklaşık 100 ms'de bir
        S->>K: Olcum
        K->>T: olcum_geldi(yatak_id, olcum)
    end
    Note over T: 3 sn boyunca 25 cm ve üstü
    T->>Y: alarm_baslat(zaman)
    Y-->>T: Uyari
    T-->>K: Uyari
    K-->>UI: sensor_alarmi("201A")
    UI->>K: yatak_icin_uyari_olustur("201", "A")
    K->>DB: uyari_olustur(yatak_id)
    Note over S,T: Hasta geri döner, yatak ALARM durumunda kalır
    UI->>K: mudahale_edildi(uyari_id)
    K->>DB: mudahale_edildi(uyari_id, hemsire_id)
    UI->>K: sensor_uyarisini_kapat()
    K->>T: mudahale_edildi(yatak_id, hemsire_id, zaman)
    T->>Y: mudahale_et(hemsire_id, zaman)
    Note over Y: Kilit açılır, izleme yeniden başlar
```
