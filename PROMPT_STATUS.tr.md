# DHRA promptlarının gerçekleşme durumu — 3 Aralık 2026

Kapsam: Downloads içindeki `DHRA_Final_Master_Development_Prompt.md`, `DHRA_Agent_A_Prompt_v2.md` ve `DHRA_Agent_B_Prompt_v2.md`. Addendum değerlendirmeye alınmadı. Güncel kod tabanı: `master` dalı `3112367`, akademik dal `930b7ee`, güvenlik dalı `5bbae85` ve koordinasyon kayıtları. Bu belge kurumsal onay veya release kararı değildir. Ayrıntılı güvenlik raporları erişimi kısıtlı yerel çalışma ağacında tutulur.

| Prompt / aşama | Durum | Kanıt ve açık nokta |
|---|---|---|
| Master Phase 0: mimari, özellik, boşluk, risk, VM, yol haritası | Tamamlandı, tarihsel taban | `docs/phase0/academic/` ve erişimi kısıtlı Agent B çalışma ağacındaki güvenlik raporları. Raporların tabanı `a39dfb8`; sonraki değişiklikler için yeniden değerlendirme gerekir. |
| Agent A Phase 0: yedi akademik teslim | Tamamlandı | `docs/phase0/academic/` altında yedi belge; yerel koordinasyon kaydında başlangıç testi 524 geçti, 1 atlandı, 11 e2e seçilmedi. |
| Agent B Phase 0: yedi güvenlik teslim | Tamamlandı | Ayrıntılı raporlar erişimi kısıtlı `dhra-security` çalışma ağacında; inceleme kayıtları `dhra-coordination` çalışma ağacında. |
| Akademik sonraki aşamalar | Kısmi | Master sonrası araştırma bütünlüğü, literatür keşfi ve inceleme işlevleri `master` dalına eklendi; akademik matrisin tüm hedefleri doğrulanmış veya bitmiş değildir. |
| B: kimlik, oturum, model erişimi, parser, olay günlüğü, yedek | Kısmi | `master` üzerinde düzeltme commitleri `27c8f5e`–`f9a1525` ve önceki güvenlik birleşimleri; kurumsal kimlik ve GPU gerçek ortamda sınanmadı. |
| B: VM sağlık kontrolü, demo verisi, smoke ve işletim belgeleri | Kaynağa eklendi | Yerel test kanıtı aşağıda. VM üzerinde çalıştırılmadı. |
| B: bağımsız sızma testi, kurumsal onay, üretim kurulumu, Gate B–D | Engelli | Yazılı izin, staging kapsamı, IT/GPU sahibi ve bağımsız tester gerekiyor. `RELEASE_CHECKLIST.md`. |

## Bu dalın doğrulaması

- `PYTHONPATH=src:. /home/kutlu/my-projects/dhra/.venv/bin/pytest -q`: **635 passed, 1 skipped, 11 deselected**, yerel Python 3.14.7, 3 Aralık 2026. E2E tarayıcı testleri çalıştırılmadı.
- Son eşzamanlı compliance commit’i (`86953fe`) eklendikten sonra ilgili erişim ve compliance testleri: **28 passed**.
- `sh -n` (entrypoint, backup, restore), `python3 -m py_compile deploy/vm/smoke.py`, `git diff --check`: geçti.
- `DHRA_DOMAIN=staging.example.invalid docker compose -f deploy/vm/docker-compose.yml config --no-env-resolution --quiet`: geçti. Bu image build veya container çalıştırma testi değildir.

## Sonraki somut engeller

1. `RELEASE_CHECKLIST.md` içindeki Gate A–D maddelerinin gerçek ortamda kanıtlanması ve imzalanması.
2. Bağımsız güvenlik testi için erişimi kısıtlı Agent B güvenlik test planına göre yazılı yetki.
3. Gerçek VM'de restore, rollback, kapasite, TLS/VPN ve SWITCH/GPU yönlendirme denemesi.
4. SBOM, image taraması, bağımlılık ve secret taraması; imajların ve model artefaktının sürüm/digest sabitlemesi.
5. Veri sınıflandırması, dış uçlara gönderim, paylaşılan projelerde silme ve anahtar yaşam döngüsü için kurum/owner kararları.

Phase 0 belgelerindeki açık bulguların bazıları sonradan giderildi. Eski satırları sanki güncel kod açığıymış gibi okumayın; `REMEDIATION.md` ve bu durum kaydıyla birlikte değerlendirin.

4 Aralık VM öncesi doğrulama: yerel imaj ve sentetik Compose kontrolü, yapılandırma denetleyicisi, Python ve imaj SBOM’ları ile bağımlılık/sır taramaları `docs/security/PRE_VM_VERIFICATION.md` içinde kaydedildi. İmajın işletim sistemi taramasında çözülmemiş bulgular bulundu; Gate B açık kalır. Ayrıntılı bulgu değerlendirmesi erişimi kısıtlı Agent B çalışma ağacındadır.
`3112367` üzerine yeniden birleştirilen kaynakta 657 test geçti, 1 atlandı; 11 tarayıcı testi çalıştırılmadı. Yerel imaj taraması daha önceki `cb60b26` tabanına aittir.

4 Aralık son güvenlik takibi: `db6cfdb` üzerine taşınan düzeltmelerde 669 çevrimdışı test geçti, 1 atlandı; 11 tarayıcı testi çalıştırılmadı. Güncel kaynakla oluşturulan yerel imaj ve kaynak güvenlik taramaları `docs/security/PRE_VM_VERIFICATION.md` içinde; Debian imaj bulguları nedeniyle Gate B hâlâ **FAIL**. İç VM profili artık harici model/ses uçlarını ve çevrim içi TTS'yi yapılandırma denetiminde reddediyor. Bu kayıt üretim VM'sinde doğrulama veya bağımsız sızma testi yerine geçmez.
