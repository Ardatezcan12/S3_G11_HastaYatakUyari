"""Veritabanını sıfırlayıp sahte örnek verilerle doldurur.

Çalıştırma (proje kökünde):  py seed.py   (Python 3.12, 3.13 ya da 3.14)

Veritabanı dosyası varsayilan_db_yolu() ile bulunur:
%LOCALAPPDATA%\\MediSense\\hastane.db ya da MEDISENSE_DB ortam değişkeni.
DİKKAT: var olan veritabanı silinir ve yeniden oluşturulur.

Kayıtlar MediSense.html arayüz prototipindeki örnek verilerle aynıdır.
Hepsi uydurmadır, gerçek hasta bilgisi değildir.
SQL yazılmaz; bütün işlemler Veritabani sınıfının metotlarıyla yapılır.
"""
from datetime import datetime, timedelta

from medisense.kayit import Veritabani, varsayilan_db_yolu
from medisense.modeller import Hasta, Hemsire

# Demo giriş parolası (README'de yazacak, gerçek bir parola değildir)
DEMO_SIFRE = "demo1234"

# (ad_soyad, kullanici_adi, dahili, vardiya)
# (ad, kullanıcı adı, dahili, vardiya, rol). Selin yönetici: hemşire kayıtlarını ve eşikleri yönetir.
HEMSIRELER = [
    ("Selin Y.", "selin", "152", "Gündüz", "yonetici"),
    ("Emre D.", "emre", "153", "Gündüz", "hemsire"),
]

# (oda_no, yatak_no, sensor_id, sorumlu hemşirenin kullanıcı adı)
# 201/A gerçek HC-SR04 sensörlü yatak, diğerleri simülasyon.
YATAKLAR = [
    ("201", "A", "arduino-1", "selin"),
    ("201", "B", "sim-201B", "selin"),
    ("202", "A", "sim-202A", "emre"),
    ("202", "B", "sim-202B", "emre"),
    ("203", "A", "sim-203A", "selin"),
    ("203", "B", "sim-203B", "selin"),
]

# (ad_soyad, oda_no, yatak_no, risk_seviyesi, kaç gün önce yattı)
HASTALAR = [
    ("Deniz A.", "201", "A", "yuksek", 3),
    ("Ege K.", "201", "B", "orta", 2),
    ("Ada T.", "202", "A", "dusuk", 5),
    ("Can E.", "202", "B", "yuksek", 1),
    ("Duru B.", "203", "B", "orta", 4),
]

# Taburcu edilmiş bir hasta: 203/A bu yüzden boş görünür.
TABURCU_HASTA = ("Mira S.", "203", "A", "dusuk", 6)

# Geçmiş uyarılar, HTML'deki geçmiş listesiyle aynı süreler.
# (oda_no, yatak_no, kaç dakika önce, müdahale süresi sn, hemşire, sonuc, yaralanma)
# sonuc None ise "Ne oldu?" formu henüz doldurulmamıştır.
GECMIS_UYARILAR = [
    ("203", "B", 170, 13, "selin", "tuvalet", None),
    ("203", "B", 132, 27, "selin", "su", None),
    ("202", "A", 98, 8, "emre", "yanlis", None),
    ("201", "B", 85, 48, "selin", "dusme", "hafif"),
    ("201", "A", 49, 11, "selin", "huzursuz", None),
    ("202", "B", 6, 34, "emre", None, None),
]

# Müdahale bekleyen uyarı: (oda_no, yatak_no, kaç saniye önce)
BEKLEYEN_UYARI = ("201", "A", 20)


def zaman_metni(an):
    """datetime'ı veritabanındaki ISO 8601 biçimine çevirir."""
    return an.isoformat(timespec="seconds")


def veritabanini_sifirla(yol):
    """Eski veritabanı dosyasını siler ve boş tablolarla yenisini açar."""
    for ek in ("", "-journal"):
        dosya = yol.with_name(yol.name + ek)
        if dosya.exists():
            dosya.unlink()
    return Veritabani(yol)


