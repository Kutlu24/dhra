# Test sürümünü yayına alma ve rol bazlı yol

Durum 2026-12-15: **plan. Hiçbir şey kurulmadı, hiçbir kurumsal kapı geçilmedi** (`KNOWN_LIMITATIONS.md`).

## 1. Hedef

Hedef: Bern'de beşeri bilimler için üniversite çapında ortak bir araştırma ve öğrenme ortamı. Üç kullanıcı grubu:
öğrenci, araştırmacı, eğitici. Uzman aracı değil, ortak bir platform. Bu, önceki "gelişmiş özellikleri gizle ve
kes" önerisini değiştirir: **özellik silinmez; her gruba kendi yolu gösterilir.** Aynı kod, farklı giriş ekranı.

**Karar (2026-12-15, proje sahibi): hiçbir özellikten vazgeçilmez; üstünlüğümüz çeşitliliktir.** Rakipler tek işte
derinleşiyor (el yazısı, açıklama, literatür, soru-cevap); biz hepsini tek, denetlenebilir bir kanıt katmanında
birleştiriyoruz. Bu yüzden rakip kıyasında "tek tek özellikte geride" olmak bilinçli kabul edilir; ölçüt, uzmanlarla
bütünleşmek ve ortak denetim izini korumaktır.

Gerilim bilinerek yönetilir: platform olmak bakım yükünü artırır (91 modül, 35 menü girdisi) ve kullanım kolaylığını
zorlaştırır. Çözüm menüyü kısaltmak değil, **kullanıcının ilk gördüğünü role göre sınırlamak**.

## 2. Rol bazlı yol (mevcut modüllerden)

| Grup | İlk gördüğü yol | Kullandığı mevcut modüller | Henüz yok |
| --- | --- | --- | --- |
| Öğrenci | Kaynak ekle, soru sor, cevabın dayandığı pasajı gör, atfı kontrol et | `/ingest`, `/chat`, `/evidence`, `/support`, `/teaching` | Rol seçimi, sadeleştirilmiş giriş, ödev/ders bağlamı |
| Araştırmacı | Derlem kur, iddia kaydet, çelişki ve bağımsızlık, eleme, dışa aktarma | `/sources`, `/claims` (karşılaştırma dahil), `/discovery`, `/review`, `/table`, `/flow`, `/standards` | Proje şablonları |
| Eğitici | Ders kaynakları, öğrenciye soru, rubrik, geri bildirim | `/teaching`, `/presentation`, proje paylaşımı | Sınıf/ders kavramı, öğrenci çalışmalarına toplu bakış |

Şu an hesaplarda rol kavramı yok (yalnızca proje üyeliği: okuyucu/sahip). Rol bazlı giriş yeni bir özellik:
kayıt sırasında rol seçimi, role göre ana sayfa ve menü sırası. Hiçbir sayfa kapatılmaz.

## 3. "Test sürümü yayına alınır" ne demek

- Yer: üniversite VM'i (`deploy/vm/`, Caddy + compose). Henüz hiçbir VM'e kurulmadı.
- Giriş: yalnızca SWITCH edu-ID, `DHRA_SWITCH_AFFILIATIONS=unibe.ch` (2026-11-30 kararı). Gerçek SWITCH ile denenmedi.
- Kapsam: sınırlı bir pilot grup; herkese açık değil.
- Amaç: gerçek kullanım verisi toplamak. Ev sunucusundaki günlükler gerçek kullanımı yansıtmaz.

## 4. Senden ve üniversiteden gerekenler

Bunları ben yapamam:

1. VM (Martin'e giden mesaj: VM, DNS/TLS, SWITCH OIDC kaydı, GPUStack anahtarı, güvenlik ve veri koruma kontrolü).
2. SWITCH OIDC kaydı ve kimlik bilgileri; ortak DNS ve sertifika.
3. Üniversitenin güvenlik ve veri koruma incelemesi (benim kendi güvenlik kontrolüm kurumsal değil).
4. Yedek için `age` anahtar çiftinin oluşturulması (`/etc/dhra/backup-recipients.txt` hazır, anahtar çifti yok).
5. Pilot kullanıcıların seçimi ve ne topladığımızın yazılı bilgilendirmesi.

## 5. Benim yapabileceğim, sırayla

1. **CI güvenlik kapısını ikiye bölmek** (yayına alırken yapılacağı 2026-12-04'te kararlaştırılmıştı): her push'ta yalnızca
   düzeltmesi olan kritik/yüksek bulgularda kırmak, sıkı kapıyı yayından önce elle çalıştırmak. **Henüz uygulanmadı;
   kapıyı gevşettiği için açık onay bekliyor.**
2. Rol seçimi ve role göre ana sayfa (silmeden).
3. Kullanım istatistiği: yalnızca sayfa ve rol bazında toplu sayaç, içerik yok, kimlik yok, küçük gruplar gizli.
   Veri koruma açısından kurumsal onay gerekir; onay gelmeden açılmaz.
4. VM kurulum provası: `deploy/vm/smoke.py` ve `check_config.py` ile yerelde bir kez tam kurulum.
5. Kontrol listesindeki bilinenler: yönetici sayfası ve e-posta alan sınırı yok, görsel yüklemede tesseract yok (500),
   boş PDF kabul ediliyor, yük testi yok.

## 6. Çıkış ölçütleri (pilot sonu için; önceden yazılı)

- Pilot grupta en az 10 kişi iki hafta kullanmış; hata ve yardım isteme sayısı kaydedilmiş.
- En çok açılan ve hiç açılmayan sayfalar rol bazında biliniyor; menü kararı bu veriye dayanıyor.
- Üniversite güvenlik ve veri koruma incelemesi tamam; image bulguları için yazılı kurumsal risk kararı var.
- Kullanılabilirlik iddiası yalnızca ölçümle (en az üç kişi, süre, yardım, hata); aksi halde "ölçülmedi".

## 7. Açık kararlar (senin)

- CI kapısının bölünmesine onay.
- Pilotun boyutu ve süresi; hangi birimler.
- Kullanım istatistiğinin kapsamı ve üniversiteyle onayı.
- "SAP" konumlandırması dışarıya söylenecekse neyi kapsadığı (yalnızca beşeri bilimler, araştırma ve öğretim; idari
  süreçler dışında).
