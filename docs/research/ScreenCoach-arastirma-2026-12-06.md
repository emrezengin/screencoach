# ScreenCoach — Araştırma Raporu (6 Aralık 2026)

Amaç: ScreenCoach'u (Samsung Tizen TV ekran süresi koçu + yerel kamera izleyici) bir sonraki seviyeye taşımak için teknik seçenekleri, çocuk gelişimi bulgularını, benzer projeleri ve gizlilik çerçevesini toplamak. Yol haritası `PLAN.md` dosyasındadır.

## Özet

- **En büyük teknik kazanç: oyun süresini kameradan değil konsoldan okumak.** Kameradaki "kumanda elde mi" tespiti kırılgan; PS5'in açık/oyunda bilgisini yerel ağdan veya PSN'den okuyan açık kaynak araçlar var. Kamera yedek sinyal olarak kalmalı.
- **TV'yi kapatmak hâlâ mümkün, ama TV'nin içinden değil.** Home Assistant ve benzeri araçlar TV'yi yerel WebSocket üzerinden `KEY_POWEROFF` ile kapatıyor. Bizim denememiz TV'nin kendi içinden başarısız oldu; Mac'teki izleyiciden bağlanmak (TV'de bir kez "izin ver") denenmemiş en ucuz yol. Yedek: Broadlink IR verici veya HDMI-CEC.
- **Uyarı biçimi çocuğun yaşına göre değişmeli.** 1–5 yaş grubunda "2 dakika kaldı" uyarısı geçişi zorlaştırıyor; rutin, doğal bırakma noktası ve "kararı cihaz verdi" hissi kolaylaştırıyor. Büyük çocuklarda 5 dakika uyarısı ve "bu turu bitir" yaklaşımı öneriliyor.
- **Ekran süresini ödül olarak kazandırmak (ders = oyun dakikası) önerilmiyor.** Uzmanlar bunun ödevi "engel", ekranı "asıl ödül" yaptığını söylüyor. Pomodoro kalsın, ama oyun dakikası ile takas edilmesin.
- **Kamera modeli sadeleşebilir:** YOLOE, sınıfları ("gamepad", "telefon") dışa aktarırken modele gömüyor; 340 MB'lık CLIP bağımlılığı kalkar, CoreML ile Mac'in sinir motorunda daha hızlı çalışır.
- **Ebeveyne bildirim için ntfy** (Synology'de Docker) en uygun: yerel, açık kaynak, tek HTTP isteği. Bildirime fotoğraf konmamalı.
- **Gizlilik:** KVKK m.28/1-a aynı evde yaşayan aile fertleri için yapılan işlemeyi kanun dışında tutuyor; şart, verinin üçüncü kişilere verilmemesi ve veri güvenliği yükümlülüklerine uyulması. Mevcut "görüntü evden çıkmaz" kuralı bu çerçeveyle uyumlu; telefon sayfasına PIN eklemek "güvenlik" şartını güçlendirir.

## 1. Oyun süresini güvenilir ölçmek

**Bugünkü durum:** `vision/watcher.py`, kamerada kumanda + bilekler ile "elde tutuyor" kararı veriyor ve 1 saatlik günlük sayacı başlatıyor. Canlı testte doğrulanmadı; ışık, açı ve oturuş değişince yanlış pozitif/negatif riski yüksek.

**Seçenekler:**
- **ps5-mqtt (yerel ağ):** PS5'in açık/dinlenme durumunu ve (PSN ile) oynanan oyunu MQTT'ye yayınlar; Home Assistant ile kullanılıyor. Oyun başladı/bitti sinyali kameradan çok daha kesin.
- **PlayStation Family ekran süresi:** Sony'nin kendi aile ayarları günlük oyun süresi koyabiliyor; süre dolunca "sadece bildir" veya "oturumu kapat" seçilebiliyor, çocuk ek süre isteyebiliyor. ScreenCoach'un TV'deki görsel sayacı ile Sony'nin kesin kapatması birlikte kullanılabilir.
- **Kamera:** yedek sinyal olarak kalır (telefon kuralı ve "oturuyor" bilgisi için hâlâ gerekli).

**Öneri:** Oyun sayacının kaynağı PS5 durumu olsun; kamera yalnızca PS5 bilgisi yoksa devreye girsin.

## 2. Süre bitince TV'yi kapatmak

Tizen 5.5'te uygulamanın kendisi TV'yi kapatamıyor; TV kendi uzaktan kumanda kanalına (wss 8002) kendi içinden bağlanınca zaman aşımı veriyor. Daha önce "NAS'sız" seçenek seçildi (ekran iyi geceler ekranında kalıyor).

**Yollar (ucuzdan pahalıya):**
1. **Mac'ten WebSocket (`KEY_POWEROFF`).** Home Assistant'ın Samsung entegrasyonu, Tizen'li 2016+ TV'leri yerel REST + WebSocket ile açıp kapatabiliyor ve tuş listesinde `KEY_POWEROFF` var. Mac zaten 7/24 çalışıyor; TV'de bir kez izin vermek yeterli olabilir. **Test edilmedi.**
2. **SmartThings API.** Toplulukta TV açıkken SmartThings üzerinden kapatmanın çalıştığı raporlanıyor; ancak bulut hesabı ve token gerektiriyor — "yerel kalsın" ilkesine ters, son çare.
3. **Broadlink IR verici** (python-broadlink ile yerel): TV'nin kızılötesi kapatma kodunu gönderir; ek donanım ister ama TV yazılımından bağımsızdır.
4. **HDMI-CEC:** PS5 dinlenmeye alınınca TV'nin de kapanması (Anynet+) yalnızca konsol modunda işe yarar.

## 3. Uyarı ve geçiş tasarımı (çocuk gelişimi)

- University of Washington'ın 2016 CHI çalışması (28 aile, iki haftalık günlük): 1–5 yaş çocuklarda iki dakika uyarısı verilen geçişler daha üzücü oldu; rutin, doğal bırakma noktası ve pilin bitmesi gibi "dış neden" geçişi kolaylaştırdı.
- Aynı ekibin "Coco's Videos" çalışması: sonraki içeriği otomatik başlatmak çocuğun kendi kendini düzenlemesini azaltıyor, izleme süresini uzatıyor.
- Büyük çocuklar için uygulamada önerilenler: 5 dakika uyarısı, oyunun doğal bitiş ekranlarını (görev tamam, maç sonu) bırakma noktası olarak önceden anlaşmak, ekrandan sonra hep aynı "sonraki etkinliğe" geçmek.
- KIT'den bir HCI çalışması, çocukların oyun bir kapanış noktasına gelmeden kesilince tatminsiz kaldığını ve ebeveynlerin oyunun durumunu hesaba katmakta zorlandığını vurguluyor.
- Amerikan Pediatri Akademisi, süre dolunca yazılımın kendisinin kapatmasını pratik bir strateji olarak sayıyor.

**ScreenCoach'a yansıması:**
- Profil başına "uyarı stili": *Küçük* (sakin sayaç, bitişte "Süre bitti, ScreenCoach kapattı"), *Büyük* (5 dk + 1 dk uyarısı, son 10 sn kırmızı ekran).
- **"Bu maçı bitir" butonu:** süre bittiğinde bir kez (en fazla 10 dk) "son tur" verilebilir; ebeveyn telefondan onaylar.
- Bitişten sonra kart ekranında hep aynı sonraki adım ("Dişler → kitap → uyku").

## 4. Ödül ve motivasyon

- Verizon'un ebeveynlik rehberi ve onu aktaran haberler: ekran süresini ödül yapmak kısa vadede işe yarıyor, uzun vadede ödev ve ev işlerini "ödüle giden engel" hâline getiriyor, pazarlığı artırıyor. Öneri: ekranı öngörülebilir bir rutin yapmak, ödülleri cihaz dışı seçmek.
- CHADD (DEHB) çalışması ise ödül temelli sistemlerin cezadan daha etkili olduğunu gösteriyor — ama ödülün ekran olması gerekmiyor.

**Sonuç:** "Ders çalış → oyun dakikası kazan" özelliği eklenmesin. Bunun yerine tamamlanan Pomodoro'lar için görünür bir "seri" (streak) ekranı, cihaz dışı bir ödülle eşleştirilebilir.

## 5. Kamera tarafı

- **YOLOE:** sınıflar `set_classes()` ile verilir, `save_prompt_embeddings()` ile kaydedilir; ONNX/OpenVINO/TensorRT/**CoreML** dışa aktarımda sınıflar modele gömülür ve dosya normal bir YOLO modeli gibi yüklenir. Dışa aktarılan model yeni sınıf kabul etmez (değiştirmek için `.pt`'den yeniden dışa aktarılır).
- Kazanım: çalışma anında CLIP gerekmez (SSL sorunu ve 340 MB gider), CoreML ile Mac'te hızlanır.
- Yüz tanıma yapılmamalı. Çocukları ayırmak gerekiyorsa telefon sayfasından "şu an kim oynuyor" seçimi yapılır.

## 6. Ebeveyn bildirimi ve entegrasyon

- **ntfy:** HTTP PUT/POST ile bildirim gönderen açık kaynak servis; resmi Docker imajı var, Synology NAS'ta Docker'da çalıştıranlar var; Android uygulamasının F-Droid sürümü Firebase kullanmıyor. iOS'ta kendi sunucudan anlık bildirim için `upstream-base-url: https://ntfy.sh` gerekiyor — bu yalnızca "yeni mesaj var" sinyalini ntfy.sh üzerinden geçiriyor; yine de içerikte fotoğraf/isim olmasın.
- Erişim kontrolü: `enable-login: true`, kayıt kapalı, yazma hakkı yalnızca ScreenCoach kullanıcısına.
- **Home Assistant/MQTT:** benzer projeler (MedienStop.de: çocuk başına günlük bütçe, izinli saatler, süre bitince TV kapatma; mac-screentime-enforcer: MQTT ile `allowed` konusu) ScreenCoach durumunu MQTT'ye yayınlamanın ileride HA'ya bağlamayı kolaylaştıracağını gösteriyor.

## 7. 7/24 çalışma (NAS)

- go2rtc'nin resmi Docker imajı (`alexxit/go2rtc`) amd64/arm64 destekliyor ve xiaomi kaynağını içeriyor; Synology'de `network_mode: host` ile çalıştırılabilir.
- YOLO çıkarımı NAS CPU'sunda yavaş olabilir; makul yol: go2rtc + ntfy NAS'ta, görüntü analizi Mac'te kalsın.

## 8. Benzer projeler

| Proje | Ne yapıyor | ScreenCoach için ders |
|---|---|---|
| MedienStop.de (HA) | Çocuk profili, günlük TV bütçesi, izinli saatler, otomatik kapatma | Profil + izinli saat penceresi |
| mac-screentime-enforcer | Mac kullanımını MQTT'ye yazar, HA izin vermezse kilitler | MQTT "allowed" konusu modeli |
| TV Parental Control (Homey, MIT) | Telefondan günlük TV kotası | Basit kota arayüzü |
| Nintendo / Family Link / MS Family Safety HA entegrasyonları | Platform kotalarını HA'ya taşıyor | Tek panelde birleşik süre |
| Timekpr-nExT, mqttNanny | Linux/PC süre sınırı | Ek süre/bonus kavramı |

ScreenCoach'un farkı: TV üstünde yerel görsel sayaç + kamera ile telefon/oturma farkındalığı + Pomodoro.

## 9. Gizlilik ve güvenlik

- KVKK m.28/1-a: gerçek kişilerin kendisi veya aynı konutta yaşayan aile fertleriyle ilgili işledikleri veriler, üçüncü kişilere verilmemek ve veri güvenliği yükümlülüklerine uyulmak kaydıyla kanun kapsamı dışında.
- Korunması gerekenler: görüntü/ses evden çıkmasın (mevcut), anlık fotoğraflar kısa sürede silinsin (mevcut), **telefon sayfası LAN'daki herkese açık olmasın** (eksik → PIN), GitHub'a özel veri gitmesin (mevcut tarama).
- Misafir ağındaki cihazlar ScreenCoach'a erişememeli.

## Sınırlamalar

- ps5-mqtt, Mac'ten TV kapatma ve CEC davranışı bu evde test edilmedi; plan adımları önce "dene" adımı içeriyor.
- Çocuk gelişimi bulguları küçük örneklemli (28 aile) ve büyük ölçüde 1–5 yaşa ait.
- Hukuki değerlendirme bilgilendirme amaçlıdır, hukuki görüş değildir.

## Kaynaklar

- KVKK m.28 (Ankara Üniv. ders notu): https://oys.ankara.edu.tr/pluginfile.php/425941/mod_resource/content/4/3.%20B%C3%96L%C3%9CM.pdf
- UW, iki dakika uyarısı (2016): https://www.washington.edu/news/2016/05/05/two-minute-warnings-make-kids-screen-time-tantrums-worse/
- Coco's Videos (Hiniker vd.): https://faculty.washington.edu/alexisr/CocosVideos.pdf
- KIT, oyundan çıkış çalışması: https://publikationen.bibliothek.kit.edu/1000183925/163654540
- AAP, video oyunu süre sınırları: https://www.aap.org/en/patient-care/media-and-children/center-of-excellence-on-social-media-and-youth-mental-health/qa-portal/qa-portal-library/qa-portal-library-questions/setting-screen-time-limits-for-tablets-and-video-games/
- Understood.org, doğal bırakma noktası: https://www.understood.org/articles/screen-time-over-can-child-stop
- Verizon, oyuncu çocuklarda sınır: https://www.verizon.com/about/news/how-limit-screen-time-and-help-your-gamer-build-healthy-habits
- Verizon, ekranı ödül yapmak: https://www.verizon.com/about/parenting/does-screen-time-affect-behavior
- CHADD, DEHB ve ödül: https://chadd.org/attention-article/cracking-the-code-on-motivation-for-children-with-adhd/
- Home Assistant Samsung TV: https://home-assistant.io/integrations/samsungtv
- ha-samsungtv-smart: https://github.com/TheFab21/ha-samsungtv-smart
- SmartThings topluluğu: https://community.smartthings.com/t/samsung-tv-cant-turn-on/114960?page=4
- Ultralytics YOLOE: https://docs.ultralytics.com/models/yoloe
- go2rtc Docker: https://hub.docker.com/r/alexxit/go2rtc
- ntfy Docker: https://hub.docker.com/r/binwiederhier/ntfy ; yapılandırma: https://docs.ntfy.sh/config/
- ntfy Synology deneyimi: https://techenclave.com/threads/ntfy-really-easy-way-to-send-notifications-to-yourself.218179/
- ntfy iOS upstream notu: https://apps.umbrel.com/app/ntfy
- MedienStop.de: https://community.home-assistant.io/t/custom-integration-medienstop-de-fair-tv-time-for-kids-with-budgets-time-windows-and-auto-off/1018839
- mac-screentime-enforcer: https://community.home-assistant.io/t/i-built-a-home-assistant-controlled-screen-time-enforcer-for-kids-on-macs-open-source-looking-for-parent-testers/962348
- TV Parental Control (Homey): https://community.homey.app/t/app-pro-tv-parental-control-daily-tv-time-quota-for-your-kids/161648
- Önceki turlardan: ps5-mqtt, PlayStation Family oyun süresi, python-broadlink, HDMI-CEC, YOLOE/CoreML karşılaştırmaları.

## Yöntem

4 arama turu (~20 sorgu): konsol durumu, TV kapatma, çocuk geçişleri, Pomodoro, KVKK, benzer HA projeleri, ntfy, NAS/Docker. Kütüphane bilgisi Context7 ile Ultralytics resmi dokümanından alındı. Awesome-lists dizininden home-automation / self-hosted listeleri tarandı.
