# Uyku Vakti 🌙

Samsung Tizen TV'ler için telefondan kontrol edilen **uyku vakti sayacı**. Çocuklar oyun oynarken ya da TV izlerken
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
- Köşe sayacı ve ders ekranı Geri tuşuyla kapatılırsa 10 saniye içinde geri gelir.

## Kamera ile ders takibi (isteğe bağlı)

`vision/` klasöründeki izleyici, ders sırasında bir kameradan birkaç saniyede bir kare alır ve YOLO modelleriyle
(ultralytics `yolo11n`, `yolo11n-pose`) masaya bakar. Yalnızca Pomodoro'nun **ders** bölümlerinde çalışır; molada ve
ders yokken kameraya bağlanmaz. Kareler bellekte işlenir, kaydedilmez.

| Durum | TV'de çıkan uyarı |
| --- | --- |
| Beklenen sayıda çocuk masada değil (90 sn) | "Masaya dön, ders zamanı!" |
| Bir çocuğun yanında telefon var | "Telefonu bırak, derse odaklan!" |
| Baş uzun süre masada / öne eğik (3 dk) | "Uyuma! Kalk, biraz esne ve devam et." |

![Uyarı bandı](docs/nudge.png)

**Kurulum (macOS):**

1. [go2rtc](https://github.com/AlexxIT/go2rtc) ikili dosyasını `vision/bin/go2rtc` olarak koyun. Xiaomi kameralar için
   go2rtc'nin web arayüzünden (`http://127.0.0.1:1984`) Mi Home hesabıyla giriş yapın ve kamerayı `calisma` adıyla
   ekleyin. RTSP veren kameralarda `rtsp://…` adresi yeterlidir.
2. `python3 -m venv vision/.venv && vision/.venv/bin/pip install ultralytics requests`
3. `vision/.env.example` dosyasını `vision/.env` olarak kopyalayıp TV adresini, çocuk sayısını ve isterseniz masa
   bölgesini (`DESK_ZONE`) yazın.
4. `vision/start.sh --verbose` ile başlatın. Kamera açısını kontrol etmek için `--debug` işaretli karelerini
   `vision/snapshots/` klasörüne kaydeder.

Not: Xiaomi kameralarda görüntü yerel ağdan alınır, ama go2rtc her bağlantıda oturum anahtarı için Xiaomi sunucusuna
kısa bir istek yapar.

## Sınırlar

- Samsung TV'ler başka bir uygulamanın **üstüne** çizim yapılmasına izin vermez. Köşe sayacı, uygulamanın HDMI/TV
  görüntüsünü kendi arkasında göstermesiyle (TVWindow API) çalışır. Bu yüzden YouTube/Netflix gibi uygulamaların
  üstünde köşe sayacı yoktur; onlar için tam ekran kart modu vardır.
- Tizen 5.5'te TV üzerindeki bir uygulama TV'nin kendi güç tuşuna basamaz; süre bitince TV **otomatik kapanmaz**,
  "İyi geceler" ekranında kalır.
- Kontrol sayfasında şifre yoktur: aynı yerel ağdaki herkes sayaç başlatabilir.

Test edilen cihaz: 2020 model Samsung Crystal UHD (Tizen 5.5). Tizen 5.0 ve sonrası TV'lerde çalışması beklenir.

## Kurulum

TV'de **Developer Mode** açık olmalı (Uygulamalar ekranında `12345` → Developer Mode **On**, Host PC IP olarak
bilgisayarınızın IP'si, ardından TV'yi 60 saniye fişten çekin). Uygulama bir Samsung imza sertifikasıyla
imzalanıp kurulmalıdır. İki yol:

**A) [AeroTizen](https://github.com/helalaou/AeroTizen) komut satırı aracıyla** (Tizen Studio gerekmez):

```sh
./aerotizen --tv TV_IP certs                    # Samsung hesabıyla imza sertifikası oluşturur (bir kez)
./aerotizen --tv TV_IP install /yol/uyku-vakti/app
./aerotizen --tv TV_IP launch UykuVakt01.Mesaj  # servisi ilk kez başlatır
```

**B) Tizen Studio ile:** `app` klasörünü Tizen web projesi olarak içe aktarın, Samsung sertifikasıyla imzalayıp TV'ye
kurun.

Kurulumdan sonra servis her TV açılışında kendiliğinden başlar. Kontrol sayfası açılmazsa TV'de uygulama listesinden
**Uyku Vakti**'ni bir kez açın; ekranda telefondan açılacak adres de yazar.

## Kullanım

Telefonda `http://TV_IP:8899` adresini açın (Safari → Paylaş → Ana Ekrana Ekle ile uygulama gibi kullanılabilir),
modu ve süreyi seçip **Başlat**'a basın.

### HTTP API

| Yöntem | Yol | Gövde (JSON) |
| --- | --- | --- |
| `GET` | `/api/state` | — |
| `POST` | `/api/start` | `{"message": "Uyku vaktine", "minutes": 30, "mode": "corner" \| "card", "source": "hdmi" \| "tv"}` |
| `POST` | `/api/start` (ders) | `{"mode": "pomodoro", "message": "Odaklan!", "work": 25, "shortBreak": 5, "longBreak": 15, "rounds": 4}` |
| `POST` | `/api/pause` / `/api/resume` | — (yalnızca ders modunda) |
| `POST` | `/api/nudge` | `{"kind": "absent" \| "phone" \| "sleep", "text": "isteğe bağlı"}` (yalnızca ders bölümünde gösterilir) |
| `POST` | `/api/extend` | `{"minutes": 5}` |
| `POST` | `/api/stop` | — |

`minutes: 0` sayaçsız tek bir mesaj kartı gösterir. Örnek:

```sh
curl -X POST -H 'Content-Type: application/json' \
  -d '{"message":"Uyku vaktine","minutes":20,"mode":"corner","source":"hdmi"}' \
  http://TV_IP:8899/api/start
```

## Yapı

```
app/
  config.xml          Tizen paketi: arayüz uygulaması + açılışta başlayan arka plan servisi
  index.html          TV ekranı: köşe sayacı, kartlar, son 10 saniye uyarısı
  service/index.js    Arka plan servisi (Node v4 uyumlu ES5): sayaç, hatırlatmalar, HTTP API
  service/page.html   Telefon kontrol sayfası
tools/make_icon.py    Uygulama simgesini üretir
tools/preview.mjs     TV ekranını masaüstü Chrome'da çizip README görüntülerini üretir (macOS)
vision/watcher.py     Kamera ile ders takibi (YOLO), uyarıları TV'ye /api/nudge ile gönderir
vision/start.sh       go2rtc + izleyiciyi başlatır
docs/                 Ekran görüntüleri
```

## Lisans

MIT
