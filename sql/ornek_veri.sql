-- MediSense örnek verileri (SQLite)
-- seed.py ile aynı kayıtlardır. Hepsi uydurmadır, gerçek hasta bilgisi değildir.
-- Zamanlar sabit bir demo anına göre yazılmıştır: "şimdi" = 2026-12-18T10:30:00
-- (seed.py ise kayıtları çalıştırıldığı ana göre oluşturur.)
--
-- Önce şema, sonra bu dosya çalıştırılır. Boş bir veritabanı gerekir:
--   sqlite3 deneme.db ".read sql/sema.sql" ".read sql/ornek_veri.sql"
--
-- Demo girişleri: selin / demo1234 (yönetici), emre / demo1234 (hemşire)
-- sifre_hash "tuz$özet" biçimindedir (PBKDF2-HMAC). Değerler demo1234 parolasının özetidir.
-- Uyarı 7 müdahale bekliyor; uygulama açılınca ekrana gelir.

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
