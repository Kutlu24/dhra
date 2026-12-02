# Projeler, kişi/yer/tarih, arşivler, raporlar

- **Projeler** (`/projects`, hesap gerekir): ortak korpus. Roller: *sahip* (üyeler, kaynak silme, projeyi kapatma), *editör*, *okuyucu*. Projede eklenen her şey projeye aittir; ayrılsanız da kalır (tek üye değilseniz). Kendi API anahtarlarınız projeyle paylaşılmaz.
- **Kişi, yer, tarih:** kaynak sayfasında modele önertin; yalnızca metinde aynen geçenler gösterilir, işaretlediğiniz kabul edilir. `/entities` zaman çizelgesi ve yerler; koordinatı siz girersiniz; GeoJSON indirilebilir (gömülü harita yok).
- **Zenodo** (`/archives`): dosya adı boşsa kaydın başlığı, açıklaması ve dosya listesi; dosya adı yazarsanız o tek dosya (en çok 100 MB; ZIP açılır). Onaydan önce hiçbir şey indirilmez. Kısıtlı kayıtlar için Zenodo token'ınız onay ekranında girilir, saklanmaz.
- **Zotero:** en çok 50 kayıt okunur, Zotero'ya yazılmaz, anahtar saklanmaz. Zotero JSON olarak dışa aktarma da var.
- **Raporlar:** doğrulanmış e-postanız ve sunucuda SMTP varsa *Events* sayfasından gönderin. Telegram (yönetici, cron): `DHRA_TELEGRAM_BOT_TOKEN`, `DHRA_TELEGRAM_CHAT_ID`, `dhra --store ... events report --check --telegram`.
