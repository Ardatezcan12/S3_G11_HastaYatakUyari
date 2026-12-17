# MediSense | UML: kayıtlar ve köprü

MBP 207 · S3 G11 · Hazırlayan: Arda Tezcan

Bu belge Arda Tezcan'ın bölümündeki beş sınıfı gösterir:

| Sınıf | Dosya | Görevi |
|---|---|---|
| `Kisi` | `medisense/modeller.py` | Hasta ve Hemsire'nin soyut taban sınıfı: ortak alanlar ve kurallar |
| `Hasta` | `medisense/modeller.py` | Yatan hasta kaydı (veri sınıfı) |
| `Hemsire` | `medisense/modeller.py` | Nöbetçi hemşire kaydı (veri sınıfı) |
| `Veritabani` | `medisense/kayit.py` | SQLite erişimi. Projedeki bütün SQL burada. |
| `Kopru` | `medisense/kopru.py` | Arayüzün (MediSense.html) QWebChannel ile çağırdığı metotlar, Arduino bağlantısı |

`Kopru`'nun Arduino bölümünü (`arduino_olcum`, `arduino_bagla`, `arduino_kes`, `arduino_alarm`) ve ortak uyarı kanalı bölümünü (`kanal`, `uzak_uyari`, `kanal_durumu`, `uyari_paylas`) Mert yazdı. Diyagramda `sensor.py` ve `ortak_kanal.py` sınıfları yalnızca adlarıyla gösterildi; alanları ve metotları için bkz. [sensör UML'i](sensor.md).

