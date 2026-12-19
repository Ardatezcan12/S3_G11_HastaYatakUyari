# MediSense | Hasta yatak uyarı sistemi

MBP 207 · S3 G11 dönem projesi. Yataktan kalkan hastayı HC-SR04 ultrasonik sensörle algılar, hemşireyi ekranda ve Arduino üzerindeki LED ve buzzer ile uyarır, müdahale süresini ve sonucunu kaydeder.

> Bu bir ders projesidir. **Gerçek hasta bilgisi girmeyin.** Veritabanındaki bütün kayıtlar uydurmadır.

Depo: https://github.com/Ardatezcan12/S3_G11_HastaYatakUyari

Ekip içi plan ve görevler: [OKU.md](OKU.md) · [PLAN.md](PLAN.md) · [GOREVLER.md](GOREVLER.md)

## Gereksinimler

- Windows 10 veya 11
- Python 3.12, 3.13 ya da 3.14 ([python.org](https://www.python.org/downloads/) kurulumu, `py` başlatıcısıyla birlikte)
- İnternet bağlantısı: ilk kurulumda paketleri indirmek için gerekir. Uygulama açıkken uyarıların ekipteki diğer bilgisayarlara gitmesi için de kullanılır (ortak kanal, aşağıda). İnternet yoksa uygulama yerel olarak çalışmaya devam eder.
- İsteğe bağlı: Arduino UNO, HC-SR04 sensör, LED ve buzzer ([kurulum](arduino/README.md))

Python paketleri `requirements.txt` dosyasında: PySide6 (arayüz penceresi), pyserial (Arduino seri bağlantısı) ve certifi (ekip uyarı kanalının HTTPS bağlantısı). Sanal ortam daha önce kurulduysa yeni paket için bir kez `pip install -r requirements.txt` çalıştırın.

## Çalıştırma: baslat.bat

Proje klasöründeki **`baslat.bat`** dosyasına çift tıklayın. Dosya sırayla şunları yapar:

1. Sanal ortam yoksa `%LOCALAPPDATA%\MediSense\venv` altında oluşturur ve paketleri kurar. İlk açılış birkaç dakika sürebilir. Python sırayla `py -3.14`, `py -3.13`, `py -3.12` ile aranır; `py` başlatıcısı yoksa PATH'teki `python` sürümü 3.12–3.14 arasındaysa kullanılır. Paket kurulumu yarıda kalırsa sanal ortam silinir, bir sonraki açılışta kurulum baştan denenir.
2. Veritabanı yoksa `seed.py` ile örnek verileri ekler.
3. `main.py` ile uygulamayı açar. Hata olursa pencere kapanmadan mesajı gösterir.

Sanal ortam ve veritabanı bilerek OneDrive dışında tutulur. OneDrive eşitlemesi SQLite dosyasını bozabilir.

Sanal ortam bir kez kurulunca hangi Python ile kurulduysa onu kullanır. Python'u kaldırıp başka bir sürüm kurduysanız `%LOCALAPPDATA%\MediSense\venv` klasörünü silin; `baslat.bat` yeni sürümle yeniden kurar. Veritabanı bu işlemden etkilenmez.

### Elle çalıştırma (PyCharm veya terminal)

Proje kökünde:

```powershell
py -3.14 -m venv .venv      # ya da py -3.13 / py -3.12
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python seed.py
.venv\Scripts\python main.py
```

`seed.py` veritabanını **sıfırlar**: var olan kayıtlar silinir ve örnek veriler yeniden eklenir. Demodan önce temiz başlangıç için kullanılabilir.

## Demo girişleri

Uygulama açılınca giriş penceresi gelir. Giriş yapmadan devam edilemez.

| Kullanıcı adı | Parola | Hemşire | Rol | Sorumlu olduğu yataklar |
|---|---|---|---|---|
| `selin` | `demo1234` | Selin Y. (dahili 152) | Yönetici | 201/A, 201/B, 203/A, 203/B |
| `emre` | `demo1234` | Emre D. (dahili 153) | Hemşire | 202/A, 202/B |

Yönetici hemşire ekler, siler, rol verir ve Ayarlar'daki müdahale süresi eşiklerini değiştirir (eşikler veritabanında kalıcıdır). Hemşire hasta kayıtlarını ve uyarıları yönetir, hemşire listesinde yalnızca kendi bilgilerini düzenler.

Bunlar demo bilgileridir, gerçek bir parola değildir. Parolalar veritabanında düz metin olarak değil, tuzlu PBKDF2 özeti olarak saklanır. Yanlış girişte yalnızca "Kullanıcı adı veya parola hatalı" mesajı görünür.

Örnek veride 201/A yatağında müdahale bekleyen bir uyarı vardır. Uygulama açılınca bu uyarı ekrana gelir. **Müdahale edildi** ile kapatılır, ardından gelen "Ne oldu?" penceresi doldurulur ya da sonraya bırakılır.

## Veritabanı

- Dosya: `%LOCALAPPDATA%\MediSense\hastane.db`. Başka bir yol için `MEDISENSE_DB` ortam değişkeni kullanılır.
- Şema: [sql/sema.sql](sql/sema.sql). Tablolar: `hemsire`, `yatak`, `hasta`, `uyari`, `ayar`.
- Teslim dosyaları: [veritabani.sql](veritabani.sql) (şema, örnek veri ve temel sorgular tek dosyada) ve [hastane.db](hastane.db) (örnek verilerle hazır veritabanı).
- Örnek veri: [sql/ornek_veri.sql](sql/ornek_veri.sql). Tabloların, kuralların ve örnek sorguların açıklaması: [docs/SQL_belgesi.md](docs/SQL_belgesi.md).
- Bütün sorgular `medisense/kayit.py` içindeki `Veritabani` sınıfındadır. Arayüz veritabanına doğrudan erişmez.
- Hasta ve hemşire ekleme, düzenleme, silme; giriş; uyarı, müdahale ve sonuç kayıtları kalıcıdır. Uygulama kapatılıp açıldığında kayıtlar ve müdahale bekleyen uyarılar geri gelir.
- Uyarı kaydı olan hasta silinemez, geçmiş kaybolmasın diye.

## Mimari

```
MediSense.html  (görünüm, JavaScript)
      │  QWebChannel: "kopru" nesnesi, JSON metinleri
      │  ▲ sinyaller: arduino_olcum, uzak_uyari, kanal_durumu
      ▼  │
medisense/kopru.py   Kopru   (arayüzün çağırdığı metotlar)
      │                                   │                                   │
      ▼                                   ▼                                   ▼
medisense/kayit.py + modeller.py          medisense/sensor.py                 medisense/ortak_kanal.py
Veritabani, Kisi, Hasta, Hemsire          ArduinoSensor, ArduinoCikis,        OrtakUyariKanali
      │                                   SeriBaglanti                        │
      ▼                                   ▼                                   ▼
SQLite (hastane.db)                       Arduino UNO (USB seri port)         ntfy.sh (internet)
```

- `main.py` pencereyi açar, `Kopru` nesnesini sayfaya bağlar.
- `Kopru` metotları `{"ok": true, "veri": ...}` ya da `{"ok": false, "mesaj": "..."}` biçiminde JSON döndürür.
- `MediSense.html` tarayıcıda doğrudan açılırsa köprü olmadığı için yerleşik örnek verilerle çalışır, hiçbir şey kaydetmez.
- Arduino Python'dan bağlanır. Arayüzdeki **Arduino bağla** düğmesi `Kopru.arduino_bagla` metodunu çağırır, port açılır ve `ArduinoSensor` ölçümleri ayrı bir thread'de okur. Her ölçüm `arduino_olcum` sinyaliyle arayüze gider. Alarm açılınca `Kopru.arduino_alarm` karttaki LED ve buzzer'ı açar ya da kapatır. Pencere kapanınca `arduino_kes` alarmı kapatır ve portu bırakır. Ayrıntılar: [arduino/README.md](arduino/README.md).
- Uyarılar ekipteki diğer bilgisayarlara da gider (`medisense/ortak_kanal.py`, ücretsiz ntfy.sh servisi üzerinden). Bir bilgisayarda açılan uyarı, uygulaması açık olan herkeste çalar. Herhangi birinde **Müdahale edildi**'ye basılınca hepsinde kapanır. Arayüz `Kopru.uyari_paylas` ile gönderir, başkalarından gelenler `uzak_uyari` sinyaliyle gelir. Uzaktan gelen uyarı yerel veritabanına yazılmaz; kaydı, uyarıyı açan bilgisayar tutar. İnternetsiz demo için kanal `MEDISENSE_KANAL=kapali` ortam değişkeniyle kapatılır (PowerShell: `$env:MEDISENSE_KANAL = "kapali"`, ardından uygulamayı aynı pencereden başlatın).
- Alarm kararını `medisense/takip.py` içindeki `TakipYoneticisi` verir. Hasta önce 1 sn yatakta görülür (20 cm ve altı), sonra 3 sn boyunca 25 cm ve üstü ölçülürse uyarı açılır ve `sensor_alarmi` sinyaliyle arayüze gider. Uyarı yalnızca **Müdahale edildi** ile kapanır, hasta geri dönse de sürer. Geçersiz ölçüm "Sensör arızası", veri kesilmesi "Bağlantı yok" olarak ayrı görünür. Ayrıntılar: [docs/uml/takip.md](docs/uml/takip.md).
- **Uyarı geçmişi** ve **Genel bakış** veritabanındaki son 50 müdahaleyi gösterir. Süreyi ve hızlı / geç / kritik ayrımını `Uyari` sınıfı hesaplar, "Ne oldu?" formunun kurallarını da o denetler.

## Testler

```powershell
.venv\Scripts\python -m unittest discover -s tests -p "test_*.py"
.venv\Scripts\python tests\arayuz_duman_testi.py
```

Testler geçici bir veritabanı kullanır, asıl `hastane.db` dosyasına dokunmaz. Duman testi uygulamayı görünmez bir pencerede açıp köprüyü gerçek sayfa üzerinden dener.

## Klasörler

| Yol | İçerik |
|---|---|
| `main.py`, `baslat.bat` | Uygulamayı başlatır |
| `MediSense.html` | Arayüz |
| `medisense/` | Python paketi: `modeller.py` (Kisi, Hasta, Hemsire), `kayit.py` (veritabanı erişimi), `kopru.py` (arayüz köprüsü), `sensor.py` (Arduino ve simülasyon), `ortak_kanal.py` (ekiple uyarı paylaşımı), `takip.py` (yatak takibi, alarm kararı, müdahale süresi ve sonucu) |
| `sql/sema.sql` | Veritabanı şeması |
| `sql/ornek_veri.sql` | Örnek veri, SQL `INSERT` olarak |
| `seed.py` | Aynı örnek veriyi veritabanına ekleyen betik |
| `docs/` | [SQL belgesi](docs/SQL_belgesi.md) ve UML çizimleri: [kayıtlar ve köprü](docs/uml/kayit_ve_kopru.md), [sensör](docs/uml/sensor.md), [takip](docs/uml/takip.md) |
| `sinif_diyagrami.pdf` | Üç bölümün birleşik sınıf diyagramı |
| `tests/` | Birim ve duman testleri |
| `arduino/` | Arduino yazılımı, devre şeması ve donanım testi |

## Ekip

| Üye | GitHub | Bölüm | Görevler | Teslim dosyaları |
|---|---|---|---|---|
| Mert Mustafa Arısoy | [mwerrtt](https://github.com/mwerrtt) | Arduino, sensör, arayüz ve sunum | Arduino haberleşmesi, sensör sınıfları ve kalıtım, simülasyon, bağlantı kesintileri ve geçersiz ölçümler, ortak uyarı kanalı | `ekran_goruntuleri.pdf`, `sunum.pdf` veya `sunum.pptx`, `commit_gecmisi.pdf` |
| Arda Tezcan | [Ardatezcan12](https://github.com/Ardatezcan12) | Veritabanı, kullanıcı yönetimi ve teslim paketi | SQLite ve tablo ilişkileri, foreign key ve veri bütünlüğü, hasta ve hemşire CRUD, kullanıcı doğrulama ve parola saklama, yetkilendirme, veri kalıcılığı | `README.md`, `veritabani.sql`, `hastane.db`, kod, teslim ZIP'i |
| Oğuz Kaan Kutal | [oguzkaan35](https://github.com/oguzkaan35) | Yatak takibi, alarm yönetimi ve müdahale sistemi | Yatak ve uyarı sınıfları, alarm durumlarının yönetimi, müdahale süresi hesaplama, kritik eşikler, tekrarlayan alarm kontrolü | `medisense/takip.py`, `tests/test_takip.py`, `sinif_diyagrami.pdf` |

## Yapay Zekâ Kullanım Beyanı

### Mert Mustafa Arısoy

Proje görsellerini ve animasyonlarını hazırlarken Gemini Nano Banana Pro 3 ve Veo kullandım. MediSense’in arayüzünü ve kullanıcı deneyimini tasarlarken, görevleri planlarken ve çalışma takvimini oluştururken GPT-6.3 Astra’dan destek aldım.

Arduino ile MediSense arayüzü arasındaki iletişimi sağlayan Python köprüsünü kurarken Claude Opus 5.5 High’dan destek aldım. Projenin diğer bölümlerinde ise Claude’u yalnızca takıldığım bazı noktalarda kullandım.

ChatGPT ve Codex’ten arayüz prototipi (`MediSense.html`), uyarı sesleri, Arduino prototip yazılımı, devre şeması ve donanım testleri için destek aldım. Projeyi incelerken hataların tespitinde ve test sonuçlarının yorumlanmasında da bu araçlardan yararlandım. Ekran görüntülerini ve proje belgelerini Codex ve Claude Code desteğiyle hazırladım. Sunumun son hâlini (`sunum.pptx` ve `sunum.pdf`: yerleşim, çizimler ve animasyonlar) ve `commit_gecmisi.pdf` dosyasını Claude Code (Claude Opus 5.5) ile hazırladım. Sunumdaki yatak, sensör ve kalkan görselleri uygulamanın kendi görselleridir; diğer çizimler sunum için üretildi.

### Arda Tezcan

Projenin bana ait bölümlerini geliştirirken Claude ve Claude Code (Claude Opus 5.5, Claude Sonnet 5.5) kullandım. SQLite veritabanı katmanı, model sınıfları, kullanıcı girişi ve yetkilendirme ile Python–arayüz köprüsünün kodunun yazılmasında yoğun şekilde destek aldım.

Testlerin yazılması, hataların bulunup düzeltilmesi (ortak uyarılarda müdahale eden hemşirenin yanlış kaydedilmesi dahil), `veritabani.sql` ve `hastane.db` dosyalarının hazırlanması, README, SQL belgesi ve UML diyagramı ile Git ve GitHub işlemlerinde de bu araçlardan yararlandım. Bunlar dışında bir yapay zekâ aracı kullanmadım.

### Oğuz Kaan Kutal

Projenin bana ait bölümünü geliştirirken Claude (Claude Opus 5.5) kullandım. `medisense/takip.py` içindeki `Uyari`, `Yatak` ve `TakipYoneticisi` sınıfları ile `tests/test_takip.py` testlerinde destek aldım: Claude'un önerdiği kodu projeye ekledim, testlerini bilgisayarımda çalıştırdım.

Takip sınıflarının köprüye (`medisense/kopru.py`) ve arayüze (`MediSense.html`) bağlanması, geçmiş ekranının veritabanına bağlanması ve bunların testleri Claude tarafından hazırlandı. UML çizimleri, `sinif_diyagrami.pdf`, README açıklamaları, hata ayıklama ile Git ve GitHub adımlarında da Claude'dan destek aldım.
