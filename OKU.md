# MediSense | MBP 207 · S3 G11

> **Kendi görevlerin için [GOREVLER.md](GOREVLER.md) dosyasına bak.** Ayrıntılar ve açık kararlar PLAN.md'de.
>
> **Önce PLAN.md'yi okuyun.** Planda eksik kalan noktalar ve ekipçe verilmesi gereken kararlar orada. Python–arayüz köprüsü QWebChannel olarak kesinleşti. Ortak sınıf iskeleti hâlâ kabul bekliyor (PLAN madde 2).

Kurulum, çalıştırma ve demo girişleri için [README.md](README.md) dosyasına bakın. PySide6 penceresi SQLite veritabanına bağlıdır: giriş parolayla yapılır, hasta, hemşire, uyarı ve müdahale kayıtları kalıcıdır. [Arduino yazılımı ve seri bağlantı testi](arduino/README.md) ayrı çalışır. Teslim ZIP’i değildir. Gerçek hasta verisi girmeyin.

## Tarayıcıda 201/A yakınlık testi

1. Arduino seri monitörünü ve aynı portu kullanan sekmeleri kapatın. MediSense.html dosyasını masaüstü Chrome veya Edge ile açın.
2. **Arduino bağla** düğmesinden UNO'nun USB seri portunu seçin. 201/A yanında canlı mesafeyi kontrol edin.
3. Sensörün önüne 10–15 cm mesafede düz bir nesne koyun. Arka arkaya iki geçerli ölçüm 20 cm veya altında olduğunda yakınlık alarmı başlar. Ekrandaki alarmı **Müdahale edildi** ile kapatın. Yeni denemeden önce nesneyi iki geçerli ölçüm boyunca 20 cm dışına çıkarın.
4. Bu testte yaklaşma uyarı üretir. Nihai yatak çıkışı akışı ayrıca geliştirilecektir. Diğer yataklar simülasyonda kalır.

Tarayıcı, depodaki Arduino yazılımına A1 ve A0 komutlarını gönderir. Eski yakınlık demosunun yankı süresi ve LED bilgisi içeren satırlarını da okuyabilir. Eski demoda donanım uzaklaşınca kendi kendine susar. PySide6 penceresinde de **Arduino bağla** çalışır: Qt WebEngine Web Serial desteklemediği için port Python köprüsüyle (`Kopru.arduino_bagla`) açılır ve kart otomatik bulunur. Aynı anda tarayıcıda ya da seri monitörde açık bırakmayın; iki program aynı portu okursa veri bozulur.

## Ekip uyarı kanalı

Bir bilgisayarda açılan uyarı, uygulaması açık olan herkeste çalar. Herhangi birinde **Müdahale edildi**'ye basılınca hepsinde kapanır. Ekip farklı yerlerde olduğu için uyarılar internet üzerinden ücretsiz [ntfy.sh](https://ntfy.sh) servisiyle gider; hesap gerekmez (`medisense/ortak_kanal.py`).

- Yalnızca uyarılar ortaktır. Hasta, hemşire ve geçmiş kayıtları herkesin kendi bilgisayarında kalır.
- Uyarının veritabanı kaydı onu açan bilgisayarda tutulur. Başkasının müdahalesi de o kayda yazılır, ancak kayıtta o bilgisayarda giriş yapmış hemşire görünür; ekrandaki geçmişte müdahale edenin adı yazar.
- Kanal adı depoda yazılıdır ve depo herkese açıktır. Kanala yalnızca yatak anahtarı ("201A") ve hemşire adı gider, hasta adı gitmez. Gerçek veri girmeyin.
- İnternet yoksa uygulama tek başına çalışmaya devam eder, bağlantı gelince kendisi yeniden bağlanır.
- Kanalı kapatmak için uygulamayı `MEDISENSE_KANAL=kapali` ortam değişkeniyle başlatın.
- Bir uyarı kritik eşiği (varsayılan 45 sn) aşıp hâlâ müdahale edilmemişse, onu açan bilgisayar kanala bir kez **kritik** çağrısı gönderir. Diğer bilgisayarlarda alarm kritik olarak görünür ve "kritik süre aşıldı, müdahale bekleniyor" bildirimi çıkar.

## Windows ve PyCharm

En kolayı `baslat.bat` dosyasına çift tıklamaktır. Python 3.12, 3.13 ya da 3.14 gerekir. İlk açılışta sanal ortamı kurar ve örnek verileri ekler. PyCharm ile elle çalıştırma adımları [README.md](README.md) dosyasında.

Önce giriş penceresi açılır. Demo kullanıcıları `selin` ve `emre`, parola `demo1234`. Giriş yapınca canlı takip ekranı açılır. 201/A yatağında müdahale bekleyen örnek uyarı ekrana gelir. Ses seviyesini kontrol edip Uyarıyı dene düğmesine basın. 201 / A kartı ve zemin renk değiştirir. Müdahale edildi düğmesi uyarıyı ve sesi durdurur. Ayarlar'dan hareketi azaltabilir ve sesi kapatabilirsiniz.

