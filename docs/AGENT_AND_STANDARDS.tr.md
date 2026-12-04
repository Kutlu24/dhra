# Araştırma koşusu ve standartlar

## `/runs` (Master §6)
Sabit sıra: plan → senin onayın → arama → karşı kanıt araması → kaynakların kayıtlı bilgisi ve eksikleri →
(onaylarsan) kataloglar → (onaylarsan) model sentezi → denetim. Sonuç onay bekleyen bir taslaktır.
- Model yalnız arama ifadesi önerir ve bulunan pasajları özetler; araç seçmez, iddia durumu vermez.
- Dışarı giden her şey onay ekranında ayrıca işaretlenir.
- Sınırlar: model çağrısı, tahmini token, süre. İptal adımlar arasında geçerli olur; süren bir model çağrısı biter.
- Özetteki her atıf gösterilen pasajlarla karşılaştırılır; atıfsız cümleler ve pasajlarda olmayan alıntılar listelenir.
  Atıf yapılan pasajın cümleyi gerçekten desteklediği denetlenemez.
- Sunucu yeniden başlarsa koşu "unterbrochen/yarıda" görünür; yeniden onaylanabilir.

## `/standards` (Master §18)
PROV-O (JSON-LD) ve Dublin Core dışa aktarımı; kaynak metni içermez. Paylaşılabilir olarak kaydedilmemiş kaynağın
katalog bilgileri Dublin Core'a konmaz. ORCID yalnız kontrol basamağıyla doğrulanır, orcid.org'a sorulmaz.
