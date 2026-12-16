# MediSense | Plan notları ve açık kararlar

Bu dosya OKU.md'deki planda eksik kalan noktaları toplar. **KARAR** ile işaretli maddeler ekipçe kesinleşmeden kod yazmaya başlamayın. **Öneri** ile işaretli maddeler değiştirilebilir. Bir maddeyi kesinleştirdiğinizde "Durum" satırını güncelleyin.

> Son güncelleme: 15 Aralık. Bu notlar mevcut kod (main.py, MediSense.html) incelenerek çıkarıldı.

---

## 0. Bugün (15 Aralık) bitmesi gerekenler

- [x] Sensör modeli HC-SR04 olarak kesinleşti (bkz. madde 3)
- [x] Python ↔ arayüz yöntemi: QWebChannel (bkz. madde 1)
- [x] Git deposu açık, üç üye ekli (bkz. madde 11)
- [ ] Madde 2'deki sınıf iskeletleri üzerinde anlaşılsın ve depoya konsun
- [ ] ieüLearn kapanış saati öğrenilsin

---

## 1. Python ile arayüz arasında köprü — KARAR

**Sorun:** `main.py` yalnızca HTML'i pencerede gösteriyor. Tüm veriler ve mantık `MediSense.html` içinde JavaScript'e sabit yazılmış (`tables` nesnesi). Uyarıyı yalnızca "Uyarıyı dene" düğmesi tetikliyor. "Üretilen arayüz kodu OOP katkısı sayılmaz" kuralı gereği sensör, kayıt ve alarm mantığının Python sınıflarında olması gerekiyor.

**Seçenekler:**

| | A) QWebChannel ile HTML'i korumak | B) Arayüzü Qt Widgets ile yeniden yazmak |
|---|---|---|
| Artı | Mevcut görünüm aynen kalır | Her şey Python'da, savunması kolay |
| Eksi | JS ↔ Python köprüsü öğrenilmeli | Ekranlar baştan yazılır, zaman alır |

**Öneri:** A. HTML yalnızca gösterim yapsın. Veri Python'dan JSON olarak gelsin, düğmeler Python metotlarını çağırsın. HTML içindeki `tables` sabit verisi kaldırılsın.

Durum: ☑ **QWebChannel seçildi** (16 Aralık, Arda; ekibe bildirilecek). Uygulama: `medisense/kopru.py` içindeki `Kopru` sınıfı, `main.py` içinde `pencere_olustur()`. JS tarafı kanal üzerinden `kopru` nesnesini kullanır; her metot `{"ok": true, "veri": ...}` ya da `{"ok": false, "mesaj": "..."}` JSON metni döndürür. Sayfa tarayıcıda açılırsa (Qt yoksa) örnek verilerle çalışmaya devam eder. Yeni metot gerekiyorsa `Kopru`'ya `@Slot` olarak eklenir.

---

## 2. Ortak arayüz sözleşmesi — KARAR

Üç kişi 16–17 Aralık'ta ayrı yazacak. 18 Aralık'ta parçaların birleşebilmesi için sınıf adları ve metot imzaları önceden sabitlenmeli. Aşağıdaki iskelet **öneri**dir. Kabul edilince `medisense/` paketine boş gövdelerle konulsun.

```python
# --- Mert: sensör (medisense/sensor.py) ---
class SensorKaynagi(ABC):              # ortak taban sınıf
    yatak_id: str
    def oku(self) -> Olcum: ...         # Olcum(mesafe_cm: float | None, zaman: datetime, gecerli: bool)
    def baglanti_var_mi(self) -> bool: ...

class ArduinoSensor(SensorKaynagi): ...    # gerçek HC-SR04, seri port
class SimuleSensor(SensorKaynagi): ...     # elle / senaryo ile tetiklenir
class ArduinoCikis:                         # LED + buzzer komutları
    def alarm_ac(self, yatak_id: str) -> None: ...
    def alarm_kapat(self, yatak_id: str) -> None: ...

# --- Arda: kayıtlar (medisense/kayit.py) ---
class Hasta:   hasta_no, ad, ...
class Hemsire: hemsire_id, ad, dahili, vardiya, ...
class Veritabani:                       # SQLite erişimi tek yerden
    def hasta_ekle/guncelle/sil/listele(...): ...
    def hemsire_ekle/guncelle/sil/listele(...): ...
    def giris_dogrula(kullanici: str, parola: str) -> Hemsire | None: ...

# --- Oğuz: yatak, uyarı, müdahale (medisense/takip.py) ---
class Yatak:  yatak_id ("201/A"), oda, hasta, hemsire, durum: YatakDurumu
class Uyari:  uyari_id, yatak_id, baslangic, mudahale, hemsire_id
              def sure_sn(self) -> int | None: ...
              def degerlendirme(self, hizli_sn: int, kritik_sn: int) -> str: ...  # "hizli" | "gec" | "kritik"
class TakipYoneticisi:
    def olcum_geldi(self, yatak_id: str, olcum: Olcum) -> None: ...   # durum makinesini işletir
    def mudahale_edildi(self, yatak_id: str, hemsire_id: int) -> None: ...
    def aktif_uyarilar(self) -> list[Uyari]: ...
```

