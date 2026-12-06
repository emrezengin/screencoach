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
2. [x] **TV'yi Mac'ten kapatma denemesi** (`KEY_POWEROFF`, yerel WebSocket).
   Kabul: TV bir kez izin ister; sonra `vision/tv_power.py off` TV'yi kapatır (test edildi ✓). Uzaktan açma çalışmıyor (standby'da KEY_POWER etkisiz).
3. [x] **"Bu maçı bitir" (tek seferlik son tur).**
   Kabul: süre bitince ekranda "Son tur ister misin?" çıkar; telefondan onaylanınca en fazla 10 dk eklenir; günde bir kez.
4. [x] **Uyarı stili: Küçük / Büyük.**
   Kabul: Küçük'te 5 dk/1 dk uyarıları ve kırmızı geri sayım yok, bitişte sakin "Süre bitti" kartı; Büyük bugünkü davranış.
5. [x] **Ekrana fazla yaklaşınca karart.**
   Kabul: çocuk TV'ye eşik mesafeden yakın birkaç saniye durursa TV kararır, "Ekrandan uzaklaş" yazar ve kamera hoparlöründen söylenir; uzaklaşınca ekran geri gelir. Eşik telefondan/`.env`'den ayarlanır.
6. [x] **Bitişte sabit "sonraki adım" kartı** (ör. "Dişler → kitap → uyku").
   Kabul: metin telefondan düzenlenir, her bitişte aynı kart görünür.

## Faz 2 — Güvenilirlik

7. [ ] **PS5 durumundan oyun sayacı** (ps5-mqtt veya yerel keşif).
   Kabul: PS5 oyunda iken günlük oyun sayacı ilerler, dinlenmede durur; kamera yalnızca PS5 bilgisi yoksa devreye girer.
8. [ ] **YOLOE + CoreML.** "game controller", "cell phone" sınıfları gömülü tek model; CLIP bağımlılığı kalkar.
   Kabul: aynı test görüntülerinde tespit en az bugünkü kadar; kare süresi ölçülür ve README'ye yazılır.
9. [ ] **Ebeveyn bildirimi (ntfy, Synology Docker).**
   Kabul: oyun bitti / telefon 15 dk / son tur isteği telefona düşer; bildirimde fotoğraf ve isim yok; topic şifreli.

## Faz 3 — Sonra

10. [ ] Pomodoro serisi (streak) ekranı — oyun dakikasıyla takas yok
11. [ ] "Şu an kim oynuyor" seçimi ile çocuk başına bütçe (yüz tanıma yok)
12. [ ] MQTT durum yayını → ileride Home Assistant
13. [ ] go2rtc + ntfy'yi NAS'a taşıma (analiz Mac'te kalır)
14. [ ] Broadlink IR ile kapatma (adım 2 çalışmazsa)
15. [ ] Haftalık yerel rapor sayfası (yalnızca süreler, görüntü yok)

## Yapılmayacaklar

- Ders karşılığı oyun dakikası kazandırma (araştırma: ekranı "asıl ödül" yapıyor)
- Yüz tanıma, ses kaydı, görüntünün buluta gitmesi
- SmartThings gibi bulut API'leri (yalnızca başka yol kalmazsa, kullanıcı onayıyla)

## Öğrenilenler

- 6 Aralık 2026 denetimi: TV'deki API PIN'siz açıktı (`pin.txt` ve `SCREENCOACH_PIN` boş; PIN'siz
  `GET /api/state` → `200`). Kod PIN'i destekliyor ama PIN hiç ayarlanmamış.
- Context7'de ps5-mqtt kaydı yok; adım 7 ezberden değil, evdeki ağda keşif denemesiyle başlar.
- İzleyici günlüğündeki hataların tamamı bozuk kamera karesi ("frame error"); çökme yok.

## Açık kontroller

- [ ] **PIN ayarlanmadı:** `tools/set-pin.sh` → TV uygulamasını yeniden kur → `vision/install-agent.sh`

- [ ] Kumanda ve telefon tespiti canlı test edilmedi
- [ ] Kameranın geri çevirmeden sonra koltuğa baktığı teyit edilmedi
