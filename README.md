# ScreenCoach 🌙

Samsung Tizen TV'ler için telefondan kontrol edilen **ekran süresi koçu**: uyku vakti sayacı, Pomodoro ders modu ve
isteğe bağlı kamera ile oyun / telefon takibi. Telefon sayfası ve TV uygulaması tamamen yerel ağda çalışır.

Uyku vakti sayacı: Çocuklar oyun oynarken ya da TV izlerken
ekranın sağ üst köşesinde kalan süre görünür; son 10 saniyede ekran kırmızı yanıp söner ve uyarı sesi çalar,
süre bitince "İyi geceler" ekranı açılır.

Ayrıca **Pomodoro yöntemiyle ders çalışma** modu vardır: TV, çalışma ve mola sürelerini büyük, sade bir ekranda gösterir.

*A phone-controlled bedtime countdown for Samsung Tizen TVs: a small corner timer over the game console or live TV,
a flashing red screen with beeps in the last 10 seconds, a "good night" screen when time is up, and a Pomodoro
study timer.*

| Pomodoro: ders | Pomodoro: mola |
| --- | --- |
| ![Ders zamanı ekranı](docs/work.png) | ![Mola ekranı](docs/break.png) |
| **Pomodoro: tamamlandı** | **Oyun modunda köşe sayacı** |
| ![Tebrikler ekranı](docs/done.png) | ![Köşe sayacı](docs/corner.png) |

<sub>Görüntüler `tools/preview.mjs` ile masaüstü Chrome'da 1920×1080 çizildi; köşe sayacında oyun görüntüsü yerine düz bir
arka plan var.</sub>

## Özellikler

- **Telefondan kontrol:** TV'deki servis yerel ağda `http://TV_IP:8899` adresinde bir kontrol sayfası sunar.
  Ek sunucu, bulut veya hesap gerekmez.
- **Dört mod:**
  - 🎮 **Oyun:** PlayStation gibi HDMI cihazının görüntüsü tam ekran kalır, sayaç sağ üst köşede durur.
  - 📺 **TV:** Canlı yayın üstünde köşe sayacı; kanal +/− tuşları çalışmaya devam eder.
  - **Tam ekran:** YouTube/Netflix gibi uygulamalar için aralıklarla tam ekran hatırlatma kartları
    (30, 15, 10, 5, 2 ve 1 dakika kala).
  - 📚 **Ders (Pomodoro):** Ders → kısa mola → ders … ve her 4 turda bir uzun mola. Süreler ve tur sayısı telefondan
    ayarlanır (varsayılan 25 / 5 / 15 dk, 4 tur). Ekranda ilerleme halkası, tur noktaları, sıradaki adım ve saat
    görünür; geçişlerde yumuşak bir zil çalar. Telefondan duraklatılıp devam ettirilebilir.
- 5 dakika kala sayaç turuncu, 1 dakika kala kırmızı olur.
- **Son 10 saniye (Oyun ve TV modları):** tüm ekran kırmızı yanıp söner, ortada kalan saniye yazar, her saniye uyarı sesi çalar.
- **Süre bitince:** "İyi geceler" ekranı açılır; kumandayla kapatılamaz, telefondan **İptal** veya **+5 dk** ile kapanır.
  Telefonda yazılan **"Sırada"** satırı (ör. "Dişler → kitap → uyku") her bitiş ekranında aynı görünür.
- **Uyarı stili:** *Büyük çocuk* (5 dk / 1 dk renkleri, son 10 sn kırmızı ekran, hatırlatma kartları) veya
  *Küçük çocuk* (köşede sayı yok, renk/ses geri sayımı yok, sakin "Süre bitti" ekranı). Küçük çocuklarda geri sayım
  uyarılarının geçişi zorlaştırdığına dair bulgu için `docs/research/` klasörüne bakın.
