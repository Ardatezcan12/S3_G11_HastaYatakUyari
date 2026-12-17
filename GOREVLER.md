# MediSense görev listesi

17 Aralık 2026 · S3 G11

Oğuz takip katmanını köprüye bağladı: hastanın yataktan kalktığına artık Python’daki `TakipYoneticisi` karar veriyor. Bu sürümü 201/A’da gerçek kartla denedik. Alarm, kırmızı LED ve buzzer birlikte çalıştı, USB çekilince ekranda **Bağlantı yok** göründü. İki bilgisayarlı provada uyarı iki taraftan da açılıp kapandı. Sırada tekrar eden alarm denemesi, Windows denemesi ve teslim belgeleri var.

## Birlikte yapacaklarımız

- [x] **Mert ve Arda** — İki bilgisayarla prova yaptık. Bir bilgisayarda açılan uyarı diğerinde de göründü ve iki taraftan da müdahale edilip kapatılabildi.
- [ ] **Mert ve Arda** — Uygulamayı yeniden açınca Uyarı geçmişi’nde müdahaleyi yapan hemşirenin adının (ör. Emre) göründüğünü kontrol edelim.
- [x] **Oğuz ve Mert** — Takip kodu bağlandıktan sonra 201/A testini gerçek sensörle tekrarladık. Hasta kalkınca alarm, LED ve buzzer çalıştı; USB çekilince **Bağlantı yok** göründü, takınca ölçüm geri geldi.
- [ ] **Mert ve Oğuz** — Aynı yatakta tekrar eden alarmı ve hasta geri döndüğünde alarmın açık kaldığını iki bilgisayarlı provada da kontrol edelim.
- [ ] **Hepimiz** — Windows bilgisayarda Arduino bağlantısını ve uygulamanın başka bir bilgisayarda kurulup çalışmasını deneyelim.
- [ ] **Hepimiz** — ieüLearn’de teslimin tam olarak saat kaçta kapandığını kontrol edelim.

## Mert Mustafa Arısoy

### Sensör ve Arduino

- [x] HC-SR04’ü, iki LED’i ve buzzer’ı UNO’ya bağladım. [Devre şemasını ve bağlantı adımlarını](arduino/README.md) hazırladım.
- [x] [Sensör kodunda](medisense/sensor.py) gerçek karttan ve simülasyondan gelen ölçümleri aynı biçimde okuyabiliyorum. Geçersiz ölçümleri ayrıca işaretliyorum.
- [x] Qt penceresindeki **Arduino bağla** düğmesiyle kartın seri portunu açabiliyorum. Tarayıcıdan da 201/A için masa testi yapılabiliyor.
- [x] Gerçek sensörle alarmı tetikledim. Uygulamadaki uyarı, kırmızı LED ve buzzer birlikte çalıştı.
- [x] Masa testinde 20 cm ve 25 cm eşiklerini ve 3 saniyelik bekleme süresini doğruladım.
- [x] USB’yi çıkarıp yeniden taktım. Uygulama kartla tekrar bağlantı kurdu.
- [x] Kart bağlı olmadan açıldığında üst çubukta **Simülasyon** görünüyor. Ayarlar ekranından masa testi seçilebiliyor.
- [x] Uyarıların açıldığını, kapandığını ve kritik süreyi aştığını diğer bilgisayarlara ileten [ortak kanalı](medisense/ortak_kanal.py) ekledim.
- [x] [Sensör testlerini](tests/test_sensor.py), [kartla deneme betiğini](arduino/sensor_dene.py) ve [UML çizimini](docs/uml/sensor.md) hazırladım.
- [x] [Arduino rehberini](arduino/README.md) ve sensör UML açıklamasını güncelledim.
- [x] Uygulamanın 24 ekranını açıklamalarıyla belgeledim ve sunumu hazırladım.
- [x] README’ye kişisel yapay zekâ kullanım beyanımı ekledim.
- [x] Takip katmanı bağlandıktan sonra 201/A’yı gerçek kartla yeniden denedim.
- [x] [Arduino rehberini](arduino/README.md) ve [sensör UML’ini](docs/uml/sensor.md) yeni akışa göre güncelledim: ölçüm köprüden `TakipYoneticisi`’ne gidiyor, alarm `sensor_alarmi` sinyaliyle arayüze geliyor.
- [x] Değişen ekranları yeniden alıp `ekran_goruntuleri.pdf` (28 sayfa) ve `sunum.pdf` (10 slayt) dosyalarını güncelledim. Arduino bağlıyken, sensör uyarısı, **Bağlantı yok** ve **Sensör arızası** ekranlarını ekledim.
- [x] Oğuz’un değişikliğinden sonra veritabanından gelen **Genel bakış** ve **Uyarı geçmişi** ekranlarını yeniden aldım. İki PDF de son sürüme göre güncel.
- [ ] Teslim günü son commit’ten sonra commit sayfalarını ve Contributors grafiğini `commit_gecmisi.pdf` dosyasında birleştireceğim. Üç teslim belgemi Arda’ya ileteceğim.
- [ ] Sunumda `SensorKaynagi` kalıtımını, gerçek ölçümle simülasyonun nasıl ayrıldığını, okuma thread’ini, ortak uyarı kanalını ve USB kesilince ekranda ne değiştiğini göstereceğim.

