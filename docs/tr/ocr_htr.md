# Tarama ve el yazısı okuma (OCR / HTR)

1. **Kaynak ekle** sayfasından bir görsel ya da taranmış PDF yükleyin. Metni olmayan dosyalar sizi doğrudan okuma sayfasına götürür.
2. Motor seçin:
   - **Tesseract:** sunucuda çalışır, yalnızca basılı metin için.
   - **Kendi API anahtarınız** (`/connections`): Claude (ör. `claude-fable-5-2`), Gemini (ör. `gemini-4-neon`) ya da görsel kabul eden, OpenAI uyumlu herhangi bir servis (açık https adresi).
   - **Sunucunun modelleri:** yönetici `DHRA_OCR_MODELS` ile tanımlar.
3. Sayfa aralığını (`1-3, 7`) ve malzemenin tarifini girin; dış servise gönderme iznini onaylayın.
4. İlerleme **Metin tanıma** (`/jobs`) sayfasında. Sonuç yeni bir transkripsiyon olarak eklenir; hiçbir şeyin üzerine yazılmaz.

Model okuması bir öneridir: alıntılamadan önce görüntüyle karşılaştırın. Ücreti anahtarın sahibi öder.
Anahtarlar şifreli saklanır ve bir daha gösterilmez; sunucu yöneticisi teknik olarak çözebilir.

## Yönetici ayarı

```
DHRA_OCR_MODELS=[{"id":"unibe-vision","label":"University GPUStack","kind":"openai",
 "base_url":"https://gpustack.example/v1","model":"<görsel model>","api_key_env":"DHRA_UNIBE_API_KEY"}]
```

Sunucu modellerinde her sayfa bir model isteği olarak kullanıcının limitinden düşer.
