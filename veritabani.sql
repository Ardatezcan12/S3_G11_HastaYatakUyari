-- ====================================================================
-- MediSense veritabanı (SQLite) | MBP 207 · S3 G11
-- Şema + örnek veriler + temel sorgular tek dosyada.
--
-- Boş bir veritabanında çalıştırın:  sqlite3 yeni.db ".read veritabani.sql"
-- Örnek kayıtların hepsi uydurmadır. Demo girişleri: selin / demo1234, emre / demo1234
-- ====================================================================

-- ====================================================================
-- 1. ŞEMA
-- ====================================================================

-- MediSense veritabanı şeması (SQLite)
-- Veritabani sınıfı her açılışta bu dosyayı çalıştırır.
-- "IF NOT EXISTS" sayesinde var olan tablolar ve veriler korunur.
-- Tarihler ISO 8601 metin olarak tutulur: '2026-12-18T10:24:11'
-- Not: foreign key kontrolü için her bağlantıda PRAGMA foreign_keys = ON gerekir.
--      Bu ayar Python tarafında (Veritabani._baglan) yapılır.

-- Nöbetçi hemşireler. Parola düz metin değil, "tuz$hash" biçiminde saklanır.
-- rol: 'yonetici' hemşire kayıtlarını ve müdahale süresi eşiklerini değiştirebilir (PLAN.md 10).
-- Eski veritabanlarında rol sütunu yoksa Veritabani açılışta ekler.
CREATE TABLE IF NOT EXISTS hemsire (
    id             INTEGER PRIMARY KEY,
    ad_soyad       TEXT NOT NULL,
    kullanici_adi  TEXT NOT NULL UNIQUE,
    sifre_hash     TEXT NOT NULL,
    dahili         TEXT,
    vardiya        TEXT,
    rol            TEXT NOT NULL DEFAULT 'hemsire' CHECK (rol IN ('hemsire', 'yonetici'))
);

-- Yataklar. Arayüzde "201 / A" olarak görünür.
-- hemsire_id: yatağa atanmış sorumlu hemşire (boş olabilir).
CREATE TABLE IF NOT EXISTS yatak (
    id          INTEGER PRIMARY KEY,
    oda_no      TEXT NOT NULL,
    yatak_no    TEXT NOT NULL,
    sensor_id   TEXT,
    hemsire_id  INTEGER REFERENCES hemsire(id),
    UNIQUE (oda_no, yatak_no)
);

-- Hastalar. taburcu_tarihi NULL ise hasta hâlâ yatıyordur.
CREATE TABLE IF NOT EXISTS hasta (
    id              INTEGER PRIMARY KEY,
    ad_soyad        TEXT NOT NULL,
    yatak_id        INTEGER REFERENCES yatak(id),
    risk_seviyesi   TEXT NOT NULL DEFAULT 'orta'
                    CHECK (risk_seviyesi IN ('dusuk', 'orta', 'yuksek')),
    yatis_tarihi    TEXT NOT NULL,
    taburcu_tarihi  TEXT
);

-- Bir yatakta aynı anda yalnızca bir hasta yatabilir.
CREATE UNIQUE INDEX IF NOT EXISTS ix_hasta_yatakta_tek
    ON hasta (yatak_id) WHERE taburcu_tarihi IS NULL;