Testte önce 1 saniye boyunca en fazla 20 cm, ardından 3 saniye boyunca en az 25 cm ölçülmesini bekliyoruz. Bu değerler [`takip.py`](medisense/takip.py) içinde. Sensörün yataktaki yeri kesinleşince mesafeleri o konumda yeniden denememiz gerekiyor.

## Arda Tezcan

### Kayıtlar, giriş ve teslim paketi

- [x] [Hasta ve hemşire kayıtlarını](medisense/kayit.py) SQLite’a bağladım. Ekleme, düzenleme ve silme işlemleri uygulama kapandıktan sonra da korunuyor.
- [x] Giriş ekranını ve kullanıcı rollerini ekledim. Hemşireleri ve müdahale süresi hedeflerini yönetici düzenleyebiliyor. Hedefler veritabanında saklanıyor.
- [x] Açık uyarılar uygulama yeniden açıldığında geri geliyor. Müdahale edilene kadar hastayı silme, taburcu etme ve başka yatağa taşıma işlemleri engelleniyor.
- [x] Müdahale sonucunu, yaralanma bilgisini, hekime bildirim durumunu ve notları kayda ekledim.
- [x] [SQL belgesini](docs/SQL_belgesi.md), [örnek verileri](sql/ornek_veri.sql), [UML çizimini](docs/uml/kayit_ve_kopru.md) ve [kurulum rehberini](README.md) hazırladım.
- [ ] Klasörleri ve [PLAN.md](PLAN.md) dosyasının 12. bölümündeki teslim listesini karşılaştıracağım. Eski deneme paketini teslim dosyasına eklemeyeceğim.
- [ ] Sunumda bir hasta kaydını güncelleyip uygulamayı yeniden açarak değişikliğin korunduğunu göstereceğim.

## Oğuz Kaan Kutal

### Yatak takibi ve müdahale

- [x] [Uyari sınıfında](medisense/takip.py) müdahale süresini hesapladım. Hızlı, geç ve kritik ayrımı için [sınır değerlerini](tests/test_takip.py) test ettim.
- [x] Yatak sınıfını ve durum testlerini ana dala birleştirdim.
- [x] Yataktan çıkış kararını arayüzdeki `usbSample` işlevinden Python’daki `TakipYoneticisi` sınıfına taşıdım ve köprüye bağladım. Sensör arızası ile bağlantı kesintisi ekranda ayrı görünüyor. `usbSample` yalnızca tarayıcıdaki önizlemede karar veriyor.
- [x] Aynı yatakta ikinci uyarı açılmadığını, kısa hareketin alarm vermediğini ve alarmın hasta dönse de müdahaleye kadar sürdüğünü [Python testleriyle](tests/test_takip.py) doğruladım.
- [x] Müdahale sonucunu `Uyari` sınıfına bağladım. Genel bakış ve geçmiş ekranları kayıtları veritabanından alıyor.
- [x] Takip bölümünün [UML çizimini](docs/uml/takip.md), birleşik [sınıf diyagramını](sinif_diyagrami.pdf), README açıklamasını ve yapay zekâ kullanım beyanımı hazırladım.
- [x] Değişen ekranları Mert’e bildirdim. Genel bakış ekranı yeniden çekildi.
- [ ] Sunumda hastanın geri dönmesiyle hemşirenin müdahalesi arasındaki farkı ve sayacın ne zaman durduğunu anlatacağım.

## Arayüzde çalışan özellikler

- [x] Aynı anda birkaç uyarı açıldığında en eskisi üstte görünüyor.
- [x] Kritik süre aşılınca ekibe bir kez yardım çağrısı gidiyor.
- [x] **Müdahale edildi** düğmesine basınca sayaç duruyor. **Ne oldu?** formunu doldurmak süreyi uzatmıyor. **Diğer** seçilirse not yazmak gerekiyor.

## Son prova ve teslim

| Gün | Birlikte kontrol edeceğimiz işler |
|---|---|
| 18 Aralık | Başka bir Windows bilgisayarda kurulum yapıp Arduino, arayüz ve veritabanını birlikte deneyelim. |
| 19 Aralık | İki bilgisayarla uyarı açıp kapatalım. Yanlış giriş, bağlantı kesintisi, tekrar eden uyarı ve yeniden açılış senaryolarını deneyip sunum provası yapalım. |
| Teslimden önce | Son sürümü çalıştıralım. Yapay zekâ kullanım beyanını gözden geçirip son commit’ten sonra katkı kanıtlarını alalım ve teslim paketini kontrol edelim. |
