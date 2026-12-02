# Anlamsal arama, içe aktarma, yönetim

- **Anlamsal arama** (`/meaning`): herhangi bir dilde sorun; benzer anlamlı pasajlar sıralanır. Sonuçlar *aday*dır, kanıt değildir. Ayar: `DHRA_EMBED_BASE_URL`, `DHRA_EMBED_MODEL` (ör. `qwen3-embedding-4b`), `DHRA_EMBED_API_KEY`. Metinler bu servise gönderilir.
- **ZIP** (`/import`): metin, PDF, görsel, TEI, PAGE XML. Görselle aynı adlı PAGE XML o görselin transkripsiyonu olur.
- **IIIF**: manifest adresi ve sayfa aralığı (bir seferde en çok 30 sayfa). Önce kütüphanenin kullanım koşullarına bakın.
- **Yönetim** (`/admin`): `DHRA_ADMINS` hesap kimliği (hesap sayfasında görünür) ya da doğrulanmış e-posta listesi. Salt okunur.
