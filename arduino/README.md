# MediSense Arduino prototipi

MediSense bir ders prototipidir. UNO, HC-SR04 ölçümlerini USB üzerinden gönderir. Alarmı uygulama başlatır ve hemşire müdahaleyi kaydettiğinde kapatır.

## Qt uygulamasında 201/A deneyi

1. Kartta [MediSense yazılımı](medisense/medisense.ino) yüklüyken Arduino IDE’nin seri monitörünü ve portu kullanan diğer uygulamaları kapatın.
2. [Kurulum adımlarını](../README.md) izleyip uygulamayı başlatın. Tek bilgisayarda prova yapacaksanız uygulamayı açmadan önce PowerShell’de `$env:MEDISENSE_KANAL="kapali"` komutunu çalıştırın ve aynı pencereden devam edin.
3. **Arduino bağla** düğmesine basıp bağlantı durumunu kontrol edin. Qt penceresi, [Python köprüsü](../medisense/kopru.py) üzerinden kartla haberleşir. 201/A için mesafenin değiştiğini kontrol edin.
4. Ayarlar ekranında **201/A · Masa testi** seçimini kontrol edin. Aşağıdaki iki denemede de yankı alınamazsa bekleme süresi sıfırlanır.

| Deneme | Başlangıçta en az 1 saniye | Ardından en az 3 saniye |
|---|---|---|
| Yatak çıkışı | 20 cm veya daha yakın | 25 cm veya daha uzak |
| Yaklaşma | 25 cm veya daha uzak | 20 cm veya daha yakın |

Önce ikinci konumda bir saniye bekleyip geri dönün. Alarm açılmamalı. Tekrarda üç saniyeyi geçin. Ekrandaki uyarıyı, kırmızı LED’i ve buzzer’ı birlikte kontrol edin. Nesne geri geldiğinde uyarı açık kalmalı. **Müdahale edildi** düğmesiyle uyarıyı kapatın. USB’yi çıkarıp yeniden taktığınızda mesafenin güncellendiğini kontrol edin.

**Uyarıyı dene** düğmesi arayüzü göstermek içindir. Masa deneyi, gerçek yatakta dönme ile yataktan çıkmayı güvenilir biçimde ayırt ettiğimizi göstermez.

## UNO bağlantıları

![MediSense UNO, HC-SR04, iki LED ve buzzer bağlantı şeması](MediSense-Devre.png)

[Şemayı SVG olarak aç](MediSense-Devre.svg)

Şemada delik numaraları soldan sağa artar. Aynı numaradaki A–E delikleri kendi aralarında, F–J delikleri de kendi aralarında bağlıdır. Ortadaki kanal bu iki grubu ayırır. Örneğin D8 kablosu C8’e, sensörün ECHO kablosu F8’e gider.

Buzzer’ın artı bacağı A12, eksi bacağı A15 üzerindedir. C8 ile A12 arasındaki seri direnç B8–B12’ye takılır. E15, G9 üzerinden ortak toprağa gider. Şemadaki **R** bu direnci gösterir. Değeri henüz doğrulanmadı. LED'ler için çizimde 330 Ω örnek alınmıştır.


| Bileşen | Pin |
|---|---|
| HC-SR04 | TRIG D9, ECHO D10, VCC 5V, GND ortak |
| Yeşil LED | D6, ayrı seri direnç |
| Kırmızı LED | D7, ayrı seri direnç |
| Buzzer | D8, test devresindeki seri direnç üzerinden, eksi uç ortak GND |

Kabloları değiştirirken USB ve harici beslemeyi çıkarın. Buzzer aktif tiptir: sabit HIGH ile en yüksek sesi verir, bu yüzden yazılım `tone()` kullanmaz. Akım değeri doğrulanmadı. Seri direnci çıkarmayın.

## Arduino IDE ile kartı ayrı deneme

1. Arduino IDE'de [medisense.ino](medisense/medisense.ino) dosyasını açıp UNO ve doğru portu seçin. Karta yükleyin.
2. Seri monitörü 9600 baud, yeni satır (LF veya CRLF) ile açın. Portun açılması kartı sıfırlayabilir.
3. Yaklaşık 100 ms arayla santimetre cinsinden `D,12.7` gibi satırlar ve saniyede bir `H` bekleyin. 2–400 cm dışındaki değerler ve yankı zaman aşımı `D,-1` üretir. Bu satır yatak çıkışı anlamına gelmez.
4. `A1` gönderin. Kırmızı LED yanar ve buzzer üçlü bip çalar. Nesneyi hareket ettirmek veya tekrar `A1` göndermek alarmı sıfırlamaz.
5. `A0` gönderin. Buzzer ve kırmızı LED kapanır. Yeşil LED yalnızca alarm kapalıyken son ölçüm geçerliyse yanar. Hasta varlığını belirtmez.
6. Başka bir program portu açmadan önce seri monitörü kapatın.

Kart yeniden başlarsa alarm kapalı başlar. Uygulama bağlandığında açık uyarı durumunu tekrar göndermelidir. Kart komutlara ayrı bir onay satırı döndürmez. Fiziksel ses ve ışıklar gözle kontrol edilir.