- **"Bu maçı bitir":** Bitiş ekranında çocuk kumandada **OK**'e basarak günde bir kez 10 dakikalık son tur isteyebilir;
  telefonda **Onayla / Reddet** çıkar.
- **Süre bitince TV'yi kapat (Mac ile):** Telefonda işaretlenirse kamera izleyicisi bitişten 1 dakika sonra TV'yi
  yerel ağdan kapatır (son tur isteği bekleniyorsa 2 dakika daha bekler). TV kapanmazsa dakikada bir, en fazla 3 kez
  yeniden dener. Her bitiş için yalnızca bir kez kapatır: izleyici yeniden başlasa ya da TV yeniden açılsa da aynı
  bitiş için tekrar kapatmaz (`vision/power.json`, git dışı). Bir kez eşleştirme gerekir:
  `vision/.venv/bin/python vision/tv_power.py pair` → TV'de **İzin ver**. Uzaktan açma desteklenmez.
- **Ekrana fazla yaklaşınca (kamera ile):** Çocuk TV'ye çok yaklaşırsa ekran kararır, "Ekrandan uzaklaş" yazar ve
  kamera hoparlöründen söylenir; geri çekilince ekran açılır. Telefonda **Yakınlık ayarı yap** ile bir kez ayarlanır
  (çocuk "fazla yakın" sayılan yerde dururken basılır). Yalnızca o kişinin konumu ve boyu (3 sayı) saklanır.
- Köşe sayacı ve ders ekranı Geri tuşuyla kapatılırsa 10 saniye içinde geri gelir.
- Süre bitti ("İyi uykular") ekranı kumandayla kapatılırsa (uzun Geri / Home) birkaç saniye içinde geri gelir;
  yalnızca telefondan İptal ya da süre uzatma onu kaldırır.

## Kamera ile takip (isteğe bağlı)

`vision/` klasöründeki izleyici bir kameradan birkaç saniyede bir kare alır ve YOLO modelleriyle (ultralytics
`yolo11n`, `yolo11n-pose`, kol için açık sözlüklü `yolov8s-worldv2`) odaya bakar. Kareler Mac'te bellekte işlenir,
kaydedilmez ve dışarı gönderilmez; TV'ye yalnızca kısa komutlar gider. TV kapalıyken kamera okunmaz.

| Kural | Ne olur |
| --- | --- |
| Elde telefon (15 dk, kısa aralar sayılmaz) | Her zaman: TV'de "15 dakikadır telefondasın. Hadi biraz ara ver!" uyarısı |
| Elde oyun kolu | Oyun modunda köşe sayacı otomatik başlar; **günde toplam 60 dk**. Süre bitince aynı gün kol tekrar görülürse "Bugünlük oyun süresi bitti" ekranı |
| Ders sırasında masada eksik çocuk (90 sn) | "Masaya dön, ders zamanı!" (kamera masaya bakıyorsa açılır) |
| Ders sırasında baş masada (3 dk) | "Uyuma! Kalk, biraz esne ve devam et." (kamera masaya bakıyorsa açılır) |

**Kamera hoparlörü:** Uyarılar ayrıca kameranın kendi hoparlöründen (go2rtc çift yönlü ses) zil + Türkçe sesli mesaj
olarak söylenir; sesler macOS'un çevrimdışı Türkçe sesiyle (`say -v Yelda`) `vision/make_sounds.sh` tarafından üretilir.
Oyun sırasında her 30 dakikada bir ve son 5 dakikada kalan süre iki kez sesli söylenir.

**Anlık fotoğraf:** Uyarılarla, oyun başlarken ve kalan süre duyurularında kameranın o anki karesi TV'nin sol alt
köşesinde 15 saniye boyunca polaroid gibi gösterilir ("Seni görüyorum!"). Kare yalnızca yerel ağda Mac'ten TV'ye gider,
TV onu yalnızca kendisine (127.0.0.1) verir ve süre bitince bellekten siler. `PHOTO_ON_TV=0` ile kapatılabilir.

