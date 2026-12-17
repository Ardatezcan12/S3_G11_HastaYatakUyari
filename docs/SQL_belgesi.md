# MediSense | SQL belgesi

MBP 207 · S3 G11 · Hazırlayan: Arda Tezcan

Bu belge MediSense veritabanının şemasını, kurallarını ve örnek verilerini anlatır. Veritabanı SQLite'tır. Bütün sorgular `medisense/kayit.py` içindeki `Veritabani` sınıfından çalıştırılır.

| Dosya | İçerik |
|---|---|
| [`sql/sema.sql`](../sql/sema.sql) | Tablolar ve indeksler. Uygulama her açılışta bu dosyayı çalıştırır. |
| [`sql/ornek_veri.sql`](../sql/ornek_veri.sql) | Örnek kayıtlar, `INSERT` ifadeleri olarak |
| [`seed.py`](../seed.py) | Aynı örnek kayıtları `Veritabani` metotlarıyla ekleyen betik |

> Örnek kayıtların hepsi uydurmadır. Gerçek hasta bilgisi kullanılmamıştır.

## 1. Tablolar ve ilişkiler

```mermaid
erDiagram
    hemsire ||--o{ yatak : "sorumlu"
    yatak   ||--o{ hasta : "yatar"
    hasta   ||--o{ uyari : "için"
    yatak   ||--o{ uyari : "nerede"
    hemsire ||--o{ uyari : "müdahale eden"

    hemsire {
        INTEGER id PK
        TEXT ad_soyad
        TEXT kullanici_adi UK
        TEXT sifre_hash
        TEXT dahili
        TEXT vardiya
        TEXT rol
    }
    ayar {
        TEXT anahtar PK
        TEXT deger
    }
    yatak {
        INTEGER id PK
        TEXT oda_no
        TEXT yatak_no
        TEXT sensor_id
        INTEGER hemsire_id FK
    }
    hasta {
        INTEGER id PK
        TEXT ad_soyad
        INTEGER yatak_id FK
        TEXT risk_seviyesi
        TEXT yatis_tarihi
        TEXT taburcu_tarihi
    }
    uyari {
        INTEGER id PK
        INTEGER hasta_id FK
        INTEGER yatak_id FK
        TEXT olusma_zamani
        TEXT durum
        INTEGER hemsire_id FK
        TEXT mudahale_zamani
        TEXT sonuc
        TEXT yaralanma
        INTEGER hekime_bildirildi
        TEXT not_metni
    }
```

### hemsire

Sisteme giriş yapan nöbetçi hemşireler.

| Sütun | Tür | Kural | Açıklama |
|---|---|---|---|
| `id` | INTEGER | PK | |
| `ad_soyad` | TEXT | NOT NULL | |
| `kullanici_adi` | TEXT | NOT NULL, UNIQUE | Giriş adı |
| `sifre_hash` | TEXT | NOT NULL | `tuz$özet`, PBKDF2-HMAC. Parola düz metin saklanmaz. |
| `dahili` | TEXT | | Telefon dahilisi |
| `vardiya` | TEXT | | Örn. "Gündüz" |
| `rol` | TEXT | NOT NULL, varsayılan `hemsire` | `hemsire` ya da `yonetici`. Yönetici hemşire kayıtlarını ve eşikleri değiştirir. |

### yatak

Arayüzde "201 / A" olarak görünen yataklar.

| Sütun | Tür | Kural | Açıklama |
|---|---|---|---|
| `id` | INTEGER | PK | |
| `oda_no` | TEXT | NOT NULL | |
| `yatak_no` | TEXT | NOT NULL | `(oda_no, yatak_no)` UNIQUE |
| `sensor_id` | TEXT | | `arduino-1` gerçek sensör, `sim-...` simülasyon |
| `hemsire_id` | INTEGER | FK → `hemsire` | Sorumlu hemşire, boş olabilir |

### hasta

