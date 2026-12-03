# Model erişimi ve kişisel API anahtarları

Karar (2026-12-03): kurum modelleri yalnız Uni Bern üyelerine ve izin verilen akademik hesaplara açıktır.

## Kurum modeli nedir

`location: institutional` yazılan ya da adresi `DHRA_INSTITUTIONAL_HOSTS` (varsayılan `unibe.ch`) altında olan her model:
sohbet ve taslak modelleri, belge okuma modelleri, anlamca arama, tercümanın GPUStack bağlantısı ve `/compliance` yardımcısı (kendi kopyan dış bir model kullanıyorsa `DHRA_COMPLIANCE_LOCATION=external`).

## Kimler kullanır

- SWITCH girişiyle üyeliği doğrulanan hesaplar,
- `DHRA_ADMINS` içindekiler,
- yöneticinin izin verdiği hesaplar: `dhra user-academic <ad>` (geri almak için `--revoke`).

Giriş yapmayanlar ve diğer hesaplar kullanamaz. Hesapsız kurulumda yalnız bu bilgisayardan erişilen sunucu (masaüstü, `dhra web` yerel adreste) tek kullanıcılı sayılır; ağa açık hesapsız bir sunucuda kurum modelleri kapalıdır (bilinçli açmak için `DHRA_SINGLE_USER=1`).

## Kişisel anahtarlar

- Hesaplı sunucuda yalnız `DHRA_CONNECTIONS_KEY_FILE` (veri klasörü dışında bir dosya) ya da `DHRA_CONNECTIONS_KEY` tanımlıysa saklanır.
- Anahtar şifreli yazılır, ekranda bir daha gösterilmez, sahibi silebilir; hesap silinince o da silinir.
- Ana anahtara sahip yönetici teknik olarak çözebilir. Ana anahtarın kopyasını yedeklerden ayrı tut.
- Eklenen anahtar sohbet ve taslak modeli olarak da seçilebilir; kendiliğinden asla seçilmez, sunucu bütçesinden düşmez.
- Daha önce oturum sırrıyla şifrelenmiş anahtarlar ilk kullanımda ana anahtarla yeniden şifrelenir.

## Açık demo salt okunur

`DHRA_READ_ONLY=1` ile (Render'da giriş zorunlu değilse kendiliğinden) ziyaretçi yalnız örnek verileri gezer:
yükleme, değiştirme, kayıt/giriş, dil modeli ve dış servis istekleri kapalıdır; aramalar kayda yazılmaz.
Kapatmak için `DHRA_READ_ONLY=0`.
