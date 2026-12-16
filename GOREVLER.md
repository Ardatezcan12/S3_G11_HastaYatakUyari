# MediSense | Görev listesi

Herkes kendi bölümünü işaretlesin. Biten maddeyi `[x]` yapıp aynı commit'te gönderin. Ayrıntılar parantez içindeki PLAN.md maddelerinde.

> Son güncelleme: 15 Aralık akşamı.

**Durum özeti:** Arduino yazılımı, devre şeması ve arayüz prototipi hazır. Arayüzde sensör bağlantısı, müdahale süresi ve müdahale sonucu kaydı (Ne oldu?) çalışıyor. Ancak hepsi tarayıcıdaki JavaScript'te. **Python sınıflarının hiçbiri yazılmadı.** Üretilen arayüz kodu OOP katkısı sayılmadığı için not alacak kısım hâlâ önümüzde.

---

## Ortak (15 Aralık, bu akşam)

- [x] Python ↔ arayüz yöntemi: QWebChannel. Köprü `medisense/kopru.py` (madde 1)
- [ ] Sınıf iskeleti kabul edilsin ve `medisense/` paketine boş gövdelerle konsun (madde 2)
- [ ] ieüLearn kapanış saati öğrenilsin (madde 13)
- [x] Açık kararlar (17 Aralık, ayrıntı PLAN.md'de):
  - [x] Kritik eşik aşılınca başka hemşirelere bildirim gidiyor: ekip kanalıyla bir kez "kritik" çağrısı (madde 4b)
  - [x] Müdahale süresi eşikleri veritabanında `ayar` tablosunda kalıcı, yalnızca yönetici değiştirir (madde 4b)
  - [x] "Diğer" seçilince not zorunlu (madde 4c)
  - [x] Açık uyarısı olan hasta silinemez, taburcu edilemez, yatağı değiştirilemez; önce müdahale (madde 9)
  - [x] Hemşire / yönetici rolü var: yönetici hemşireleri ve eşikleri yönetir (madde 10)

---

## Mert Mustafa Arısoy: sensör, Arduino, simülasyon

Dosya: `medisense/sensor.py`

- [x] Arduino yazılımı `arduino/medisense/medisense.ino` (D, H, A1/A0 protokolü)
- [x] Devre şeması ve `arduino/README.md`
- [x] Buzzer aktif tip olduğu için sabit akımla sürülüyor
- [x] Tarayıcıdan seri bağlantı ve 201/A masa testi (yedek demo)
- [ ] **Hata:** Hasta yataktan kalkınca buzzer ötmüyor. Kart `A1` ile doğrudan ötüyor, yani uygulama `A1` göndermiyor olabilir. Ekranda alarm çıkıyor mu, kırmızı LED yanıyor mu, kontrol edilecek.
- [x] `SensorKaynagi` taban sınıfı ve `Olcum` veri sınıfı (madde 2)
- [x] `ArduinoSensor`: pyserial ile `D,<cm>` ve `H` okur, 3 sn veri gelmezse BAĞLANTI YOK, USB çekilip takılınca yeniden bağlanır (madde 6)
- [x] `ArduinoCikis`: `A1` / `A0` gönderir. Kart yeniden başlarsa açık alarmı tekrar gönderir. Kartla denendi.
- [x] `SimuleSensor`: diğer 5 yatak için elle tetiklenen ölçüm (madde 8)
- [x] Geçersiz okuma (`D,-1`, 2–400 cm dışı) `gecerli=False` olarak işaretleniyor. ARIZA kararını takip katmanı verir (madde 5).
- [x] `tests/test_sensor.py` (27 test, kart gerekmez) ve kartla deneme betiği `arduino/sensor_dene.py`
- [x] Sensörü uygulamaya bağlamak: `Kopru.arduino_bagla` / `arduino_kes` / `arduino_alarm` ve `arduino_olcum` sinyali. Qt penceresinde **Arduino bağla** artık çalışıyor. Testler `tests/test_kopru.py` içinde.
- [x] Ekip uyarı kanalı: uyarı açılınca/kapanınca ntfy.sh üzerinden herkese iletiliyor (`medisense/ortak_kanal.py`, `tests/test_ortak_kanal.py`)
- [ ] Hasta kalktı kararı şimdilik arayüzde (`usbSample`); `TakipYoneticisi`'ne taşınacak (Oğuz)
- [ ] Eşik mesafesi, art arda ölçüm sayısı (N) ve ölçüm aralığı deneyle belirlensin (madde 4)
- [ ] Kart takılı değilken üst çubukta "Simülasyon" yazsın
- [ ] Ayarlar ekranı
- [x] Kendi bölümünün UML'i: `docs/uml/sensor.md`
- [ ] Sunum sorusu: "Gerçek sensörle simülasyonu nasıl ayırıyorsunuz, USB çekilince ekranda ne görünüyor?"

---

## Arda Tezcan: hasta ve hemşire kayıtları, veritabanı, giriş

Dosyalar: `medisense/kayit.py`, `sql/sema.sql`

- [x] `Hasta`, `Hemsire` sınıfları (madde 2)
- [x] `Veritabani`: hasta ve hemşire için ekle / güncelle / sil / listele (yatak ve uyarı metotları da var, bkz. PLAN madde 9)
- [x] SQLite şeması: `hemsire`, `hasta`, `yatak`, `uyari` (madde 9). Her bağlantıda `PRAGMA foreign_keys = ON`.
- [x] `uyari` tablosuna müdahale sonucu sütunları: `sonuc`, `yaralanma`, `hekime_bildirildi`, `not_metni` (madde 4c)
- [x] Uygulama yeniden açılınca açık uyarılar geri yüklensin: `bekleyen_uyarilar()` açılışta köprü üzerinden arayüze geliyor.
- [x] Giriş: `giris_dogrula`, parola `hashlib.pbkdf2_hmac` + tuz ile saklansın. Yanlış girişte "Kullanıcı adı veya parola hatalı" (madde 10).
- [x] Örnek kullanıcı ve parola README'de. Gerçek bilgi kullanılmasın.
- [x] Hasta ve hemşire ekranlarındaki ekle / düzenle / sil gerçekten kaydetsin (`Kopru` üzerinden veritabanına yazılıyor)
- [x] SQL belgesi: şema + örnek veri. `docs/SQL_belgesi.md`, şema `sql/sema.sql`, örnek veri `sql/ornek_veri.sql` (aynısı `seed.py` ile).
- [ ] Depo düzeni: `.gitignore` hazır, `medisense/`, `sql/`, `tests/` açıldı. Klasör yapısının geri kalanı (madde 11) kaldı.
- [ ] Son paket kontrolü (madde 12)
- [x] Kendi bölümünün UML'i ve README'si (`docs/uml/kayit_ve_kopru.md`, `README.md`)
- [ ] Sunum sorusu: "Bir hastayı güncelledikten sonra değişikliğin kalıcı olduğunu nasıl gösterirsin?" (yardımcı: `tests/test_kayit.py` içindeki `test_guncelleme_kalici`)

---

## Oğuz Kaan Kutal: yatak, uyarı, müdahale süresi ve sonucu

Dosyalar: `medisense/takip.py`, `tests/test_takip.py`

- [ ] `Yatak`, `Uyari`, `TakipYoneticisi` sınıfları (madde 2)
- [ ] Alarm durum makinesi: İZLENİYOR → ALARM (kilitli) → müdahale, ayrıca ARIZA ve BAĞLANTI YOK (madde 4)
- [ ] Açık uyarı varken aynı yatak için ikinci kayıt açılmasın
- [ ] `Uyari.sure_sn()` ve `degerlendirme(hizli_sn, kritik_sn)`: hızlı / geç / kritik (madde 4b)
- [ ] `Uyari.sonuc_kaydet(...)`: neden (`Enum`), düşmede yaralanma ve hekime bildirim, not. Süre müdahale anında kaydedilir, form süreyi etkilemez (madde 4c).
- [ ] Aynı anda birden fazla alarm, en eski üstte (madde 7)
- [ ] Birim testleri: 15 / 16 / 45 / 46 sn sınırları, kilitli alarm, tek olay tek kayıt
- [ ] Canlı takip, genel bakış, yatak ve geçmiş ekranları Python'dan gelen veriyi göstersin
- [ ] Ekran görüntüleri
- [ ] Kendi bölümünün UML'i ve README'si
- [ ] Sunum sorusu: "Hasta geri döndüğünde alarm neden açık kalıyor, müdahale süresi nasıl takip ediliyor?"

---

## Takvim

| Gün | İş |
|---|---|
| 16–17 Aralık | Herkes kendi sınıflarını yazar. 17 akşamı simüle sensörle uçtan uca deneme. |
| 18 Aralık | Windows'ta arayüz + veritabanı + Arduino birlikte denenir. Başka bilgisayarda kurulum bir kez denenir. |
| 19 Aralık | Bağlantı kesilmesi, tekrar eden uyarı, yanlış giriş, CRUD, yeniden açma testleri. Sunum provası. |
| 20 Aralık | Son deneme, yapay zekâ beyanı, katkı kanıtı, teslim. |