-- Yatak çıkış uyarıları.
-- durum 'bekliyor' iken hemsire_id ve mudahale_zamani boştur.
-- sonuc, yaralanma, hekime_bildirildi, not_metni: müdahale sonrası "Ne oldu?" formu (PLAN.md 4c)
CREATE TABLE IF NOT EXISTS uyari (
    id                 INTEGER PRIMARY KEY,
    hasta_id           INTEGER NOT NULL REFERENCES hasta(id),
    yatak_id           INTEGER NOT NULL REFERENCES yatak(id),
    olusma_zamani      TEXT NOT NULL,
    durum              TEXT NOT NULL DEFAULT 'bekliyor'
                       CHECK (durum IN ('bekliyor', 'mudahale_edildi')),
    hemsire_id         INTEGER REFERENCES hemsire(id),
    mudahale_zamani    TEXT,
    sonuc              TEXT CHECK (sonuc IN ('tuvalet', 'su', 'yuruyus', 'huzursuz',
                                             'dusme', 'yanlis', 'diger')),
    yaralanma          TEXT CHECK (yaralanma IN ('yok', 'hafif', 'ciddi')),
    hekime_bildirildi  INTEGER NOT NULL DEFAULT 0 CHECK (hekime_bildirildi IN (0, 1)),
    not_metni          TEXT CHECK (length(not_metni) <= 200)
);

-- Bir yatakta aynı anda yalnızca bir bekleyen uyarı olabilir (tek olay, tek kayıt).
CREATE UNIQUE INDEX IF NOT EXISTS ix_uyari_yatakta_tek_bekleyen
    ON uyari (yatak_id) WHERE durum = 'bekliyor';

-- Uygulama ayarları (anahtar-değer). Müdahale süresi eşikleri burada kalıcıdır (PLAN.md 4b):
-- hizli_sn ve kritik_sn. Kayıt yoksa varsayılanlar (15 ve 45 sn) kullanılır.
CREATE TABLE IF NOT EXISTS ayar (
    anahtar  TEXT PRIMARY KEY,
    deger    TEXT NOT NULL
);

-- ====================================================================
-- 2. ÖRNEK VERİLER
-- ====================================================================

PRAGMA foreign_keys = ON;

BEGIN;

-- hemsire (2 kayıt)
INSERT INTO hemsire (id, ad_soyad, kullanici_adi, sifre_hash, dahili, vardiya, rol) VALUES
    (1, 'Selin Y.', 'selin', '8c354ace7f8bd734b2d7f803cb52b198$25aada42b0af976f78b1ee7ecd6b42a90e6791db6d18a3183121c73c6a578eea', '152', 'Gündüz', 'yonetici'),
    (2, 'Emre D.', 'emre', '5fa9c38d6ee7c1e270534f727ae2452d$a536aa32908bb6ad9750df7e9de0c0e02fa042f21ca80d6a09e3a4272fbf0127', '153', 'Gündüz', 'hemsire');

-- yatak (6 kayıt)
INSERT INTO yatak (id, oda_no, yatak_no, sensor_id, hemsire_id) VALUES
    (1, '201', 'A', 'arduino-1', 1),
    (2, '201', 'B', 'sim-201B', 1),
    (3, '202', 'A', 'sim-202A', 2),
    (4, '202', 'B', 'sim-202B', 2),
    (5, '203', 'A', 'sim-203A', 1),
    (6, '203', 'B', 'sim-203B', 1);

-- hasta (6 kayıt)
INSERT INTO hasta (id, ad_soyad, yatak_id, risk_seviyesi, yatis_tarihi, taburcu_tarihi) VALUES
    (1, 'Mira S.', 5, 'dusuk', '2026-12-12T10:30:00', '2026-12-17T10:30:00'),
    (2, 'Deniz A.', 1, 'yuksek', '2026-12-15T10:30:00', NULL),
    (3, 'Ege K.', 2, 'orta', '2026-12-16T10:30:00', NULL),
    (4, 'Ada T.', 3, 'dusuk', '2026-12-13T10:30:00', NULL),
    (5, 'Can E.', 4, 'yuksek', '2026-12-17T10:30:00', NULL),
    (6, 'Duru B.', 6, 'orta', '2026-12-14T10:30:00', NULL);

