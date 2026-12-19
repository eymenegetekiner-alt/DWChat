# DWChat

İnternet üzerinden çalışan, ücretsiz ve kurulumsuz mesajlaşma uygulaması. Windows'ta ve Android'de çalışır.

## İndir

- **Android:** [Releases](../../releases) sayfasındaki en son sürümden `DWChat.apk` dosyasını indirip kur.
- **Windows:** `DWChat.py` dosyasını indir ve çift tıkla. Python yüklü olmalı, başka hiçbir şey gerekmez.
- **Terminal (CMD):** `DWChat_Terminal.py` — pencere yok, sohbet CMD'de akar. Komutlar: `op`, `deop`, `kick`, `ban`, `unban`, `oda`, `olustur`, `kim`, `yardim`, `cikis`.

Uygulamaya giriş şifre ister.

İki sürüm birbiriyle konuşabilir: telefondaki ve bilgisayardaki kişiler aynı odada yazışır.

## Özellikler

- 🌍 **İnternetten odalar:** Aynı oda adını yazan herkes, dünyanın neresinde olursa olsun aynı odaya girer.
- 🕒 **7/24 açık:** Oda kimsenin bilgisayarına bağlı değildir. Sen çıksan da açık kalır, mesajlar kalıcıdır.
- ➕ **Oda oluştur / katıl:** Yeni oda açınca bir kod alırsın, arkadaşların bu kodla katılır.
- 👑 **Oda sahibi ve ⭐ yöneticiler:** Kurallara uymayanları **at** 👢, **banla** ⛔ ya da banını kaldır ✅.
- 👉 **Dürtme:** Mesajda `@isim` yazınca o kişinin ekranında kocaman "SENİ DÜRTTÜ!" yazısı çıkar.
- 😀 **Emoji paneli**, 🧹 **sohbeti temizle**, 📁 **sunucu listesi**.
- 🌐 **Dışarıdan yazma:** curl / site ile de yazılabilir (🌐 işaretiyle görünür). Oda sahibinin, yöneticilerin ya da Claude'un adını taklit edenler **⚠️ SAHTE** diye görünür.

## Nasıl çalışır?

Mesajlar DWChat'in kendi ücretsiz **Firebase Realtime Database**'inde saklanır (Google, Belçika sunucusu). Mesajlar silinmez, günlük mesaj sınırı yoktur ve yeni mesajlar anında gelir. Kimse başkasının mesajını silemez. Herkesin Firebase'in verdiği değiştirilemez bir kimliği vardır; kimse (curl ile bile) başkasının adına yazamaz ya da sahip/yönetici komutu veremez.

> ⚠️ Oda adını bilen herkes odayı okuyabilir. Tahmin edilmesi zor bir oda adı seç ve şifre gibi özel bilgileri yazma.

## Klasörler

| Yol | İçerik |
|---|---|
| `DWChat.py` | Windows / masaüstü sürümü (Python, tkinter) |
| `DWChat_Terminal.py` | CMD sürümü (pencere yok) |
| `android/` | Android uygulaması (WebView + `assets/index.html`) |
| `.github/workflows/apk.yml` | Her gönderimde APK'yı otomatik derleyip Releases'e ekler |