TV'de de her uyarının kendi sesi vardır: telefon için hızlı tiz "bip-bip-bip", masaya dön için iki ton zil, uyuma için yükselen
uyandırma notaları, oyun başlarken kısa neşeli iki nota, oyun süresi bitince alçalan "üzgün trombon".

**Kamera yönü:** Kameranın kendi hareket takibi onu TV'ye çevirirse (TV görüntüsü sürekli "hareket ettiği" için olur),
izleyici kadrajın normal görünümden saptığını fark eder ve kameranın yerel miio arayüzündeki kafa kalibrasyonu
komutuyla onu merkeze geri döndürür. Bunun için `vision/.env` içinde `CAMERA_IP` ve kameranın cihaz anahtarı
`CAMERA_TOKEN` gerekir (anahtar yalnızca bu git dışı dosyada tutulur). Kamerayı, motor merkezdeyken koltuğa bakacak
şekilde yerleştirin.

Günlük oyun süresi `vision/state.json` dosyasında tutulur ve telefon sayfasında görünür (kamera görüntü vermese de).
İzleyici günlüğü (`watcher.log`) yanlış PIN'i ve kameradan kare gelmemesini başladığında ve düzeldiğinde birer satırla
yazar. Tüm süreler ve eşikler
`vision/.env` dosyasından değiştirilebilir.

**Telegram bildirimleri (isteğe bağlı):** İzleyici ebeveynin telefonuna bir Telegram botu üzerinden kısa metin
gönderir: oyun süresi bitti, telefon 15 dakikayı geçti, son tur istendi ve her akşam `SUMMARY_AT` saatinde (varsayılan
21:00) günlük özet ("📊 Bugün: oyun 42 dk."). Yalnızca süreler ve olay gider; fotoğraf, ses ya da isim gitmez. Mesajlar
Telegram'ın sunucularından geçer. Her olay için bir kez gönderilir (`vision/alerts.json`, git dışı; izleyici yeniden
başlasa da tekrarlanmaz); internet yoksa izleyici durmaz, 5 dakikada bir yeniden dener. Kurulum: Telegram'da
@BotFather'a `/newbot` yazın, verilen anahtarı `vision/.env` içinde `TELEGRAM_BOT_TOKEN=` satırına yazın, bota `/start`
gönderin, sonra `vision/.venv/bin/python vision/notify.py chat` (sohbeti bulup `TELEGRAM_CHAT_ID` yazar) ve
`… notify.py test` çalıştırın; ardından `vision/install-agent.sh`.

**Ekran süresi:** İzleyici TV açıkken dakikada bir TV'nin yerel arayüzüne (`:8001`) ekranda hangi uygulamanın olduğunu
sorar (YouTube, Netflix, Prime Video, Disney+, Spotify, Apple TV, HBO Max, İnternet; diğerleri `TV_APPS_EXTRA` ile
eklenir). Yalnızca uygulamanın adı okunur, TV'deki görüntü okunmaz. TV'nin açık kaldığı toplam süre ve uygulama başına
dakikalar gün gün `vision/usage.json` dosyasında tutulur (git dışı). Hiçbir uygulama ekranda değilse "TV yayını / HDMI"
sayılır. `NOW_REPORT_MINUTES` (varsayılan 30) dakikada bir Telegram'a "📺 TV'de şu an: YouTube (bugün 35 dk)." gider
(0 kapatır); akşam özeti TV süresini ve en çok kullanılan üç uygulamayı da içerir. Bugünkü toplam süre telefon
sayfasında da görünür. İsteğe bağlı günlük sınır: `vision/.env` içinde `SCREEN_LIMIT_MINUTES=120` (0 = sınır yok).
Sınır dolunca TV'de "Bugünlük ekran süresi bitti. Yarın görüşürüz!" kartı çıkar (kumandayla kapatılırsa 10 dakikada
bir yeniden gelir, `SCREEN_LIMIT_REPEAT_SECONDS`), kol görülünce oyun sayacı başlamaz ve ebeveyne bir kez Telegram
mesajı gider. Çalışan bir sayaç, ders ya da bitiş ekranı kesilmez; kart onlar bitince gelir.

