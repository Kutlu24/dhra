# Modeller, görevler ve hibrit arama

**Kayıtlar.** Her modelin türü ve bağlam sınırı `dhra/capabilities.py` içinde; kaynağı "reported" (Master §71 listesi,
ölçülmedi) ya da "configured" (işletmen). `DHRA_MODEL_CAPABILITIES` ile düzeltilir. `/models` sayfası gösterir.

**Görev ataması.** `DHRA_TASK_MODELS`: `reasoning`, `long_document`, `routine` için profil kimlikleri. Seçilen model
görevde atanmamışsa istek gönderilmez. Seçim yoksa listedeki ilk uygun model alınır, ama kurum içinden dışarıya (ya da
tersine) kendiliğinden geçilmez; konumu belirtilmemiş profillerde her sunucu adresi ayrı yer sayılır. Kullanıcının kendi anahtarı yalnız kendisi seçtiyse kullanılır.

**Sınırlar.** Bağlama sığmayan istek kesilmez, reddedilir. Sunucu başına eşzamanlı istek: `DHRA_LLM_CONCURRENCY` (4).

**Hibrit arama (`/meaning`).** Aynı parçalar üzerinde sözcük (BM25) ve anlam sıralaması birleştirilir; `DHRA_RERANK_*`
verilirse yeniden sıralanır. Modelin okuyamayacağı uzunluktaki parça kısaltılmaz, işaretlenip sona konur. Parçalar sayfa
sonunu aşmaz. Sonuçlar adaydır, kanıt değildir. Parçalama değişince vektör dizini yeniden kurulur.

**Denetim.** `dhra models-check` her uca yalnız yapay bir deneme metni gönderir ve yanıt verip vermediğini yazar.

## Üniversite GPUStack denemesi, 2026-12-04

Ev sunucusundan, uydurma cümleler, üretilmiş bir yazı görseli, sistem ses örneği ve demodaki kamuya açık metinlerle.
Her model bir kez denendi; bu bir ölçüm ya da kıyaslama değildir.

| Model | Gözlem |
|---|---|
| qwen3.8-27b | yanıt verdi; araştırma koşusu tamamlandı (13 sn) |
| gpt-oss-120b | yanıt verdi; koşu tamamlandı (2 sn); özette, ateş edeni adlandırmayan bir cümleyi askerlere yordu |
| lfm2.5-24b-a2b | 1024 çıktı belirteciyle boş yanıt (düşünme metni bütçeyi bitiriyor); 4000 ile yanıt verdi (~2200) |
| qwen3-embedding-4b | 2560 boyut; Almanca soruya doğru İngilizce cümle ilk sırada |
| granite-embedding-107m-multilingual | 384 boyut; doğru cümle ilk sırada, ayrım daha zayıf |
| jina-reranker-v2-base-multilingual | `/rerank` ucu çalışıyor; doğru cümle ilk sırada |
| qwen3-vl-30b-a3b-instruct, internvl3-8b-instruct | basılı yapay satırı harfi harfine okudu (el yazısı denenmedi) |
| faster-whisper-large-v3, moss-transcribe-diarize | "Front, center." doğru; moss konuşmacı ve zaman etiketi verdi |

**Doğrulanmadı:** görev atamaları ölçülmedi (bkz. BENCHMARK); el yazısı, uzun ses ve çok konuşmacı denenmedi.
