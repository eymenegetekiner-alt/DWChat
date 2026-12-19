# DWChat

İnternet üzerinden çalışan, ücretsiz ve kurulumsuz mesajlaşma uygulaması. Windows'ta ve Android'de çalışır.

## İndir

- **Android:** [Releases](../../releases) sayfasındaki en son sürümden `DWChat.apk` dosyasını indirip kur.
- **Windows:** `DWChat.py` dosyasını indir ve çift tıkla. Python yüklü olmalı, başka hiçbir şey gerekmez.

İki sürüm birbiriyle konuşabilir: telefondaki ve bilgisayardaki kişiler aynı odada yazışır.

## Özellikler

- 🌍 **İnternetten odalar:** Aynı oda adını yazan herkes, dünyanın neresinde olursa olsun aynı odaya girer.
- 🕒 **7/24 açık:** Oda kimsenin bilgisayarına bağlı değildir. Sen çıksan da açık kalır.
- ➕ **Oda oluştur / katıl:** Yeni oda açınca bir kod alırsın, arkadaşların bu kodla katılır.
- 👑 **Oda sahibi ve ⭐ yöneticiler:** Kurallara uymayanları **at** 👢, **banla** ⛔ ya da banını kaldır ✅.
- 👉 **Dürtme:** Mesajda `@isim` yazınca o kişinin ekranında kocaman "SENİ DÜRTTÜ!" yazısı çıkar.
- 😀 **Emoji paneli**, 🧹 **sohbeti temizle**, 📁 **sunucu listesi**.
- 🌐 **Dışarıdan yazma:** curl / site ile de yazılabilir (🌐 işaretiyle görünür). Oda sahibinin, yöneticilerin ya da Claude'un adını taklit edenler **⚠️ SAHTE** diye görünür.

## Nasıl çalışır?

Mesajlar ücretsiz [ntfy.sh](https://ntfy.sh) servisi üzerinden iletilir. Sunucu mesajları yaklaşık 12 saat saklar, DWChat ise gördüğün mesajları cihazına kaydeder.

> ⚠️ Oda adını bilen herkes odayı okuyabilir. Tahmin edilmesi zor bir oda adı seç ve şifre gibi özel bilgileri yazma.

## Klasörler

| Yol | İçerik |
|---|---|
| `DWChat.py` | Windows / masaüstü sürümü (Python, tkinter) |
| `android/` | Android uygulaması (WebView + `assets/index.html`) |
| `.github/workflows/apk.yml` | Her gönderimde APK'yı otomatik derleyip Releases'e ekler |
