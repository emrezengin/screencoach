# ScreenCoach — Yol Haritası

Dayanak: `docs/research/ScreenCoach-arastirma-2026-12-06.md`. Döngü: Planla → Geliştir → Kontrol et → Kaydet. Her adım tek başına çalışır halde biter ve ayrı commit olur.

## Bitenler

- [x] TV sayaçları: köşe (HDMI/TV), tam ekran kart, son 10 sn kırmızı ekran + ses
- [x] Pomodoro modu
- [x] Kamera izleyici: telefon 15 dk, kumanda → günlük 1 saat, ayrı sesler, kamera hoparlöründen konuşma, 30 dk'da bir kalan süre
- [x] Anlık fotoğraf, kamera TV'ye dönerse geri çevirme
- [x] GitHub'da özel veri olmadan yayın

## Faz 1 — Sıradaki MVP (küçük, hemen test edilebilir)

1. [x] **Telefon sayfasına PIN.**
   Kabul: PIN'siz istek `401` alır; doğru PIN telefonda hatırlanır; 5 yanlışta 5 dk kilit; TV ekranı ve loopback etkilenmez; izleyici (Mac) bir anahtarla çalışmaya devam eder.
2. [x] **TV'yi Mac'ten kapatma denemesi** (`KEY_POWER`, yalnızca TV açıkken; yerel WebSocket).
   Kabul: TV bir kez izin ister; sonra `vision/tv_power.py off` TV'yi kapatır (test edildi ✓). Uzaktan açma çalışmıyor (standby'da KEY_POWER etkisiz).
3. [x] **"Bu maçı bitir" (tek seferlik son tur).**
   Kabul: süre bitince ekranda "Son tur ister misin?" çıkar; telefondan onaylanınca en fazla 10 dk eklenir; günde bir kez.
4. [x] **Uyarı stili: Küçük / Büyük.**
   Kabul: Küçük'te 5 dk/1 dk uyarıları ve kırmızı geri sayım yok, bitişte sakin "Süre bitti" kartı; Büyük bugünkü davranış.
5. [x] **Ekrana fazla yaklaşınca karart.**
   Kabul: çocuk TV'ye eşik mesafeden yakın birkaç saniye durursa TV kararır, "Ekrandan uzaklaş" yazar ve kamera hoparlöründen söylenir; uzaklaşınca ekran geri gelir. Eşik telefondan/`.env`'den ayarlanır.
6. [x] **Bitişte sabit "sonraki adım" kartı** (ör. "Dişler → kitap → uyku").
   Kabul: metin telefondan düzenlenir, her bitişte aynı kart görünür.

## Faz 2 — Ekran süresini gerçekten kontrol altına almak

Hedef: çocukların ekran süresi kontrol altında olsun. 7 Aralık 2026'da kullanıcı önceliği değiştirdi: izleyici
düzeltmelerinden (18) sonra ebeveynin Telegram'dan haberdar olması (9), toplam ekran süresi (21) ve PS5 oyun
süresi (7); ardından sınırın atlatılamaması (19, 20), durum satırı (22), en son hız (8). **Dosyadaki sıra
çalışma sırasıdır**; 7-9 eski numaralarını korur. Dayanak: 6 Aralık 2026 kalite denetimi.

16. [x] **Belgeleri koda eşitle.** README curl örneğine PIN başlığı, eksik API yolları ve `/api/start` alanları,
    eksik Python paketleri, "Yapı" bölümü; PLAN'daki `KEY_POWEROFF` → `KEY_POWER`.
    Kabul: README'deki her yol ve alan `index.js`'te var; curl örneği PIN açıkken `200` döner. Canlı test: yok.
17. [x] **Test altyapısı** (`node --test` + `python -m unittest`, yeni bağımlılık yok). Servise küçük bir test
    çıkışı; saf izleyici kuralları `vision/rules.py`'ye (ultralytics'siz içe aktarılabilir; `install-agent.sh`
    dosya listesine eklenir). `index.js` bölünmez.
    Kabul: PIN kilidi, Pomodoro planı, uzatma, son tur, günlük bütçe ve yakınlık eşiği testleri geçer; ES6
    belirteci taraması `index.js`'te çalışır. Canlı test: TV'ye yeniden kurulum, sayaç eskisi gibi çalışır.
