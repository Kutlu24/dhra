# Atıf denetimi ve model konumu

- Sohbet cevabının altında DHRA (model değil) hangi atıfların gösterilen alıntılara denk geldiğini, uydurma atıfları ve atıfsız cümleleri listeler; atıf verilen pasaja bağlı iddiaların durumu da görünür.
- Bu denetim alıntının cümleyi gerçekten desteklediğini göstermez; onu okuyarak sen kontrol edersin.
- Okuma listesi taslağının sonuna alıntıların iddia durumu eklenir.
- Modelin nerede çalıştığını yönetici yazar: `DHRA_GLM_LOCATION` veya model girdisinde `"location": "institutional" | "external"`. Yazılmazsa yöntem beyanında "undeclared" görünür.

## Kabul kararı (kural sürümü `admission-2`)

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