Gösterim: `+` herkese açık, `-` sınıf içi (Python'da `_` ile başlayan ad), `$` statik (sınıf düzeyi) üye, `*` soyut metot. Boş uçlu üçgen ok kalıtımı, dolu baklava sahipliği (bileşim) gösterir. `Hasta` ve `Hemsire` kutularında yalnızca kendi alanları var; `ad_soyad`, `id` ve `dogrula()` `Kisi`'den gelir. Tablolar ve sütunlar için bkz. [SQL belgesi](../SQL_belgesi.md).

## 1. Sınıf diyagramı

```mermaid
classDiagram
    direction LR

    class Kisi {
        <<abstract>>
        +ad_soyad: str
        +id: int | None
        +dogrula() None
        -_ek_kurallar()* None
    }

    class Hemsire {
        <<dataclass>>
        +kullanici_adi: str
        +dahili: str | None
        +vardiya: str | None
        +rol: str = "hemsire"
        -_ek_kurallar() None
        +yonetici_mi() bool
    }

    class Hasta {
        <<dataclass>>
        +yatak_id: int | None
        +risk_seviyesi: str = "orta"
        +yatis_tarihi: str | None
        +taburcu_tarihi: str | None
        -_ek_kurallar() None
        +yatiyor_mu() bool
    }

    Kisi <|-- Hemsire : kalıtım
    Kisi <|-- Hasta : kalıtım

    class Veritabani {
        +yol: Path
        +Veritabani(yol=None)
        -_baglan() Connection
        -_tablolari_olustur() None
        -_satirdan_hemsire(satir)$ Hemsire | None
        +hemsire_ekle(hemsire, sifre) int
        +hemsire_getir(hemsire_id) Hemsire | None
        +hemsireleri_listele() list~Hemsire~
        +hemsire_guncelle(hemsire) bool
        +sifre_degistir(hemsire_id, yeni_sifre) bool
        +hemsire_sil(hemsire_id) bool
        +giris_dogrula(kullanici_adi, sifre) Hemsire | None
        -_yatak_hatasi(hata)$ Exception
        +yatak_ekle(oda_no, yatak_no, sensor_id, hemsire_id) int
        +yatak_getir(yatak_id) Row | None
        +yatak_bul(oda_no, yatak_no) Row | None
        +yataklari_listele() list~Row~
        +yatak_guncelle(yatak_id, oda_no, yatak_no, sensor_id, hemsire_id) bool
        +yatak_sil(yatak_id) bool
        -_satirdan_hasta(satir)$ Hasta | None
        -_hasta_hatasi(hata)$ Exception
        +hasta_ekle(hasta) int
        +hasta_getir(hasta_id) Hasta | None
        +hastalari_listele(sadece_yatanlar=True) list~Hasta~
        +yataktaki_hasta(yatak_id) Hasta | None
        +hasta_guncelle(hasta) bool
        +taburcu_et(hasta_id, tarih=None) bool
        +hasta_sil(hasta_id) bool
        -_bekleyen_uyari_id(baglanti, yatak_id) int | None
        +uyari_olustur(yatak_id, zaman=None) int | None
        +uyari_getir(uyari_id) Row | None
        +bekleyen_uyarilar() list~Row~
        +mudahale_edildi(uyari_id, hemsire_id, zaman=None) bool
        +sonuc_kaydet(uyari_id, sonuc, yaralanma, hekime_bildirildi, not_metni) bool
        +uyari_gecmisi(limit=50) list~Row~
        -_yonetici_yoksa_ata(baglanti)$ None
        -_yonetici_sayisi(baglanti)$ int
        +ayar_getir(anahtar, varsayilan=None) str | None
        +ayar_kaydet(anahtar, deger) None
        +esikleri_getir() tuple
        +esikleri_kaydet(hizli_sn, kritik_sn) None
    }

    class Kopru {
        +arduino_olcum: Signal(float)$
        +sensor_alarmi: Signal(str)$
        +uzak_uyari: Signal(str)$
        +kanal_durumu: Signal(bool)$
        +db: Veritabani
        +aktif_hemsire: Hemsire | None
        +kanal: OrtakUyariKanali | None
        -_seri_ac
        -_sensor: ArduinoSensor | None
        -_cikis: ArduinoCikis | None
        -_takip: TakipYoneticisi | None
        -_yatak: Yatak | None
        +Kopru(veritabani, parent=None, seri_ac=None, kanal=None)
        -_basarili(veri=None)$ str
        -_hatali(mesaj)$ str
        -_satirlar(satirlar)$ list~dict~
        -_giris_yapildi_mi() bool
        -_yonetici_mi() bool
        -_esikler() dict
        +esikler() str
        +esikleri_kaydet(hizli_sn, kritik_sn) str
        +baslangic_verisi() str
        +giris(kullanici_adi, sifre) str
        +cikis() str
        +hasta_kaydet(bilgi_json) str
        +hasta_sil(hasta_id) str
        +hasta_taburcu_et(hasta_id) str
        +hemsire_kaydet(bilgi_json) str
        +hemsire_sil(hemsire_id) str
        +yatak_icin_uyari_olustur(oda_no, yatak_no) str
        +uyari_olustur(yatak_id) str
        +mudahale_edildi(uyari_id) str
        +uzak_mudahale_edildi(uyari_id, kim) str
        +sonuc_kaydet(uyari_id, bilgi_json) str
        +aktif_hemsire_id() str
        -_olcum_ilet(olcum) None
        +sensor_durumu() str
        +sensor_uyarisini_kapat() str
        +arduino_bagla(port="") str
        +arduino_kes() str
        +arduino_alarm(acik) str
        -_uzak_olay_ilet(olay) None
        +uyari_paylas(tur, yatak) str
    }

    class QObject {
        <<PySide6>>
    }

    class ArduinoSensor {
        <<sensor.py>>
    }

    class ArduinoCikis {
        <<sensor.py>>
    }

    class SeriBaglanti {
        <<sensor.py>>
    }

    QObject <|-- Kopru : kalıtım
    Kopru *-- "0..1" ArduinoSensor : _sensor
    Kopru *-- "0..1" ArduinoCikis : _cikis
    Kopru ..> SeriBaglanti : oluşturur
    ArduinoSensor --> SeriBaglanti : okur
    ArduinoCikis --> SeriBaglanti : yazar

    class TakipYoneticisi {
        <<takip.py>>
    }

    Kopru *-- "0..1" TakipYoneticisi : _takip

    class OrtakUyariKanali {
        <<ortak_kanal.py>>
    }

    Kopru o-- "0..1" OrtakUyariKanali : kanal
    Kopru o-- "1" Veritabani : db
    Kopru --> "0..1" Hemsire : aktif_hemsire
    Kopru ..> Hasta : formdan oluşturur
    Veritabani ..> Hemsire : oluşturur, kaydeder
    Veritabani ..> Hasta : oluşturur, kaydeder
```

**İlişkiler**

- `Hasta` ve `Hemsire`, soyut `Kisi` sınıfından türer. Ortak alanlar (`ad_soyad`, `id`) ve ortak kural ("ad soyad boş olamaz") bir kez, `Kisi`'de yazılır. `Kisi`'nin kendi nesnesi oluşturulamaz.
- `Kopru`, PySide6'nın `QObject` sınıfından türer. QWebChannel yalnızca `QObject` nesnelerini sayfaya tanıtabilir. `+` ile gösterilen metotların hepsi `@Slot` olarak işaretlidir ve arayüzden çağrılır.
- `Kopru` bir `Veritabani` nesnesini kullanır ama onu kendisi oluşturmaz. Nesne dışarıdan, kurucuya verilir (`main.py`, testler). Bu yüzden ilişki toplama (aggregation) olarak çizildi. Testler aynı `Kopru` sınıfını geçici bir veritabanıyla çalıştırabilir.
- Giriş yapan hemşire `Kopru.aktif_hemsire` alanında tutulur. Oturum yoksa `None` olur.
- `Kopru`, `ArduinoSensor` ve `ArduinoCikis` nesnelerini kendisi oluşturur ve yok eder: `arduino_bagla` bir `SeriBaglanti` açıp ikisini aynı porta bağlar, `arduino_kes` alarmı kapatıp portu bırakır. Bu nesneler `Kopru` dışında yaşamadığı için ilişki bileşim (composition) olarak çizildi. Kart bağlı değilken iki alan da `None`'dır.
- `arduino_olcum` bir Qt sinyalidir ve sınıf düzeyinde tanımlanır. `ArduinoSensor` okuma thread'inde her ölçümü `_olcum_ilet` ile bu sinyale verir; Qt ölçümü arayüze ana thread üzerinden iletir. Geçersiz ölçümde değer `-1` olur. Aynı ölçüm `TakipYoneticisi`'ne de verilir; alarm açılırsa `sensor_alarmi` sinyali yayınlanır ([takip UML'i](takip.md)). `arduino_alarm` yalnızca LED ve buzzer komutunu karta iletir.
- `Kopru`, ekipteki diğer bilgisayarlarla uyarı paylaşmak için bir `OrtakUyariKanali` kullanır. Kanal `main.py`'de oluşturulup kurucuya verilir; `MEDISENSE_KANAL=kapali` ise `None`'dır. Bu yüzden ilişki toplama (aggregation) olarak çizildi. Arayüz `uyari_paylas` ile uyarının açıldığını ya da kapandığını bildirir; başka bilgisayardan gelen olay `_uzak_olay_ilet` ile `uzak_uyari` sinyaline, bağlantı durumu `kanal_durumu` sinyaline verilir. Uzaktan gelen uyarı yerel veritabanına yazılmaz; kaydı, uyarıyı açan bilgisayar tutar.
- `Veritabani`, tablo satırlarını `Hasta` ve `Hemsire` nesnelerine çevirir. Yatak ve uyarı satırları `sqlite3.Row` olarak döner, çünkü `Yatak` ve `Uyari` sınıfları Oğuz'un bölümündedir (`medisense/takip.py`).

**Tasarım kararları**

- *Kalıtım ve çok biçimlilik:* `Kisi.dogrula()` önce ortak kuralı denetler, sonra `_ek_kurallar()` metodunu çağırır. Bu metot `Kisi`'de soyuttur, her alt sınıf kendi kuralını yazar. `Hemsire` kullanıcı adının boş olmadığına, `Hasta` risk seviyesinin `dusuk`, `orta` ya da `yuksek` olduğuna bakar. Aynı çağrı nesnenin türüne göre farklı kuralı işletir.
- *Kurallar nesnede:* `dogrula()` nesne oluşturulurken (`__post_init__`) ve `Veritabani` kayıt yazmadan önce (`hasta_ekle`, `hasta_guncelle`, `hemsire_ekle`, `hemsire_guncelle`) çağrılır. Bir alan sonradan değiştirilse bile kurala uymayan kayıt veritabanına ulaşmaz. Şemadaki `CHECK` kısıtları ikinci bir güvencedir.
- *Kapsülleme:* Projedeki bütün SQL `Veritabani` içindedir. `Kopru` ve arayüz SQL yazmaz, yalnızca metot çağırır.
- *Tek bağlantı noktası:* `_baglan()` her işlemde yeni bağlantı açar, yabancı anahtar kontrolünü açar, işlem bitince kaydeder ya da hata olursa geri alır. Seri port thread'i de aynı nesneyi güvenle kullanabilir.
- *Hata çevirisi:* SQLite'ın `IntegrityError` hataları `_yatak_hatasi` ve `_hasta_hatasi` ile Türkçe mesajlı `ValueError`'a çevrilir. `Kopru` bu mesajı `{"ok": false, "mesaj": ...}` olarak arayüze iletir.
- *Parola:* `Hemsire` nesnesinde parola ya da özeti bulunmaz. Özet yalnızca veritabanında durur, modül düzeyindeki `sifre_hashle` ve `sifre_dogru_mu` fonksiyonlarıyla işlenir (PBKDF2-HMAC, rastgele tuz).
- *Veri sınıfları:* `Hasta` ve `Hemsire` `@dataclass` olarak yazıldı. `Kopru` bunları `asdict()` ile doğrudan JSON'a çevirir.

## 2. Sıra diyagramı: giriş

```mermaid
sequenceDiagram
    participant UI as MediSense.html
    participant K as Kopru
    participant DB as Veritabani
    participant S as SQLite

    UI->>K: giris("selin", parola)
    K->>DB: giris_dogrula("selin", parola)
    DB->>S: SELECT * FROM hemsire WHERE kullanici_adi = ?
    S-->>DB: satır ya da boş
    DB->>DB: sifre_dogru_mu(parola, sifre_hash)
    alt kullanıcı adı ve parola doğru
        DB-->>K: Hemsire
        K->>K: aktif_hemsire = hemsire
        K-->>UI: ok: true, veri: hemşire bilgisi
    else kullanıcı adı ya da parola yanlış
        DB-->>K: None
        K-->>UI: ok: false, "Kullanıcı adı veya parola hatalı."
    end
```

Kullanıcı adının mı parolanın mı yanlış olduğu söylenmez. İki durumda da aynı mesaj döner.

## 3. Sıra diyagramı: hastayı düzenlemek

Sunum sorusu: "Bir hastayı güncelledikten sonra değişikliğin kalıcı olduğunu nasıl gösterirsin?"

```mermaid
sequenceDiagram
    participant UI as MediSense.html
    participant K as Kopru
    participant DB as Veritabani
    participant S as SQLite

    UI->>K: hasta_kaydet(JSON: id, ad_soyad, yatak_id, risk_seviyesi)
    K->>K: _giris_yapildi_mi()
    K->>DB: hasta_getir(id)
    DB->>S: SELECT * FROM hasta WHERE id = ?
    S-->>DB: satır
    DB-->>K: Hasta
    K->>K: formdaki alanları nesneye yaz
    K->>DB: hasta_guncelle(hasta)
    DB->>S: UPDATE hasta SET ... WHERE id = ?
    alt kural ihlali, örneğin yatak dolu
        S-->>DB: IntegrityError
        DB-->>K: ValueError("Bu yatakta zaten yatan bir hasta var.")
        K-->>UI: ok: false, mesaj
    else başarılı
        S-->>DB: commit
        DB-->>K: True
        K-->>UI: ok: true, veri: güncel hasta
    end
```

Değişiklik `commit` ile dosyaya yazılır. Kalıcılığı `tests/test_kayit.py` içindeki `test_guncelleme_kalici` testi gösterir: hastayı günceller, veritabanını yeni bir bağlantıyla açar ve değişikliğin durduğunu doğrular. Arayüz duman testi de (`tests/arayuz_duman_testi.py`) sayfayı yeniden yükleyip aynı şeyi dener.