**Akış:** `SensorKaynagi.oku()` → `TakipYoneticisi.olcum_geldi()` → (alarm başlarsa) `Veritabani`'na uyarı kaydı + `ArduinoCikis.alarm_ac()` + arayüze bildirim.

Durum: ☐ iskelet kabul edilmedi

---

## 3. Sensör modeli

Mert, Arduino UNO ile HC-SR04 ultrasonik sensörü denedi. Yatak çıkış eşiği ve ölçüm filtresi henüz kesinleşmedi.

---

## 4. Alarm durum makinesi — Öneri (Oğuz)

```
İZLENİYOR ──(mesafe > eşik, N ölçüm boyunca)──▶ ALARM
ALARM ──(hasta geri döndü)──▶ ALARM            # kilitli: kendiliğinden kapanmaz
ALARM ──(Müdahale edildi)──▶ İZLENİYOR         # uyarı kaydı kapanır, süre yazılır
herhangi ──(geçersiz okuma, N ölçüm)──▶ ARIZA
herhangi ──(heartbeat gelmedi, T sn)──▶ BAĞLANTI YOK
BOŞ: hasta atanmamış yatak, alarm üretmez
```

Belirlenecek sayılar (sensör seçildikten sonra deneyle):
- Eşik mesafesi: ☐ … cm
- Alarm için art arda gereken ölçüm sayısı (N): ☐ … (titreşim filtresi)
- Ölçüm aralığı: ☐ … ms

Kurallar:
- Bir yatakta açık uyarı varken yeni uyarı kaydı **açılmaz**. Böylece tek olay için tek kayıt olur (demo madde 3).
- ARIZA ve BAĞLANTI YOK ekranda İZLENİYOR'dan **farklı** görünmeli (demo madde 5).
- Bu sınıf simüle sensörle birim testine çok uygun. `tests/test_takip.py` önerilir.

---

## 4b. Müdahale süresi değerlendirmesi — Öneri (Oğuz)

Arayüz prototipinde (MediSense.html) uygulandı. Gerçek uygulamada bu mantık Python'da `Uyari` sınıfında olmalı, arayüz yalnızca sonucu göstermeli.

| Grup | Süre (varsayılan) | Ekranda |
|---|---|---|
| Hızlı | 0–15 sn | Yeşil |
| Geç | 16–45 sn | Sarı |
| Kritik | 45 sn sonrası | Kırmızı, "Tüm hemşirelere iletildi" |