![Uyarı bandı](docs/nudge.png)

**Kurulum (macOS):**

1. [go2rtc](https://github.com/AlexxIT/go2rtc) ikili dosyasını `vision/bin/go2rtc` olarak koyun. Xiaomi kameralar için
   go2rtc'nin web arayüzünden (`http://127.0.0.1:1984`) Mi Home hesabıyla giriş yapın ve kamerayı `calisma` adıyla
   ekleyin. RTSP veren kameralarda `rtsp://…` adresi yeterlidir.
2. `python3 -m venv vision/.venv && vision/.venv/bin/pip install ultralytics requests python-miio samsungtvws git+https://github.com/ultralytics/CLIP.git`
   (`python-miio` kamerayı geri çevirmek, `samsungtvws` TV'yi kapatmak için; `vision/install-agent.sh` hepsini kendi kurar)
3. `vision/.env.example` dosyasını `vision/.env` olarak kopyalayıp TV adresini ve kuralları yazın.
4. `vision/start.sh --verbose` ile elle başlatın ya da `vision/install-agent.sh` ile Mac açılışında kendiliğinden
   başlayan bir LaunchAgent olarak kurun (macOS arka plan programlarının Belgeler klasörünü okumasına izin vermediği için
   çalışan kopya `~/Library/Application Support/ScreenCoach` altına kopyalanır; kod değişince betiği yeniden çalıştırın). Kamera açısını kontrol etmek için `--debug` işaretli karelerini
   `vision/snapshots/` klasörüne kaydeder.

Gizlilik notu: Xiaomi kameralarda görüntü yerel ağdan alınır; go2rtc her bağlantıda yalnızca oturum anahtarı için
Xiaomi sunucusuna kısa bir istek yapar. Kameranın kendi internet erişimi router'dan kapatılırsa (bulut kaydı ve
uzaktan izleme de kapanır) görüntü evden çıkamaz; go2rtc bu durumda da çalışır.

## Sınırlar

- Samsung TV'ler başka bir uygulamanın **üstüne** çizim yapılmasına izin vermez. Köşe sayacı, uygulamanın HDMI/TV
  görüntüsünü kendi arkasında göstermesiyle (TVWindow API) çalışır. Bu yüzden YouTube/Netflix gibi uygulamaların
  üstünde köşe sayacı yoktur; onlar için tam ekran kart modu vardır.
- Tizen 5.5'te TV üzerindeki bir uygulama TV'nin kendi güç tuşuna basamaz. TV'yi kapatma bu yüzden Mac'teki
  izleyici üzerinden yapılır; izleyici çalışmıyorsa TV "İyi geceler" ekranında kalır.

Test edilen cihaz: 2020 model Samsung Crystal UHD (Tizen 5.5). Tizen 5.0 ve sonrası TV'lerde çalışması beklenir.

## Kurulum

TV'de **Developer Mode** açık olmalı (Uygulamalar ekranında `12345` → Developer Mode **On**, Host PC IP olarak
bilgisayarınızın IP'si, ardından TV'yi 60 saniye fişten çekin). Uygulama bir Samsung imza sertifikasıyla
imzalanıp kurulmalıdır. İki yol:

**Önce PIN belirleyin.** Telefon sayfası ve API bir PIN ister; böylece ağdaki başka biri (ör. misafir) sayacı
değiştiremez. PIN `app/service/pin.txt` ve `vision/.env` dosyalarına yazılır, ikisi de git'e girmez:

```sh
tools/set-pin.sh            # PIN'i siz girersiniz (4-8 rakam)
tools/set-pin.sh --random   # rastgele 6 haneli PIN üretir ve ekrana yazar
```