18. [x] **İzleyicide hataları görünür yap.** Yanlış PIN (401/429) günlüğe yazılır; TV yanıt vermezse "oyun
    başladı" denmez; `hide-ui` isteği izleyiciyi düşürmez; `state.json` atomik yazılır; TV kapatma başarısızsa
    yeniden denenir; `install-agent.sh` başarısızlığı söyler. Adım 17 testinde bulunan iki hata da burada:
    izleyici yeniden başlayınca aynı bitmiş sayaç için TV'yi **yeniden kapatıyor** (`PowerOff.done_at` yalnızca
    bellekte; 6 Aralık'ta iki kez oldu), servis yeniden başlayınca günlük oyun süresi TV'ye yeniden gönderilmiyor.
    Kabul: her biri için test veya komut çıktısı; izleyiciyi yeniden başlatmak bitmiş sayaçta TV'yi kapatmaz. Canlı test: `install-agent.sh` + kamera ile bir oyun başlatma.
9. [x] **Ebeveyn bildirimi: Telegram (telefon iPhone).** Kullanıcı isteği (7 Aralık 2026): ntfy/NAS yerine
   Telegram botu. İzleyici (Mac) yalnızca metin gönderir: süreler ve olay adı; fotoğraf, ses, isim yok. Bot
   anahtarı ve sohbet numarası `vision/.env`'de (git dışı). Python standart kütüphanesi (`urllib`), yeni paket yok.
   Mesajlar: oyun süresi bitti, telefon 15 dk, son tur isteği, günlük ekran sınırı doldu ve her akşam günlük
   özet (oyun dakikası, TV açık kalma süresi; adım 21 ve 7 gelince dolar).
   Kabul: `python vision/notify.py test` iPhone'a mesaj düşürür; olay mesajları testli; Telegram'a ulaşılamazsa
   izleyici durmaz, günlüğe bir kez yazar. Canlı test: iPhone.
21. [x] **Günlük toplam ekran süresi.** Yalnızca oyun değil, TV'nin açık kaldığı toplam süre ve ekrandaki
    uygulama (TV'nin yerel REST arayüzü, `visible`; görüntü okunmaz) gün gün sayılır. Kullanıcı isteği (7 Aralık
    2026): Telegram'a resim yerine ara sıra "TV'de şu an: YouTube (bugün 35 dk)" metni; akşam özetinde TV süresi ve
    en çok kullanılan uygulamalar.
    Kabul: TV açıkken sayaç ilerler, kapalıyken durur, gece yarısı sıfırlanır; Mac yeniden başlasa da korunur;
    ekrandaki uygulama doğru adlandırılır. Canlı test: TV.
    21b. [x] Telefon sayfasında toplam süre ve isteğe bağlı günlük sınır dolunca "Bugünlük ekran süresi bitti" kartı.
    Sınır `.env`'de (`SCREEN_LIMIT_MINUTES`, 0 = yok); kart yalnızca boştaki TV'de, sınır dolunca kol oyun sayacını
    başlatmaz, Telegram'a bir kez. Canlı test: TV'ye yeniden kurulum + düşük sınırla (ör. 1 dk) deneme.
7. [ ] **PS5 durumundan oyun sayacı.** Önce keşif denemesi: yerel ağdan PS5'in durumu okunabiliyor mu, "oyunda"
   ile "yalnızca açık" ayrılabiliyor mu? Sonuç buraya yazılır. PSN (bulut) veya MQTT aracısı/Docker gerekirse
   önce sorulur.
   Kabul: PS5 açıkken günlük oyun sayacı ilerler, dinlenmede durur; kamera yalnızca PS5 bilgisi yoksa devreye
   girer. (Keşif "oyunda" bilgisini veremezse ölçüt "açık/dinlenme" olarak kalır.) Canlı test: PS5 + TV.
19. [ ] **Servis: sınır atlatılamasın.** PIN yoksa telefon sayfasında uyarı; yanlış deneme sayacı zamanla
    sıfırlanır; çalışan sayaç ve "günde bir son tur" hakkı TV yeniden başlayınca korunur (önce TV'de yazılabilir
    dosya yolu denenir); port hatasında yeniden deneme.
    Kabul: PIN'siz kurulumda uyarı görünür; TV fişten çekilip takılınca sayaç ve son tur hakkı aynı kalır.
    Canlı test: TV.