- Süre, uyarının başladığı andan "Müdahale edildi"ye basılana kadar geçen süredir. Hasta yatağa geri dönse de sayaç durmaz (madde 4'teki kilit kuralı).
- İki eşik Ayarlar'dan değiştirilebilir. **Karar:** veritabanındaki `ayar` tablosunda (`hizli_sn`, `kritik_sn`) kalıcı tutulur; kayıt yoksa 15 / 45 sn kullanılır. Yalnızca **yönetici** değiştirebilir (madde 10). Sınırlar: hızlı 5–120 sn, kritik 10–300 sn, hızlı < kritik. Metotlar: `Veritabani.esikleri_getir()` / `esikleri_kaydet()`, köprüde `esikler()` / `esikleri_kaydet()`. ☑
- Alarm sürerken ekranda canlı sayaç, hedefe kalan süre ve o anki grup görünür.
- Müdahale kaydedilince grup uyarı geçmişine yazılır. Genel bakışta hedef sürede müdahale oranı ve grupların dağılımı gösterilir.
- "Kritik" grubunda başka hemşirelere bildirim gidecek mi? **Karar: evet**, ekip uyarı kanalıyla (`medisense/ortak_kanal.py`). Uyarıyı açan bilgisayar, kritik eşik aşılıp hâlâ müdahale yoksa kanala **bir kez** `"kritik"` mesajı gönderir. Diğer bilgisayarlarda alarm kritik seviyede görünür, uyarı sesi çalar ve "kritik süre aşıldı, müdahale bekleniyor" bildirimi çıkar. Müdahale edilince her yerde kapanır. ☑
- Birim testi önerisi: 15, 16, 45, 46 sn sınır değerleri.

## 4c. Müdahale sonucu: hasta neden kalktı? — Öneri (Oğuz + Arda)

Arayüz prototipinde uygulandı. "Müdahale edildi"ye basınca alarm hemen kapanır ve süre **o anda** kaydedilir. Ardından "Ne oldu?" penceresi açılır. Formu doldurmak müdahale süresini etkilemez.

| Kod | Ekranda |
|---|---|
| `tuvalet` | Tuvalete gitmek istedi |
| `su` | Su içmek / eşya almak |
| `yuruyus` | Yürümek / hareket |
| `huzursuz` | Huzursuz / kafa karışıklığı |
| `dusme` | Düştü. Ek alanlar: yaralanma (yok / hafif / ciddi), hekime bildirildi mi |
| `yanlis` | Yanlış alarm (hasta yataktaydı) |
| `diger` | Diğer. **Karar:** not zorunlu ☑ |

- Not alanı isteğe bağlı, en fazla 200 karakter. **"Diğer" seçilince not zorunludur**: not yazılmadan Kaydet düğmesi açılmaz, `Veritabani.sonuc_kaydet` da boş notu reddeder.
- "Sonra gir" ile pencere kapatılabilir. Sonucu girilmeyen kayıt geçmişte **Sonuç gir** düğmesiyle tamamlanır. Genel bakışta eksik sayısı görünür.
- Genel bakışta "Yataktan kalkma nedenleri" dağılımı var. Düşmeler kırmızı.
- `yanlis` sayısı sensör eşiğini ayarlamak için kullanılabilir (madde 4).
- Python: `Uyari` sınıfına `sonuc`, `yaralanma`, `hekime_bildirildi`, `not_` alanları ve `sonuc_kaydet(...)` metodu. Kodlar bir `Enum` olsun.
- Gerçek hasta verisi girilmeyecek. Not alanına demo sırasında kimlik bilgisi yazılmasın.

Şemaya eklenecek sütunlar (madde 9, `uyari` tablosu):

```sql
  sonuc TEXT CHECK (sonuc IN ('tuvalet','su','yuruyus','huzursuz','dusme','yanlis','diger')),  -- NULL = girilmedi
  yaralanma TEXT CHECK (yaralanma IN ('yok','hafif','ciddi')),   -- yalnızca sonuc='dusme'
  hekime_bildirildi INTEGER NOT NULL DEFAULT 0,
  not_metni TEXT
```

## 5. Arıza ile hasta yokluğunu ayırmak — Mert

HC-SR04 yankı gelmezse zaman aşımında 0 ya da çok büyük değer döndürür. Bu değer "hasta yok" ile karışmamalı.
- Geçerli aralık dışı okumalar (ör. 0 veya > 400 cm) `gecerli=False` olarak işaretlensin.
- Art arda N geçersiz okuma → ARIZA durumu.

---

## 6. Arduino ↔ PC seri protokolü — Öneri (Mert)

[Kart yazılımı ve test adımları](arduino/README.md) bu öneriyi uygular. Uygulama kartı Python'dan bağlar: `Kopru.arduino_bagla` portu açar, ölçümler `arduino_olcum` sinyaliyle arayüze gider, `arduino_alarm` A1/A0 gönderir.

- Baud: 9600, satır sonu `\n`, düz metin.
- Arduino → PC:
  - `D,<mesafe_cm>` — ölçüm (geçersizse `D,-1`)
  - `H` — heartbeat, her 1 sn
- PC → Arduino:
  - `A1` — LED + buzzer aç
  - `A0` — LED + buzzer kapat (Müdahale edildi'ye basılınca)
- PC, T sn (öneri: 3 sn) boyunca hiçbir satır almazsa BAĞLANTI YOK durumuna geçer (USB çekilme testi).
- Arduino tarafı yalnızca ölçer ve komut uygular. Karar mantığı Python'da kalır (OOP katkısı için).
- `.ino` dosyası depoda `arduino/medisense/medisense.ino` yolunda tutulsun.
- `pyserial` requirements.txt'e eklendi.

---

## 7. Aynı anda birden fazla alarm — Oğuz

HTML'deki uyarı bandı tek ve 201/A'ya sabit yazılmış. İki yatak aynı anda alarm verirse:
- Öneri: bant aktif uyarıları liste olarak göstersin, en eski üstte. Her satırın kendi "Müdahale edildi" düğmesi olsun.

---

## 8. Simülasyon — Mert

- Öneri: diğer beş yatak **elle tetiklenebilsin** (ayarlarda ya da yatak penceresinde "Hastayı kaldır / geri koy" düğmesi). Sunumda rastgele alarm istenmez.
- Kart takılı değilken üst çubukta açıkça "Simülasyon" yazmalı (demo madde 5).

---

## 9. SQLite şeması — Uygulandı (Arda)

Şemanın kendisi `sql/sema.sql` dosyasında, bütün sorgular `medisense/kayit.py` içindeki `Veritabani` sınıfında. Ayrıntılı sütunlar için şema dosyasına bakın.

```
hemsire: id, ad_soyad, kullanici_adi UNIQUE, sifre_hash ("tuz$hash"), dahili, vardiya,
         rol (hemsire|yonetici)                                         (madde 10)
yatak:   id, oda_no, yatak_no, sensor_id, hemsire_id -> hemsire     UNIQUE (oda_no, yatak_no)
hasta:   id, ad_soyad, yatak_id -> yatak, risk_seviyesi (dusuk|orta|yuksek),
         yatis_tarihi, taburcu_tarihi (NULL = yatıyor)
uyari:   id, hasta_id -> hasta, yatak_id -> yatak, olusma_zamani,
         durum (bekliyor|mudahale_edildi), hemsire_id -> hemsire, mudahale_zamani,
         sonuc, yaralanma, hekime_bildirildi, not_metni                (madde 4c)
ayar:    anahtar PRIMARY KEY, deger      hizli_sn, kritik_sn           (madde 4b)
```

- Veritabanı dosyası OneDrive dışında: `%LOCALAPPDATA%\MediSense\hastane.db`. `MEDISENSE_DB` ortam değişkeniyle değiştirilebilir. WAL kullanılmıyor.
- `PRAGMA foreign_keys = ON` her bağlantıda açılıyor. Her metot kendi bağlantısını açıp kapattığı için seri port thread'i de güvenle kullanabilir.
- Yatak kimliği sayı. Arayüzdeki "201 / A" etiketi `oda_no` ve `yatak_no` sütunlarından oluşuyor, `yatak_bul("201", "A")` ile id'ye çevriliyor. Madde 2'deki `Yatak.yatak_id: str` buna göre uyarlanmalı (Oğuz).
- Bir yatakta aynı anda tek hasta ve tek bekleyen uyarı olabilir. Bunu kısmi UNIQUE index'ler veritabanı düzeyinde sağlıyor.
- Açık uyarısı olan hasta: **silinemez** (uyarı kaydı olan hiçbir hasta silinemez, taburcu edilir). Bekleyen uyarısı olan hasta taburcu da edilemez, **yatağı da değiştirilemez** (uyarı eski yatakta açık kalırdı). Önce müdahale kaydı girilmelidir. **Karar** ☑
- Uygulama yeniden açıldığında açık uyarılar `bekleyen_uyarilar()` ile geri yükleniyor (19 Aralık testi).
- Örnek veri: `py -3.14 seed.py` veritabanını sıfırlayıp HTML'deki sahte kayıtları ekler. Demo kullanıcılar `selin` ve `emre`, parola `demo1234`.

**`Veritabani` metotları (diğer bölümler için):**

- Hemşire: `hemsire_ekle`, `hemsire_getir`, `hemsireleri_listele`, `hemsire_guncelle`, `sifre_degistir`, `hemsire_sil`, `giris_dogrula(kullanici_adi, sifre) -> Hemsire | None`
- Yatak (`sqlite3.Row` döner): `yatak_ekle`, `yatak_getir`, `yatak_bul`, `yataklari_listele` (yatan hasta ve hemşire adıyla), `yatak_guncelle`, `yatak_sil`
- Hasta: `hasta_ekle`, `hasta_getir`, `hastalari_listele(sadece_yatanlar=True)`, `yataktaki_hasta`, `hasta_guncelle`, `taburcu_et`, `hasta_sil`
- Uyarı (`sqlite3.Row` döner): `uyari_olustur(yatak_id) -> id | None` (bekleyen varsa onun id'si, boş yatakta `None`), `bekleyen_uyarilar()` (en eski üstte), `mudahale_edildi(uyari_id, hemsire_id)`, `sonuc_kaydet(...)`, `uyari_getir`, `uyari_gecmisi(limit)`. Satırlarda `oda_no`, `yatak_no`, `hasta_ad`, `hemsire_ad` ve müdahale süresi `sure_sn` de bulunur.
- Ayar: `ayar_getir`, `ayar_kaydet`, `esikleri_getir() -> (hizli_sn, kritik_sn)`, `esikleri_kaydet(hizli_sn, kritik_sn)`
- Hatalı işlemler (aynı kullanıcı adı, dolu yatak, kullanımdaki kaydı silme...) Türkçe mesajlı `ValueError` verir; arayüz bu mesajı doğrudan gösterebilir.

---

## 10. Giriş sistemi — Arda

19 Aralık'ta "yanlış giriş" testi var ama mantığı tanımlı değil.
- Parola düz metin saklanmasın: `hashlib.pbkdf2_hmac` + tuz (ek paket gerekmez).
- Yanlış girişte açık ve genel bir mesaj gösterilsin ("Kullanıcı adı veya parola hatalı").
- Rol gerekli mi (hemşire / yönetici)? **Karar: evet**, `hemsire.rol` sütunu (`hemsire` | `yonetici`). ☑
  - Yönetici: hemşire ekler, siler, herkesin bilgisini ve rolünü değiştirir, müdahale süresi eşiklerini değiştirir.
  - Hemşire: hasta kayıtları ve uyarılar üzerinde tam yetkili; hemşire listesinde yalnızca kendi bilgilerini (ad, kullanıcı adı, dahili, vardiya, parola) düzenler, kendi rolünü değiştiremez.
  - Sistemde en az bir yönetici kalır: son yönetici silinemez, hemşireye düşürülemez. İlk eklenen hemşire otomatik yönetici olur.
  - Rol sütunu olmayan eski veritabanları açılışta güncellenir (veriler korunur, ilk hemşire yönetici olur). Demo: `selin` yönetici, `emre` hemşire.
- Örnek kullanıcı ve parola README'de yazsın, gerçek bilgi kullanılmasın.

---

## 11. Depo ve katkı kanıtı

- Depo: https://github.com/Ardatezcan12/S3_G11_HastaYatakUyari (dal: `master`). Üç üye de ortak çalışan olarak ekli: Ardatezcan12, mwerrtt, oguzkaan35.
- 15 Aralık itibarıyla depoda yalnızca Arda'nın 2 commit'i var. Mert ve Oğuz'un commit'i yok. Katkı kanıtı için herkes kendi bölümünü kendi hesabından, küçük ve düzenli commit'lerle göndersin.
- Depo **herkese açık**. Gerçek hasta bilgisi, gerçek parola ve kişisel e-posta gibi bilgiler commit'lenmesin.
- Önerilen yapı:
  ```
  main.py
  medisense/  sensor.py  kayit.py  takip.py  arayuz.py
  arduino/medisense/medisense.ino
  sql/sema.sql
  tests/
  docs/uml/
  ui/MediSense.html
  ```
- `.gitignore`: `.venv/`, `__pycache__/`, `*.db`, `.idea/`

---

## 12. Teslim paketi içeriği — kontrol listesi

- [ ] Kaynak kod (Python + .ino)
- [ ] SQL belgesi (şema + örnek veri)
- [ ] Her üyenin UML'i
- [ ] README (kurulum, çalıştırma, örnek giriş bilgileri)
- [ ] Yapay zekâ beyanı (OKU.md'deki taslak + Claude beyanı korunacak)
- [ ] Ekran görüntüleri
- [ ] Katkı kanıtı (son commit'ten sonra)
- [ ] `MediSense-GUI.zip` deneme paketi teslime **girmez**

---

## 13. Takvim riskleri

- ieüLearn kapanış saati bilinmiyor. Öğrenilince 20 Aralık'taki işler öne çekilsin.
- 18 Aralık'taki entegrasyonda sorun çıkarsa 19 Aralık'taki testler ve prova sıkışır. Öneri: 17 Aralık akşamı madde 2'deki arayüzlerle **simüle sensörlü** bir uçtan uca deneme yapılsın. Böylece 18 Aralık yalnızca Arduino ve Windows denemesine kalır.
- PySide6 WebEngine kurulumu büyük. Başka bilgisayardaki deneme 20 Aralık'a bırakılmasın, 18 Aralık'ta bir kez denensin.