PIN'i değiştirince TV uygulamasını yeniden kurun ve izleyiciyi yeniden başlatın (`vision/install-agent.sh`).
Telefon PIN'i ilk girişte hatırlar. Aynı adresten 5 yanlış denemede 5 dakika kilitlenir. TV'nin kendi ekranı PIN
istemez. `pin.txt` yoksa API eski hâliyle açık çalışır.

**A) [AeroTizen](https://github.com/helalaou/AeroTizen) komut satırı aracıyla** (Tizen Studio gerekmez):

```sh
./aerotizen --tv TV_IP certs                    # Samsung hesabıyla imza sertifikası oluşturur (bir kez)
./aerotizen --tv TV_IP install /yol/screencoach/app
./aerotizen --tv TV_IP launch ScrnCoach1.Screen  # servisi ilk kez başlatır
```

**B) Tizen Studio ile:** `app` klasörünü Tizen web projesi olarak içe aktarın, Samsung sertifikasıyla imzalayıp TV'ye
kurun.

Kurulumdan sonra servis her TV açılışında kendiliğinden başlar. Kontrol sayfası açılmazsa TV'de uygulama listesinden
**ScreenCoach**'u bir kez açın; ekranda telefondan açılacak adres de yazar.

## Kullanım

Telefonda `http://TV_IP:8899` adresini açın (Safari → Paylaş → Ana Ekrana Ekle ile uygulama gibi kullanılabilir),
modu ve süreyi seçip **Başlat**'a basın.

### HTTP API