## Önerilen iş bölümü

| Üye | Kendisinin yazıp savunacağı OOP bölümü | Diğer sorumluluklar |
|---|---|---|
| Mert Mustafa Arısoy | Sensör okuma ve simülasyon | HC-SR04 ultrasonik sensör, LED, buzzer, Arduino bağlantısı, ayarlar, donanım demosu |
| Arda Tezcan | Hasta ve hemşire kayıtları | SQLite ve SQL belgesi, giriş ve kişi ekranları, depo ve son paket kontrolü |
| Oğuz Kaan Kutal | Yatak atamaları, uyarı ve müdahale süresi | Canlı takip, genel bakış, yatak ve geçmiş ekranları, ekran görüntüleri |

Her üye kendi bölümünün UML ve README bilgilerini güncellesin, kendi hesabından düzenli commit atsın ve sunumda kendi bölümünü anlatsın. Arayüz prototipinin kaynağını beyan edin. Üretilen arayüz kodu bireysel OOP katkısı sayılmaz.

## Çalışma takvimi

- 15 Aralık — Sensör modelini ve ieüLearn kapanış saatini doğrulayın. Görevleri kesinleştirin.
- 16–17 Aralık — Her üye kendi OOP bölümünü bağımsız yazsın. Örnek verilerle ekranları değerlendirin.
- 18 Aralık — Windows'ta ekran, veritabanı ve Arduino bağlantısını birlikte deneyin.
- 19 Aralık — Bağlantı kesilmesi, tekrar eden uyarı, yanlış giriş, CRUD ve uygulamayı yeniden açma testleri yapın. Sunum provası yapın.
- 20 Aralık — Son kodu başka bilgisayarda deneyin. Yükleme günü son commit'ten sonra katkı kanıtını alın. Learn daha erken kapanıyorsa takvimi öne çekin.

## Demo kontrolü

1. Bir yatak için HC-SR04 ultrasonik mesafe sensörünün önünde bir nesneyle hastayı temsil edin. Maket gerekmiyor. Diğer beş yatak simüle edilebilir.
2. Nesneyi çekin. LED, buzzer, bilgisayar sesi, doğru yatak kartı ve oda bilgisi birlikte kontrol edilsin.
3. Nesneyi geri koyun. Hemşire onayından önce alarm sürmeli. Tek olay için mükerrer kayıt olmamalı.
4. Müdahale edildi düğmesine basın. Işık ve seslerin kapanmasını, zaman ve sürenin tek kayda yazılmasını kontrol edin.
5. Uygulamayı kart olmadan başlatın. Simülasyon ekranda açıkça belirtilmeli. Sensör arızası normal izleme gibi görünmemeli.

## Sunum provası

- Mert — Gerçek sensör ile simülasyonu nasıl ayırıyorsunuz? USB kesildiğinde ekranda ne görünüyor?
- Arda — Bir hastayı güncelledikten sonra değişikliğin kalıcı olduğunu nasıl gösterirsiniz?
- Oğuz — Hasta geri döndüğünde alarmın neden açık kaldığını ve müdahale süresinin nasıl takip edildiğini gösterir misin?

## Yapay zekâ beyanı için taslak

OpenAI ChatGPT/Codex ile arayüz prototipi, Blender ile yatak görseli, örnek ekran içerikleri, uyarı sesi, iş bölümü ve test planı hazırlandı. Kullanılan gerçek dosyaları ve sonradan alınan destekleri teslim öncesinde ekleyin. Önceki README taslağındaki Claude beyanını koruyun. Codex, Arduino prototip yazılımının ve bağlantı şemasının hazırlanmasında, donanım testlerinde de kullanıldı. Arduino için yapay zekâ kullanımına ilişkin açık bir hüküm bulunmadığından ders sorumlusuyla netleştirin.

## Arayüzü deneme

MediSense.html dosyası çevrimdışı çalışır. Bu dosyayı Chrome veya Edge ile doğrudan açabilirsiniz. Tarayıcıda Python köprüsü olmadığı için sayfa yerleşik örnek verilerle çalışır ve hiçbir şey kaydetmez. Python sürümü aynı dosyayı PySide6 Qt WebEngine penceresinde gösterir. Veriler QWebChannel köprüsüyle (`medisense/kopru.py`) veritabanından gelir. Arduino bağlantısı tarayıcıda Web Serial ile, Qt penceresinde Python köprüsüyle kurulur.

Tüm servis görünümü başlangıçta açıktır. Hastalarım, canlı takipte giriş yapan hemşirenin sorumlu olduğu yatakları gösterir: `selin` ile dört yatak (203/A boş), `emre` ile iki yatak. Tarayıcıda açılan sayfada Selin Y. görünür. Kat planında diğer yataklar soluk görünür. Bir yatağa tıklayarak bilgi penceresini açabilirsiniz. Sağ üstteki düğmeyle tema değişir. 201/A yatağında alarmı deneyin ve Müdahale edildi ile kapatın.
