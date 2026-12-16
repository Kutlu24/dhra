# Atıf denetimi ve model konumu

- Sohbet cevabının altında DHRA (model değil) hangi atıfların gösterilen alıntılara denk geldiğini, uydurma atıfları ve atıfsız cümleleri listeler; atıf verilen pasaja bağlı iddiaların durumu da görünür.
- Bu denetim alıntının cümleyi gerçekten desteklediğini göstermez; onu okuyarak sen kontrol edersin.
- Okuma listesi taslağının sonuna alıntıların iddia durumu eklenir.
- Modelin nerede çalıştığını yönetici yazar: `DHRA_GLM_LOCATION` veya model girdisinde `"location": "institutional" | "external"`. Yazılmazsa yöntem beyanında "undeclared" görünür.

## Kabul kararı (kural sürümü `admission-3`)

Model metni hiçbir zaman kanıt değildir: taslaktır. `src/dhra/admission.py` tek, saf ve deterministik bir karar verir; model çağrısı, skor ya da ikinci bir model kullanmaz.

| Durum | Anlamı | Kanıt olarak aktarılır mı |
| --- | --- | --- |
| `human_approved` | Araştırmacı bu cümleyi bu yer için onayladı ve yer onay anındaki gibi | evet (`exportable_support`) |
| `review_stale` | Onay var ama artık geçerli değil (kaynak silindi, dışlandı, yer çözülmüyor, metin değişti, sonradan yeni temsil yapıldı) | hayır; geçmişte kalır, yeniden incelenir |
| `human_rejected` | Araştırmacı "desteklemiyor" dedi | hayır |
| `draft_cited` | Geçerli yer var, destek onaylanmadı | hayır |
| `draft_invalid_citation` | Yer geçersiz (neden kodu: `reversed_or_empty`, `out_of_range`, `unknown_representation`, `wrong_item`, `item_excluded`, `not_shown`) | hayır |
| `draft_role_limited` | Geçerli yer var ama her yer, araştırmacının hiciv, yeniden aktarım, ikincil özet ya da transkripsiyon olarak kaydettiği bir kaynakta (neden kodu `rests_only_on_<rol>`) | hayır; ilk elden destek sayılmaz, sohbet notla gösterir |
| `draft_uncited` | Cümle hiçbir yer göstermiyor | hayır |
| `draft_short` | Dört kelimeden kısa ("Yes.", "Evet.", "Ja.", "Oui."); anlamı hakkında karar verilmez | hayır; kullanıcıya taslak olarak gösterilir |

Sohbet turunun yanıtsız durumları da ayrıdır: `no_results` (arama çalıştı, bulamadı: bu aramayla ilgili bir şeydir, kaynaklarla değil), `search_error` (arama bozuldu), `model_error`, `not_run` (model sorulmadı).

- Bir cümle yalnız kendi yerini taşır; başka cümledeki geçerli yer ona bir şey vermez.
- Bir alıntı, kendi cümlesinin atıf yaptığı pasajda bulunmalıdır. Başka bir pasajda geçmesi yetmez.
- Yanıtın tamamında geçerli yer yoksa (`no_valid_citation`) kısa yanıtlar dahil hiçbir cümle kanıt sayılmaz. Bu, yanlış bilgi etiketi değildir; sohbet tek bir not gösterir.
- Kural çekimserliği anahtar kelimeyle ayırt etmez. Belirsiz durum insan incelemesine kalır.
- Hiciv, yeniden aktarım, ikincil özet ve transkripsiyon rolleri araştırmacıdan gelir (`source_roles`); kelimelerden tahmin edilmez. Rol yoksa belirsiz sayılır. Rol varsa: yalnız rol kayıtlı kaynaklara dayanan taslak cümle `draft_role_limited` olur. Bir araştırmacının onayı geçerli kalır (karar onundur), ama aktarılan kayıt kaynağın rolünü de taşır (`source_role`). Rol hiçbir iddia durumunu değiştirmez.
- Olay kaydı (`proposal.checked`) yalnız kural sürümünü ve neden kodlarını saklar; yanıt metnini ya da kaynak metnini değil.

Kapsam dışı: bir pasajın cümleyi gerçekten desteklediği ve tarihsel anlamı. Bunlar `citation_support` üzerinden insanın kararıdır.

### Dışa aktarma yolları denetimi (2026-12-16)
Model metni hiçbir dışa aktarma yolundan geçmiyor: MCP sunucusu yalnızca `search_evidence` ve sürüm bilgisini sunar; `exportable_support` yalnızca araştırmacının hâlâ geçerli `citation_support` kararlarını listeler; ajan raporu model özetini "taslak" olarak işaretler. Sohbet cevabı kaydedilen bir kanıt olmaz.

## Kim neyi hangi olay hakkında söyledi (kural `relations-1`)