| Sütun | Tür | Kural | Açıklama |
|---|---|---|---|
| `id` | INTEGER | PK | |
| `ad_soyad` | TEXT | NOT NULL | |
| `yatak_id` | INTEGER | FK → `yatak` | |
| `risk_seviyesi` | TEXT | NOT NULL, varsayılan `orta` | `dusuk`, `orta` ya da `yuksek` |
| `yatis_tarihi` | TEXT | NOT NULL | ISO 8601 |
| `taburcu_tarihi` | TEXT | | `NULL` ise hasta hâlâ yatıyor |

### uyari

Yatak çıkış uyarıları ve müdahale kayıtları.

| Sütun | Tür | Kural | Açıklama |
|---|---|---|---|
| `id` | INTEGER | PK | |
| `hasta_id` | INTEGER | NOT NULL, FK → `hasta` | |
| `yatak_id` | INTEGER | NOT NULL, FK → `yatak` | |
| `olusma_zamani` | TEXT | NOT NULL | Alarmın başladığı an |
| `durum` | TEXT | NOT NULL, varsayılan `bekliyor` | `bekliyor` ya da `mudahale_edildi` |
| `hemsire_id` | INTEGER | FK → `hemsire` | Müdahale eden hemşire |
| `mudahale_zamani` | TEXT | | "Müdahale edildi"ye basılan an |
| `sonuc` | TEXT | | "Ne oldu?" formu: `tuvalet`, `su`, `yuruyus`, `huzursuz`, `dusme`, `yanlis`, `diger`. `NULL` = girilmedi |
| `yaralanma` | TEXT | | `yok`, `hafif`, `ciddi`. Yalnızca düşmede |
| `hekime_bildirildi` | INTEGER | NOT NULL, 0 ya da 1 | |
| `not_metni` | TEXT | en fazla 200 karakter | |

Müdahale süresi ayrı bir sütunda tutulmaz. Sorgu sırasında iki zamanın farkı olarak hesaplanır (bkz. bölüm 4).

### ayar

Uygulama ayarları, anahtar-değer olarak. Diğer tablolara bağlı değildir.

| Sütun | Tür | Kural | Açıklama |
|---|---|---|---|
| `anahtar` | TEXT | PK | `hizli_sn` ya da `kritik_sn` |
| `deger` | TEXT | NOT NULL | Müdahale süresi eşiği, saniye. Kayıt yoksa 15 ve 45 kullanılır. |

## 2. Veri bütünlüğü kuralları

**Veritabanı düzeyinde:**

- Bütün tarihler ISO 8601 metindir: `2026-12-18T10:24:11`.
- Yabancı anahtarlar her bağlantıda `PRAGMA foreign_keys = ON` ile açılır (`Veritabani._baglan`).
- `CHECK` kısıtları risk seviyesi, uyarı durumu, sonuç, yaralanma, hekime bildirim ve not uzunluğu değerlerini sınırlar.
- Bir yatakta aynı anda tek hasta yatabilir:
  ```sql
  CREATE UNIQUE INDEX ix_hasta_yatakta_tek ON hasta (yatak_id) WHERE taburcu_tarihi IS NULL;
  ```
- Bir yatakta aynı anda tek bekleyen uyarı olabilir. Hasta yatağa dönüp tekrar kalksa da ikinci kayıt açılmaz (tek olay, tek kayıt):
  ```sql
  CREATE UNIQUE INDEX ix_uyari_yatakta_tek_bekleyen ON uyari (yatak_id) WHERE durum = 'bekliyor';
  ```

**`Hasta` ve `Hemsire` nesnelerinde:**

- Kurallar önce nesnede denetlenir. `Kisi.dogrula()` ad soyadın boş olmadığına bakar; `Hemsire` ayrıca kullanıcı adının boş olmadığına, `Hasta` risk seviyesinin `dusuk`, `orta` ya da `yuksek` olduğuna bakar.
- `dogrula()` nesne oluşturulurken ve `Veritabani` kaydı yazmadan hemen önce (`hasta_ekle`, `hasta_guncelle`, `hemsire_ekle`, `hemsire_guncelle`) çağrılır. Kurala uymayan kayıt SQL'e hiç gönderilmez. Şemadaki `CHECK` kısıtları ikinci güvencedir. Ayrıntı: [UML belgesi](uml/kayit_ve_kopru.md).

