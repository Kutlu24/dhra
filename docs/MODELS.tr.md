# Modeller, görevler ve hibrit arama

**Kayıtlar.** Her modelin türü ve bağlam sınırı `dhra/capabilities.py` içinde; kaynağı "reported" (Master §71 listesi,
ölçülmedi) ya da "configured" (işletmen). `DHRA_MODEL_CAPABILITIES` ile düzeltilir. `/models` sayfası gösterir.

**Görev ataması.** `DHRA_TASK_MODELS`: `reasoning`, `long_document`, `routine` için profil kimlikleri. Seçilen model
görevde atanmamışsa istek gönderilmez. Seçim yoksa listedeki ilk uygun model alınır, ama kurum içinden dışarıya (ya da
tersine) kendiliğinden geçilmez. Kullanıcının kendi anahtarı yalnız kendisi seçtiyse kullanılır.

**Sınırlar.** Bağlama sığmayan istek kesilmez, reddedilir. Sunucu başına eşzamanlı istek: `DHRA_LLM_CONCURRENCY` (4).

**Hibrit arama (`/meaning`).** Aynı parçalar üzerinde sözcük (BM25) ve anlam sıralaması birleştirilir; `DHRA_RERANK_*`
verilirse yeniden sıralanır. Modelin okuyamayacağı uzunluktaki parça kısaltılmaz, işaretlenip sona konur. Parçalar sayfa
sonunu aşmaz. Sonuçlar adaydır, kanıt değildir. Parçalama değişince vektör dizini yeniden kurulur.

**Denetim.** `dhra models-check` her uca yalnız yapay bir deneme metni gönderir ve yanıt verip vermediğini yazar.

**Doğrulanmadı:** yeniden sıralama ucu üniversite sunucusunda denenmedi; görev atamaları ölçülmedi (bkz. BENCHMARK).
