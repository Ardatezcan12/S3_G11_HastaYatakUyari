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