**`Veritabani` sınıfında:**

- Uyarı kaydı olan hasta silinemez, taburcu edilir. Geçmiş kayıtlar böylece korunur. Silmeyi yabancı anahtar engeller; `hasta_sil` bu hatayı anlaşılır bir mesaja çevirir.
- Müdahale bekleyen uyarısı olan hasta taburcu edilemez.
- Sistemde en az bir yönetici kalır: son yönetici silinemez ve rolü düşürülemez.
- Müdahale başka bir bilgisayardan yapıldıysa, o adla tek bir hemşire kayıtlıysa o yazılır, değilse `hemsire_id` boş kalır.
- Yaralanma bilgisi yalnızca `sonuc = 'dusme'` olan kayda yazılabilir (`sonuc_kaydet`).
- Boş yatak için uyarı açılmaz. Yatağın zaten bekleyen uyarısı varsa yeni kayıt açılmaz, var olanın id'si döner.
- Kural ihlallerinde Türkçe mesajlı `ValueError` verilir. Arayüz bu mesajı kullanıcıya gösterir.

## 3. Örnek veri

Kaynak: [`sql/ornek_veri.sql`](../sql/ornek_veri.sql). Zamanlar sabit bir demo anına göre yazıldı: **"şimdi" = 18 Aralık 2026, 10:30**. `seed.py` aynı kayıtları çalıştırıldığı ana göre oluşturur.

Yüklemek için boş bir veritabanında (proje kökünde):

```
sqlite3 deneme.db ".read sql/sema.sql" ".read sql/ornek_veri.sql"
```

`sqlite3` komut satırı aracı Windows'ta genellikle kurulu değildir. Aynı işi Python yapar:

```powershell
python -c "import sqlite3; c = sqlite3.connect('deneme.db'); [c.executescript(open(f, encoding='utf-8').read()) for f in ('sql/sema.sql', 'sql/ornek_veri.sql')]"
```

Uygulamayı bu dosyayla açmak için `MEDISENSE_DB` ortam değişkenine `deneme.db` dosyasının tam yolu verilir.

**Hemşireler:** parola ikisinde de `demo1234`.

| id | Ad | Kullanıcı adı | Dahili | Vardiya |
|---|---|---|---|---|
| 1 | Selin Y. (yönetici) | `selin` | 152 | Gündüz |
| 2 | Emre D. (hemşire) | `emre` | 153 | Gündüz |

**Yataklar ve hastalar:**

