# Literatür keşfi

- Menüde "Literatür" (`/discovery`). Anahtar kelime, başlık, yazar veya DOI ile arama; yıl ve tür filtresi.
- Yönetici `DHRA_DISCOVERY_PROVIDERS=crossref,openalex,datacite` yazmadan hiçbir sağlayıcı sorgulanmaz. Açmadan önce sağlayıcının koşullarını oku.
- Anahtar gönderilmez, bu yüzden ücret çıkamaz. Kota dolarsa o sağlayıcıya o gün istek gitmez ve sonuç "eksik" diye işaretlenir.
- Aynı DOI birleştirilir; DOI yoksa yalnız yazar, yıl, tür ve başlık aynıysa. Farklı baskı ve çeviriler ayrı kalır.
- Kayıtları okuma listesine ekleyip BibTeX, RIS, CSL-JSON veya CSV olarak indirebilirsin. Bunlar kanıt değildir.
- Sorgular yöntem beyanında görünür.

## İnceleme çalışma alanı ve atıflar

- "Literatür incelemesi" (`/review`): ölçütleri yaz, okuma listesindeki yayınları dahil et ya da gerekçeyle dışla, konu ve not ekle.
- "Tam metin" notu ancak korpusundaki destekleyen pasajla kaydedilir; özet okuyup tam metin bulgusu yazılamaz.
- Kanıt matrisi (CSV) ve Markdown raporu indirilebilir; rapor çalıştırılan sorguları da listeler.
- "Atıflar" (`/citations`): bir DOI'nin atıf yaptıkları ve ona atıf yapanlar (OpenAlex açıksa). Atıf onay anlamına gelmez.

## Sorgu önerisi, kapsam ve yeni atıflar

- Literatür sayfasında dil modeli yalnız arama ifadesi önerir; hangisinin çalışacağını sen seçersin, sonuçlar hep kataloglardan gelir.
- İnceleme sayfasında okuma listesinin dil, on yıl, tür ve karar dağılımı görünür.
- "Yeni atıfları ara" (veya cron için `dhra citations-check`): dahil ettiğin yayınlara yeni atıf yapanlar "Yenilikler" sayfasına düşer.
- Dahil edilen yayınlar okuma listesi taslağına katalog kaydı olarak eklenir.

## Tam metni korpusa alma

- İnceleme sayfasında her yayın için kendi PDF/metin/TEI kopyanı yükle ve kullanım dayanağını seç.
- OpenAlex açıksa "açık erişimli kopya ara": adres ve lisans önce gösterilir, onayından sonra indirilir (onay kayda geçer).
- Yalnız herkese açık https adresi; çerez ya da kimlik gönderilmez, robots.txt'ye uyulur, PDF olmayan yanıt (giriş ya da tanıtım sayfası) alınmaz.

## Tartışmalar

`/debates`: bir soru aç, okuma listesindeki yayınları pozisyonlara bağla. DHRA yalnız kaydın eksiğini söyler: tek taraf,
ortak yazarlı "ayrı" sesler, tam metinle desteklenmeyen atıf, eksik dil, dar dönem. Kimin haklı olduğuna karar vermez.