-- uyari (7 kayıt)
INSERT INTO uyari (id, hasta_id, yatak_id, olusma_zamani, durum, hemsire_id, mudahale_zamani, sonuc, yaralanma, hekime_bildirildi, not_metni) VALUES
    (1, 6, 6, '2026-12-18T07:40:00', 'mudahale_edildi', 1, '2026-12-18T07:40:13', 'tuvalet', NULL, 0, NULL),
    (2, 6, 6, '2026-12-18T08:18:00', 'mudahale_edildi', 1, '2026-12-18T08:18:27', 'su', NULL, 0, NULL),
    (3, 4, 3, '2026-12-18T08:52:00', 'mudahale_edildi', 2, '2026-12-18T08:52:08', 'yanlis', NULL, 0, NULL),
    (4, 3, 2, '2026-12-18T09:05:00', 'mudahale_edildi', 1, '2026-12-18T09:05:48', 'dusme', 'hafif', 1, NULL),
    (5, 2, 1, '2026-12-18T09:41:00', 'mudahale_edildi', 1, '2026-12-18T09:41:11', 'huzursuz', NULL, 0, NULL),
    (6, 5, 4, '2026-12-18T10:24:00', 'mudahale_edildi', 2, '2026-12-18T10:24:34', NULL, NULL, 0, NULL),
    (7, 2, 1, '2026-12-18T10:29:40', 'bekliyor', NULL, NULL, NULL, NULL, 0, NULL);

COMMIT;

-- ====================================================================
-- 3. TEMEL SORGULAR
-- ====================================================================

-- Yataklar, sorumlu hemşire ve yatan hastayla birlikte
SELECT y.oda_no, y.yatak_no, hm.ad_soyad AS hemsire, h.ad_soyad AS hasta, h.risk_seviyesi
FROM yatak y
LEFT JOIN hemsire hm ON hm.id = y.hemsire_id
LEFT JOIN hasta h ON h.yatak_id = y.id AND h.taburcu_tarihi IS NULL
ORDER BY y.oda_no, y.yatak_no;

-- Yatan (taburcu edilmemiş) hastalar
SELECT id, ad_soyad, risk_seviyesi, yatis_tarihi
FROM hasta
WHERE taburcu_tarihi IS NULL
ORDER BY ad_soyad;

-- Müdahale bekleyen uyarılar, en eski üstte
SELECT u.id, y.oda_no, y.yatak_no, h.ad_soyad AS hasta, u.olusma_zamani
FROM uyari u
JOIN yatak y ON y.id = u.yatak_id
JOIN hasta h ON h.id = u.hasta_id
WHERE u.durum = 'bekliyor'
ORDER BY u.olusma_zamani, u.id;

-- Uyarı geçmişi ve müdahale süresi (saniye)
SELECT u.id, y.oda_no, y.yatak_no, hm.ad_soyad AS hemsire, u.sonuc,
       strftime('%s', u.mudahale_zamani) - strftime('%s', u.olusma_zamani) AS sure_sn
FROM uyari u
JOIN yatak y ON y.id = u.yatak_id
LEFT JOIN hemsire hm ON hm.id = u.hemsire_id
WHERE u.durum = 'mudahale_edildi'
ORDER BY u.mudahale_zamani DESC, u.id DESC;

-- Hemşire başına müdahale sayısı ve ortalama süre
SELECT hm.ad_soyad AS hemsire, COUNT(*) AS mudahale_sayisi,
       ROUND(AVG(strftime('%s', u.mudahale_zamani) - strftime('%s', u.olusma_zamani)), 1) AS ortalama_sn
FROM uyari u
JOIN hemsire hm ON hm.id = u.hemsire_id
WHERE u.durum = 'mudahale_edildi'
GROUP BY hm.id
ORDER BY ortalama_sn;

-- Düşmeyle sonuçlanan olaylar
SELECT u.id, h.ad_soyad AS hasta, u.olusma_zamani, u.yaralanma, u.hekime_bildirildi
FROM uyari u
JOIN hasta h ON h.id = u.hasta_id
WHERE u.sonuc = 'dusme';