| Yatak | Sensör | Sorumlu | Hasta | Risk |
|---|---|---|---|---|
| 201 / A | `arduino-1` (gerçek HC-SR04) | Selin Y. | Deniz A. | yüksek |
| 201 / B | `sim-201B` | Selin Y. | Ege K. | orta |
| 202 / A | `sim-202A` | Emre D. | Ada T. | düşük |
| 202 / B | `sim-202B` | Emre D. | Can E. | yüksek |
| 203 / A | `sim-203A` | Selin Y. | boş (Mira S. 17 Aralık'ta taburcu) | |
| 203 / B | `sim-203B` | Selin Y. | Duru B. | orta |

**Uyarılar:**

| id | Yatak | Hasta | Başlangıç | Süre | Müdahale eden | Sonuç |
|---|---|---|---|---|---|---|
| 1 | 203 / B | Duru B. | 07:40:00 | 13 sn | Selin Y. | tuvalet |
| 2 | 203 / B | Duru B. | 08:18:00 | 27 sn | Selin Y. | su |
| 3 | 202 / A | Ada T. | 08:52:00 | 8 sn | Emre D. | yanlış alarm |
| 4 | 201 / B | Ege K. | 09:05:00 | 48 sn | Selin Y. | düşme, hafif yaralanma, hekime bildirildi |
| 5 | 201 / A | Deniz A. | 09:41:00 | 11 sn | Selin Y. | huzursuz |
| 6 | 202 / B | Can E. | 10:24:00 | 34 sn | Emre D. | girilmedi |
| 7 | 201 / A | Deniz A. | 10:29:40 | bekliyor | | |

Veri, kuralların her durumunu gösterecek şekilde seçildi: boş yatak, taburcu olmuş hasta, sonucu girilmemiş uyarı, düşme kaydı ve uygulama açılınca ekrana gelen bekleyen uyarı. Süreler PLAN.md 4b'deki üç grubun hepsini kapsar: hızlı (0–15 sn), geç (16–45 sn) ve kritik (45 sn sonrası).

## 4. Örnek sorgular

Uygulamanın kullandığı sorgulardan seçmeler. Okunaklı olsun diye bazı sütunlar ve birleştirmeler kısaltıldı. Tam hâlleri `medisense/kayit.py` içinde. Sonuçlar yukarıdaki örnek veriye göredir.

**Yatakları sorumlu hemşire ve yatan hastayla listelemek** (`yataklari_listele`)

```sql
SELECT y.*, hm.ad_soyad AS hemsire_ad,
       h.id AS hasta_id, h.ad_soyad AS hasta_ad, h.risk_seviyesi
FROM yatak y
LEFT JOIN hemsire hm ON hm.id = y.hemsire_id
LEFT JOIN hasta h ON h.yatak_id = y.id AND h.taburcu_tarihi IS NULL
ORDER BY y.oda_no, y.yatak_no;
```

6 satır döner. 203 / A satırında hasta alanları `NULL`'dır. Taburcu olan Mira S. `taburcu_tarihi IS NULL` koşulu yüzünden görünmez.

**Müdahale bekleyen uyarılar, en eski üstte** (`bekleyen_uyarilar`; uygulama açılışında da kullanılır)

```sql
SELECT u.*, y.oda_no, y.yatak_no, h.ad_soyad AS hasta_ad
FROM uyari u
JOIN yatak y ON y.id = u.yatak_id
JOIN hasta h ON h.id = u.hasta_id
WHERE u.durum = 'bekliyor'
ORDER BY u.olusma_zamani, u.id;
```

1 satır: 201 / A, Deniz A.

**Uyarı geçmişi ve müdahale süresi** (`uyari_gecmisi`)

```sql
SELECT u.id, y.oda_no, y.yatak_no, hm.ad_soyad AS hemsire_ad, u.sonuc,
       strftime('%s', u.mudahale_zamani) - strftime('%s', u.olusma_zamani) AS sure_sn
FROM uyari u
JOIN yatak y ON y.id = u.yatak_id
LEFT JOIN hemsire hm ON hm.id = u.hemsire_id
WHERE u.durum = 'mudahale_edildi'
ORDER BY u.mudahale_zamani DESC, u.id DESC;
```

6 satır, en yeni üstte. `sure_sn` sırasıyla 34, 11, 48, 8, 27, 13.

**Giriş** (`giris_dogrula`)

```sql
SELECT * FROM hemsire WHERE kullanici_adi = ?;
```

Parola SQL'de karşılaştırılmaz. Kayıtlı `sifre_hash` içindeki tuzla girilen parolanın özeti Python'da hesaplanır ve sabit sürede karşılaştırılır. Kullanıcı adı ya da parola yanlışsa aynı genel mesaj gösterilir. Bütün sorgular `?` parametreleriyle çalışır, kullanıcı girdisi SQL metnine eklenmez.

## 5. Veritabanı dosyası

- Konum: `%LOCALAPPDATA%\MediSense\hastane.db`. `MEDISENSE_DB` ortam değişkeniyle değiştirilebilir.
- Dosya bilerek OneDrive dışında tutulur. Eşitleme SQLite dosyasını bozabilir.
- `*.db` dosyaları `.gitignore` ile depoya alınmaz. Tek istisna, teslim için örnek verilerle hazırlanmış [`hastane.db`](../hastane.db) dosyasıdır. Şema, örnek veri ve temel sorgular tek dosya olarak [`veritabani.sql`](../veritabani.sql) içindedir.
- Kalıcılığın kanıtı: `tests/test_kayit.py` içindeki `test_guncelleme_kalici` bir hastayı günceller, veritabanını yeni bir bağlantıyla açar ve değişikliğin durduğunu doğrular.