def ornek_verileri_ekle(db):
    """Tüm örnek kayıtları sırayla ekler."""
    simdi = datetime.now()

    # Hemşireler: kullanıcı adı -> id
    hemsire_idleri = {}
    for ad, kullanici, dahili, vardiya, rol in HEMSIRELER:
        hemsire = Hemsire(ad, kullanici, dahili=dahili, vardiya=vardiya, rol=rol)
        hemsire_idleri[kullanici] = db.hemsire_ekle(hemsire, DEMO_SIFRE)

    # Yataklar: (oda, yatak) -> id
    yatak_idleri = {}
    for oda, yatak, sensor, sorumlu in YATAKLAR:
        yatak_idleri[(oda, yatak)] = db.yatak_ekle(
            oda, yatak, sensor_id=sensor, hemsire_id=hemsire_idleri[sorumlu]
        )

    # Önce taburcu olan hasta yatar ve çıkar, sonra güncel hastalar.
    ad, oda, yatak, risk, gun = TABURCU_HASTA
    eski = Hasta(ad, yatak_id=yatak_idleri[(oda, yatak)], risk_seviyesi=risk,
                 yatis_tarihi=zaman_metni(simdi - timedelta(days=gun)))
    db.hasta_ekle(eski)
    db.taburcu_et(eski.id, tarih=zaman_metni(simdi - timedelta(days=1)))

    for ad, oda, yatak, risk, gun in HASTALAR:
        db.hasta_ekle(Hasta(ad, yatak_id=yatak_idleri[(oda, yatak)], risk_seviyesi=risk,
                            yatis_tarihi=zaman_metni(simdi - timedelta(days=gun))))

    # Geçmiş uyarılar: aç, müdahale et, varsa sonucunu yaz.
    for oda, yatak, dakika, sure, hemsire, sonuc, yaralanma in GECMIS_UYARILAR:
        baslangic = simdi - timedelta(minutes=dakika)
        uyari_id = db.uyari_olustur(yatak_idleri[(oda, yatak)], zaman=zaman_metni(baslangic))
        db.mudahale_edildi(uyari_id, hemsire_idleri[hemsire],
                           zaman=zaman_metni(baslangic + timedelta(seconds=sure)))
        if sonuc:
            db.sonuc_kaydet(uyari_id, sonuc, yaralanma=yaralanma,
                            hekime_bildirildi=(sonuc == "dusme"))

    # Bekleyen uyarı
    oda, yatak, saniye = BEKLEYEN_UYARI
    db.uyari_olustur(yatak_idleri[(oda, yatak)],
                     zaman=zaman_metni(simdi - timedelta(seconds=saniye)))


def ozet_yazdir(db):
    """Eklenen verilerin kısa özetini ekrana yazar."""
    print("Veritabanı:", db.yol)
    print()
    print("Hemşireler (parola: " + DEMO_SIFRE + ")")
    for h in db.hemsireleri_listele():
        print(f"  {h.id}. {h.ad_soyad:<10} kullanıcı: {h.kullanici_adi:<6} dahili {h.dahili}")
    print()
    print("Yataklar")
    for y in db.yataklari_listele():
        hasta = y["hasta_ad"] or "(boş)"
        print(f"  {y['oda_no']} / {y['yatak_no']}  {y['sensor_id']:<10} "
              f"{hasta:<10} {y['risk_seviyesi'] or '':<7} sorumlu: {y['hemsire_ad']}")
    print()
    print(f"Hastalar: {len(db.hastalari_listele())} yatan, "
          f"{len(db.hastalari_listele(sadece_yatanlar=False))} toplam")
    print()
    print("Uyarı geçmişi (en yeni üstte)")
    for u in db.uyari_gecmisi():
        print(f"  {u['oda_no']} / {u['yatak_no']}  {u['olusma_zamani'][11:]}  "
              f"{u['sure_sn']:>3} sn  {u['hemsire_ad']:<9} {u['sonuc'] or '(sonuç girilmedi)'}")
    print()
    print("Bekleyen uyarılar")
    for u in db.bekleyen_uyarilar():
        print(f"  {u['oda_no']} / {u['yatak_no']}  {u['hasta_ad']}  {u['olusma_zamani'][11:]}")


if __name__ == "__main__":
    veritabani = veritabanini_sifirla(varsayilan_db_yolu())
    ornek_verileri_ekle(veritabani)
    ozet_yazdir(veritabani)