Tüm `/api/` istekleri `X-ScreenCoach-Pin: <PIN>` başlığı ister (TV'nin kendisi hariç). PIN yoksa `401`, kilitliyse `429` döner.

| Yöntem | Yol | Gövde (JSON) |
| --- | --- | --- |
| `GET` | `/api/state` | — |
| `POST` | `/api/start` | `{"message": "Uyku vaktine", "minutes": 30, "mode": "corner" \| "card", "source": "hdmi" \| "tv"}`; isteğe bağlı: `"style": "big" \| "small"`, `"powerOff": true`, `"nextStep": "Dişler → kitap → uyku"`, `"label"` (kart başlığı), `"finalText"` (bitiş metni), `"cardSeconds": 15`, `"stay": true` (sayaçsız kart kapanmaz) |
| `POST` | `/api/start` (ders) | `{"mode": "pomodoro", "message": "Odaklan!", "work": 25, "shortBreak": 5, "longBreak": 15, "rounds": 4}` |
| `POST` | `/api/pause` / `/api/resume` | — (yalnızca ders modunda) |
| `POST` | `/api/nudge` | `{"kind": "absent" \| "phone" \| "sleep", "text": "isteğe bağlı", "anytime": false}` (`anytime` olmadan yalnızca ders bölümünde gösterilir) |
| `POST` | `/api/photo` | `{"image": "<base64 JPEG>", "seconds": 15, "caption": "Seni görüyorum!"}` (görüntü yalnızca TV'nin kendisine verilir) |
| `POST` | `/api/game-status` | `{"used": 20, "limit": 60}` (telefon sayfasında gösterilir) |
| `POST` | `/api/screen-status` | `{"used": 95, "limit": 120}` bugünkü TV açık süresi, `limit` 0 = sınır yok (telefon sayfasında gösterilir) |
| `POST` | `/api/wifi` | `{"on": true}` misafir WiFi QR kodunu TV'de 10 dk tam ekran gösterir, `false` kapatır. Sayacı etkilemez. Kod `app/wifi.png` dosyasından gelir (git dışı, WiFi şifresini içerir); dosya yoksa telefon sayfasında düğme görünmez |
| `POST` | `/api/extend` | `{"minutes": 5}` |
| `POST` | `/api/stop` | — |
| `POST` | `/api/last-round` | `{"action": "ask" \| "approve" \| "deny"}` (`ask` TV kumandasından, diğerleri telefondan); yanıt `{"ok": true}` |
| `POST` | `/api/dismiss` | `{"id": 3}` (TV ekranı kapatılabilen bir kartı kapatırken gönderir) |
| `POST` | `/api/near` | `{"on": true}` (izleyici: çocuk ekrana fazla yakın; 15 sn yenilenmezse kendiliğinden kalkar) |
| `POST` | `/api/near-calibrate` | — (telefon: yakınlık ayarı iste) |
| `POST` | `/api/near-calibrated` | `{"ok": true, "text": "Yakınlık ayarı kaydedildi ✓"}` (izleyicinin yanıtı) |
| `POST` | `/api/hide-ui` | — (izleyici servisi uyandırmak için uygulamayı açtıysa ekran kendini kapatır) |

Geçersiz gövde `400`, bilinmeyen yol `404` döner. `GET /api/photo` yalnızca TV'nin kendisine (127.0.0.1) yanıt verir.

`minutes: 0` sayaçsız tek bir mesaj kartı gösterir. Örnek:

```sh
curl -X POST -H 'Content-Type: application/json' -H 'X-ScreenCoach-Pin: PIN' \
  -d '{"message":"Uyku vaktine","minutes":20,"mode":"corner","source":"hdmi"}' \
  http://TV_IP:8899/api/start
```

## Test

```sh
tools/test.sh
```

Ek paket gerektirmez (Node 20+ ve Python 3). Sözdizimini kontrol eder, TV servisinin saf mantığını (`node --test`:
PIN kilidi, Pomodoro planı, sayaç, uzatma, son tur) ve kamera izleyicisinin kurallarını (`unittest`: günlük oyun
bütçesi, ekrana yakınlık eşiği, "elde tutuyor" ve masa kuralları) dener. Ayrıca `app/service/index.js`'te Tizen 5.5'in
Node v4'ünün çalıştıramayacağı ES2015+ söz dizimi veya API olup olmadığına bakar. Gerçek TV, PS5 ve kamera davranışı
bu testlerin dışındadır.

## Yapı

```
app/
  config.xml          Tizen paketi: arayüz uygulaması + açılışta başlayan arka plan servisi
  index.html          TV ekranı: köşe sayacı, kartlar, son 10 saniye uyarısı
  service/index.js    Arka plan servisi (Node v4 uyumlu ES5): sayaç, hatırlatmalar, HTTP API
  service/page.html   Telefon kontrol sayfası
tools/make_icon.py    Uygulama simgesini üretir
tools/preview.mjs     TV ekranını masaüstü Chrome'da çizip README görüntülerini üretir (macOS)
tools/set-pin.sh      Telefon sayfasının PIN'ini yazar (app/service/pin.txt ve vision/.env; ikisi de git dışı)
tools/test.sh         Tüm testler (TV, PS5 ve kamera gerekmez)
tests/                service.test.js (TV servisi, node --test), test_rules.py ve test_notify.py (unittest)
vision/watcher.py     Kamera ile takip (YOLO): telefon, oyun kolu, ders kuralları; TV'ye /api/nudge ve /api/start
vision/rules.py       İzleyicinin saf kuralları (günlük bütçe, yakınlık, elde tutma); kamera/model olmadan test edilir
vision/tv_power.py    TV'yi Mac'ten yerel ağ üzerinden kapatır (pair / status / off)
vision/notify.py      Ebeveyne Telegram metin bildirimi (chat / test); yalnızca süreler, görüntü yok
vision/start.sh       go2rtc + izleyiciyi başlatır
vision/install-agent.sh  İzleyiciyi Mac açılışında başlayan LaunchAgent olarak kurar / günceller
vision/make_sounds.sh    Kamera hoparlörü için zil + Türkçe sesli mesaj dosyalarını üretir
docs/                 Ekran görüntüleri
```

## Lisans

MIT