20. [ ] **İzinli saat penceresi.** Pencere dışında (ör. 21:00'den sonra, okul sabahı) oyun sayacı başlamaz,
    "Şimdi oyun saati değil" kartı çıkar.
    Kabul: saatler `.env`'den ayarlanır; pencere mantığı testli; pencere dışında kol/PS5 görülünce kart çıkar.
    Canlı test: kamera/PS5 + TV.
22. [ ] **Telefonda durum satırı.** İzleyici son ne zaman görüldü, kamera karesi geliyor mu, PIN açık mı.
    Kabul: izleyici 60 sn'dir yoksa telefon sayfası bunu yazar; TV'ye ulaşılamazsa eski durum gösterilmez.
    Canlı test: TV.
8. [ ] **YOLOE + CoreML.** "game controller", "cell phone" sınıfları gömülü tek model; CLIP bağımlılığı kalkar.
   Kabul: git dışı yerel test görüntülerinde tespit en az bugünkü kadar; kare süresi ölçülür ve README'ye
   yazılır. Canlı test: kamera.

## Faz 3 — Sonra

10. [ ] Pomodoro serisi (streak) ekranı — oyun dakikasıyla takas yok
11. [ ] "Şu an kim oynuyor" seçimi ile çocuk başına bütçe (yüz tanıma yok)
12. [ ] MQTT durum yayını → ileride Home Assistant
13. [ ] go2rtc + ntfy'yi NAS'a taşıma (analiz Mac'te kalır)
14. [ ] Broadlink IR ile kapatma (adım 2 çalışmazsa)
15. [ ] Haftalık yerel rapor sayfası (yalnızca süreler, görüntü yok) — adım 21'in verisiyle
- [ ] Tek dokunuşluk ön ayarlar ("Hafta içi akşam 30 dk")
- [ ] Planlı otomatik başlatma (her gün aynı saatte uyku sayacı)
- [ ] Sony aile ayarlarıyla birlikte kullanım rehberi (README)
- [ ] `index.js`'i modüllere bölme (Tizen 5.5 servisinde yerel `require` TV'de doğrulanınca)
- [ ] CORS'u daraltma, eslint (yeni bağımlılık; önce sorulur)

## Yapılmayacaklar

- Ders karşılığı oyun dakikası kazandırma (araştırma: ekranı "asıl ödül" yapıyor)
- Yüz tanıma, ses kaydı, görüntünün buluta gitmesi
- SmartThings gibi bulut API'leri (yalnızca başka yol kalmazsa, kullanıcı onayıyla). İstisna: Telegram'a yalnızca
  metin bildirim (kullanıcı isteği, 7 Aralık 2026)

## Öğrenilenler

- 6 Aralık 2026 denetimi: TV'deki API PIN'siz açıktı (`pin.txt` ve `SCREENCOACH_PIN` boş; PIN'siz
  `GET /api/state` → `200`). Kod PIN'i destekliyor ama PIN hiç ayarlanmamış.
- TV'nin REST arayüzü (`:8001/api/v2/applications/<id>`) anahtarsız `running`/`visible` ve uygulama adını veriyor
  (7 Aralık 2026, YouTube ekrandayken `visible: true`). Kurulu uygulama listesi (WebSocket `ed.installedApp.get`)
  bu TV'de zaman aşımına uğradı; uygulama numaraları tek tek denenerek bulundu.
- 7 Aralık 2026 PS5 keşif denemesi (UDP 9302, playactor'ın SRCH mesajı): yanıt yok. PS5 kapalı, dinlenme
  modunda ağ kapalı ya da başka alt ağda olabilir; PS5 açıkken tekrarlanacak.
- Context7'de ps5-mqtt kaydı yok; adım 7 ezberden değil, evdeki ağda keşif denemesiyle başlar.
- İzleyici günlüğündeki hataların tamamı bozuk kamera karesi ("frame error"); çökme yok.
- Testler `tools/test.sh` ile çalışır (Node `node --test` + Python `unittest`, ek paket yok). Servis, sonuna eklenen
  `exports._test` ile test edilir; TV yalnızca `onStart/onRequest/onExit` çağırır (TV'de doğrulandı).
- `vision/install-agent.sh` izleyiciyi yeniden başlatır; adım 18 bitene kadar TV'de "süre bitti + TV'yi kapat"
  ekranı açıkken çalıştırılmamalı, yoksa TV kapanır.

## Açık kontroller

- [x] **PIN ayarlandı** (6 Aralık 2026): TV'de PIN'siz `401`, doğru PIN `200`, telefon sayfası kilit ekranıyla açılıyor

- [ ] Kumanda ve telefon tespiti canlı test edilmedi
- [ ] Kameranın geri çevirmeden sonra koltuğa baktığı teyit edilmedi
