# İnceleme, sınıflandırma ve öğretim (ek belge v2)

Web: kenar menüsünde **Review & labels** (`/integrity`).

- **Yeniden incelenmeli:** bir kaynak dışlanır, geri alınır ya da yeniden okunursa ona dayanan iddialar, çıkarımlar ve slaytlar işaretlenir. İşaret ancak yeniden değerlendirme ya da gerekçeli "incelendi" kaydıyla kalkar. Terminal: `dhra review`.
- **Sınıflandırma:** `public`, `licensed`, `personal`, `restricted`, `community-protocol`. Dış modele yalnız `public` gider; `restricted` ve `community-protocol` dışa aktarım ve genel görünümlerin dışında kalır, gerekçeyle açılabilir. Etiketsiz kaynak kısıtlanmaz. Terminal: `dhra label set|unlock|lock|list`. İçerik denetimi birebir alıntıyı tanır; elle yazılmış çeviri ya da özeti tanımaz.
- **Çıkarım (E3):** öncül iddialar açıkça listelenir; sonuç en zayıf öncülden güçlü olamaz, zincir üç adımı geçemez. Terminal: `dhra claims infer`.
- **Öğretim:** her satır `iddia | metin | sadeleştirmenin dışarıda bıraktığı`. Zayıf ya da tartışmalı iddia kesinlik dili ile yazılamaz. Kesinlik ve inkâr dili denetimi İngilizce, Almanca, Fransızca, Türkçe, İtalyanca, İspanyolca, Rusça ve Çince kalıp listeleriyle yapılır. Terminal: `dhra teach --statement ... --out ders.pptx`.
- **Öğrenci çalışmaları:** rubrik geri bildirimi yalnız kendi alanınızda ve kurum ya da yerel modelle çalışır; taslaklar `DHRA_STUDENT_RETENTION_DAYS` (30) gün sonra kalıcı olarak silinir ve dışa aktarılmaz.
- **Çeviri/yeniden yazım adayları:** iddia sayfasındaki düğme; sonuç her zaman "belirsiz"dir.
- **Ölçüler:** `dhra metrics` (kaydedilir, optimize edilmez).
- MCP ajanları sınıflandırılmış pasajları görmez (`DHRA_MCP_LOCATION=institutional|local` ile genişletilir).
- Eski bağımsızlık kuralı yalnız karşılaştırma içindir: `DHRA_INDEPENDENCE_RULE=legacy`. Ölçüm: `python eval/independence/run.py`.