Geçerli bir yer, cümlenin konusu olan olayla aynı olayı anlatıyor demek değildir. 1897 Preveze elçilik açıklaması 1876 ittifak tekzibine, bir gazetenin endişesi bir olay iddiasına, tek bir karakol olayı savaş sorumluluğu hükmüne kaydırılabilir. `src/dhra/relations.py` bunu, araştırmacının kaydettiği ilişkilerle karşılaştırarak yakalar. Metnin kelimelerinden tarihsel anlam çıkarmaz.

**Kayıtlar (olay günlüğü).** `occurrence.defined` (projede bir kişinin tanımladığı olay: ad, tarih aralığı, yer etiketi), `relation.recorded` (bir pasaj için: konuşmacı, yayın, olay, haber tarihi, söz edimi, önerme, kesinlik, ilişki türü; sürümlü, içerik özetiyle), `relation.proposed` (bir modelin adayı; hiçbir şey saymaz, alıntısı pasajda harfiyen geçmeli), `relation.withdrawn`. Bilinmeyen alan boş bırakılır. Olay kimliği tahmin edilmez: olmayan bir olay seçilemez; yer adı olay kimliği değildir (Preveza/Prevesa tek olay, aynı yerdeki iki olay iki olaydır).

**Karar (`judge`, saf işlev).** Girdi: yerin durumu, araştırmacının son kararı, yerdeki geçerli kayıtlar, bekleyen model adayları, cümlenin hedefi (olay + ne söylediği: gerçekleşti / tekzip edildi / endişe / bağlam + isteğe bağlı konuşmacı), onayın bağlandığı sürüm. Çıktı: `allow | review | block`, sıralı neden kodları (engeller önce), sorunlu ilişki, gereken adım, ayrı alanlar (`position_ok`, `relation_check`, `human_decision`, `evidence_transfer`).

| Koşul | Karar |
| --- | --- |
| Kaynak yok / dışlanmış, yer çözülmüyor, metin değişmiş, temsil değişmiş, son karar ret | `block` |
| İlişki başka bir olayı (`event_mismatch`) ya da başka bir konuşmacıyı gösteriyor | `block`, o bağ |
| Tekzip gerçekleşme kanıtı sayılmak isteniyor, endişe/söylenti olay iddiası sayılmak isteniyor, tür uyumsuz | `block` |
| Yalnız model adayı var, ilişki kaydı yok, birden çok ilişki var, hedef belirtilmemiş tekzip, eksik alan (olay, konuşmacı, önerme), ilişki ya da hedef onaydan sonra değişmiş | `review`, aktarım kapalı |
| Geçerli yer + geçerli ilişki + aynı sürüm ve hedef için araştırmacı onayı | `allow`, yalnız onaylı önerme aktarılır |

Geriye dönük bir yazı (ör. 1897'den 1876'yı anlatan) aynı olaya doğrulanmışsa, yayın yılı farklı diye reddedilmez (`retrospective` türü gerçekleşmeyi gösterebilir). Hiçbir şey kayıtlı olmayan yerlerde eski davranış değişmez: yer ve araştırmacı kararı yeter.

**Uygulama.** `citation_support.decide` kararı sunucuda yeniden denetler (`Refused`) ve onayı ilişkinin sürümüne ve hedefe bağlar; aynı karar iki kez gönderilince ikinci onay oluşmaz. `/support/export.json` (ve `exportable_support`) aynı kuralı dışa aktarım anında yeniden uygular: kabul edilenleri ilişkiyle birlikte, tutulanları neden kodlarıyla verir; yalnızca özetler ve kodlar çıkar, kaynak metni çıkmaz. Sohbet cevabında kaydedilmiş farklı olaylara ait yerleri birleştiren cümle `mixed_events`, yalnız model adayına dayanan `relation_unverified` ile işaretlenir; bu bir taslak notudur, kanıt değildir. Günlüğe (`support.judged`, `support.exported`, `proposal.checked`) yalnız kural sürümü, karar, neden kodları ve kimlikler yazılır.

**Şema, geçiş, geri alma.** Yeni olay türleri eklemelidir; eski kayıtlar değişmez ve ilişki kaydı olmayan yerler eskisi gibi çalışır, yani geçiş gerekmez. Eski onayların `relation_id`/hedef alanları yoktur; sonradan o yere tekzip/endişe ilişkisi kaydedilirse bu onay `target_not_set` ile incelemeye düşer (örtülü onay sayılmaz). Geri alma: kodu önceki sürüme almak yeter; yeni olay türleri günlükte kalır ve eski kod onları yok sayar.

**Bu denetimin bittiği yer.** Kod yalnızca kaydedilen ilişkilerin birbiriyle ve cümlenin hedefiyle uyuşup uyuşmadığına bakar. Pasajın gerçekten o olayı anlattığını, konuşmacının doğru yazıldığını, bir önermenin tarihsel olarak doğru olduğunu kimin doğruladığı kaydın `actor` alanındaki araştırmacıdır; DHRA bunu kendisi doğrulamaz.
