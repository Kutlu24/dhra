# Güvenlik ayarları

- Hesap sayfasında "Her yerden çıkış yap". Yönetici: `dhra user-sign-out <ad>`, `dhra user-unlink <ad> <sağlayıcı>`.
- PDF ve görsel ayrıştırıcıları bellek, işlemci ve dosya boyutu sınırıyla çalışır (Linux).
- `DHRA_SESSION_SECRET` değiştirirken eski değeri en fazla 30 gün `DHRA_SESSION_SECRET_PREVIOUS`'a yaz; sızıntı varsa yazma.
- Yedeklerin yanında `.sha256` dosyası oluşur; geri yükleme uyuşmazlıkta durur (bozulmayı yakalar, kimin yazdığını kanıtlamaz).
- Container paket sürümleri `deploy/constraints.txt` içinde sabit.

## Ayrıştırıcı yalıtımı (S-08)

`tesseract`, `pdftotext`, `pdfinfo`, `pdftoppm` Linux Landlock ile çalışır: yalnız sistem kütüphanelerini ve kendilerine
verilen dosyayı okur, yalnız geçici çalışma klasörüne yazar, TCP bağlantısı açamaz (çekirdek 6.7+).
`DHRA_PARSER_SANDBOX`: `auto` (varsayılan), `required` (yalıtım yoksa ayrıştırma yapılmaz), `off`.
Kapsam dışı: Pillow ile görüntü açma, XML ve ses işleme uygulama sürecinde kalır.
