"""
DWChat - internet üzerinden mesajlaşma
Tek dosya, ek kurulum gerektirmez (sadece Python).

Nasıl çalışır:
  - Bir oda adı yazarsın (ne yazarsan: "eymen", "192.168.1.5", "sinif-9a"...).
  - O adla internette bir oda açılır. Dünyanın her yerinden aynı adı yazan
    herkes aynı odaya girer.
  - Oda kimseye bağlı değildir: sen kapatsan da, bilgisayarın kapalı olsa da
    oda açık kalır, başkaları yazışmaya devam edebilir.
  - Mesajlar DWChat'in kendi ücretsiz Firebase veritabanında saklanır
    (Google, Belçika). Mesajlar silinmez, günlük mesaj sınırı yoktur.

DİKKAT: Oda adını bilen herkes odayı okuyabilir. Kolay tahmin edilmeyen
bir ad seç ve şifre gibi özel bilgiler yazma.
"""

import tkinter as tk
from tkinter import messagebox
import threading
import queue
import json
import os
import re
import time
import datetime
import urllib.request
import urllib.error
import ssl
import subprocess
import sys
import hashlib
import urllib.parse
from tkinter import simpledialog
from tkinter import filedialog

# DWChat'in Firebase veritabanı (herkes aynı yere bağlanır)
VERITABANI = "https://dwchat-c6ee4-default-rtdb.europe-west1.firebasedatabase.app"
SURUM = 7                                                       # bu dosyanın sürümü
SURUM_ADRESI = "https://raw.githubusercontent.com/eymenegetekiner-alt/DWChat/main/surum.json"
API_ANAHTARI = "AIzaSyBy0z9EYh7wIe2sfgbp6_U7p7BUDeDy0lU"      # Firebase proje anahtarı (gizli değildir)
# Uygulamaya giriş şifresinin özeti (şifrenin kendisi kodda yazmaz)
GIRIS_SIFRESI_OZETI = "1be8c0f146e05ecac0004f32da7d28bd6a4519d9e42570387a7e70af87d4ec46"
KLASOR = os.path.dirname(os.path.abspath(__file__))
KAYIT_KLASORU = os.path.join(KLASOR, "DWChat_gecmis")
SISTEM_ETIKETI = "dwchat_sistem"
SAHIP_ETIKETI = "dwchat_sahip"
MOD_ETIKETI = "dwchat_mod"
# Claude (yapay zeka) her odada görünür; sadece bu kimlikle gelen "Claude" gerçektir
CLAUDE = ("Claude", "fnWS9wFVdJS22TSH92zIgeoE3OG3")
# Bu tarihten (19.12.2026 12:33) önceki kimliksiz mesajlar "sahte" sayılmaz
ESKI_MESAJ_SINIRI = 1797672800


# Windows'taki Python bazen sitenin güvenlik sertifikasını tanımaz.
# Önce certifi (varsa) ile denenir, olmazsa Windows'un kendi curl.exe'si kullanılır.
try:
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CTX = ssl.create_default_context()

CURL = "curl.exe" if os.name == "nt" else "curl"
PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SORGU_SON_100 = "?orderBy=%22%24key%22&limitToLast=100"     # odanın son 100 mesajı


def istek(yol, veri=None, timeout=15):
    """Veritabanına istek gönderir. Dönüş: (durum_kodu, cevap_metni)."""
    return http_istek(VERITABANI + yol, veri, timeout=timeout)


def http_istek(url, veri=None, tur="application/json", timeout=15):
    """Bir adrese istek gönderir. Dönüş: (durum_kodu, cevap_metni)."""
    try:
        r = urllib.request.Request(url, data=veri, method="POST" if veri is not None else "GET",
                                   headers={"User-Agent": "DWChat/2.0", "Content-Type": tur})
        with urllib.request.urlopen(r, timeout=timeout, context=SSL_CTX) as cevap:
            return cevap.status, cevap.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, ssl.SSLError, OSError):
        pass
    # Python bağlanamadıysa (ör. sertifika sorunu) Windows'un curl'ü ile dene
    komut = [CURL, "-s", "-m", str(timeout), "-w", "\n%{http_code}"]
    if veri is not None:
        komut += ["-X", "POST", "-H", "Content-Type: " + tur, "--data-binary", "@-"]
    komut.append(url)
    p = subprocess.run(komut, input=veri, capture_output=True, timeout=timeout + 5, creationflags=PENCERESIZ)
    govde, _, kod = p.stdout.decode("utf-8", "replace").rpartition("\n")
    return int(kod or 0), govde


# ---------- Dosya eki (ücretsiz catbox.moe'ye yüklenir, karta/Firebase'e gerek yok) ----------
DOSYA_ISARET = "\x01DWDOSYA\x01"          # dosya mesajı: DOSYA_ISARET + <ad> + "\x01" + <url>
CATBOX = "https://catbox.moe/user/api.php"


def dosya_yukle(yol):
    """Dosyayı catbox.moe'ye yükler; başarılıysa herkese açık indirme adresini verir."""
    ad = os.path.basename(yol)
    # Önce Python ile çok parçalı (multipart) gönder
    try:
        with open(yol, "rb") as f:
            icerik = f.read()
        sinir = "----DWChat" + os.urandom(16).hex()
        bas = ("--" + sinir + "\r\nContent-Disposition: form-data; name=\"reqtype\"\r\n\r\n"
               "fileupload\r\n--" + sinir + "\r\nContent-Disposition: form-data; "
               "name=\"fileToUpload\"; filename=\"" + ad + "\"\r\n"
               "Content-Type: application/octet-stream\r\n\r\n").encode("utf-8")
        son = ("\r\n--" + sinir + "--\r\n").encode("utf-8")
        govde = bas + icerik + son
        r = urllib.request.Request(CATBOX, data=govde, method="POST",
                                   headers={"User-Agent": "DWChat/2.0",
                                            "Content-Type": "multipart/form-data; boundary=" + sinir})
        with urllib.request.urlopen(r, timeout=180, context=SSL_CTX) as cevap:
            url = cevap.read().decode("utf-8", "replace").strip()
        if url.startswith("http"):
            return url
        raise OSError(url or "yükleme başarısız")
    except (urllib.error.URLError, ssl.SSLError, OSError):
        pass
    # Python bağlanamadıysa Windows'un curl'ü ile dene
    p = subprocess.run([CURL, "-s", "-F", "reqtype=fileupload",
                        "-F", "fileToUpload=@" + yol, CATBOX],
                       capture_output=True, timeout=240, creationflags=PENCERESIZ)
    url = p.stdout.decode("utf-8", "replace").strip()
    if url.startswith("http"):
        return url
    raise OSError(url or "yükleme başarısız")


# ---------- Hesap sistemi (kullanıcı adı + şifre, uygulama içi; Firebase Auth değil) ----------
# Hesaplar özel bir odada mesaj olarak saklanır. Kimlik (rt) şifreyle kilitlenir:
# doğru şifreyi giren cihaz o hesabın kimliğini açar -> sahiplik her cihazda çalışır.
HESAP_ODASI = "dwchat-hesaplar-v1"
HESAP_YINELEME = 120000


def _hesap_anahtar(sifre, tuz_hex):
    return hashlib.pbkdf2_hmac("sha256", sifre.encode("utf-8"), bytes.fromhex(tuz_hex), HESAP_YINELEME)


def _akis_xor(anahtar, veri):
    """SHA256 sayaç modunda anahtar akışı ile XOR (Python ve JS'te birebir aynı sonuç)."""
    cikti = bytearray()
    i = 0
    while len(cikti) < len(veri):
        cikti += hashlib.sha256(anahtar + i.to_bytes(4, "big")).digest()
        i += 1
    return bytes(a ^ b for a, b in zip(veri, cikti))


def hesap_blob_olustur(kullanici, sifre, uid, rt):
    tuz = os.urandom(16).hex()
    anahtar = _hesap_anahtar(sifre, tuz)
    return {"k": kullanici, "tuz": tuz,
            "d": hashlib.sha256(anahtar + b"dogrula").hexdigest(),      # şifre doğrulaması
            "uid": uid,
            "rt": _akis_xor(anahtar, rt.encode("utf-8")).hex()}         # kimlik, şifreyle kilitli


def hesap_coz(blob, sifre):
    """Şifre doğruysa (uid, rt), yanlışsa None."""
    try:
        anahtar = _hesap_anahtar(sifre, blob["tuz"])
        if hashlib.sha256(anahtar + b"dogrula").hexdigest() != blob["d"]:
            return None
        return blob["uid"], _akis_xor(anahtar, bytes.fromhex(blob["rt"])).decode("utf-8")
    except (KeyError, ValueError):
        return None


def hesaplari_oku():
    """Hesap odasındaki tüm kayıtları okur: {kullanici_kucuk: blob} (en yeni kayıt geçerli)."""
    kod, t = istek(f"/odalar/{HESAP_ODASI}.json")
    sonuc = {}
    if kod == 200 and t and t != "null":
        try:
            kayitlar = json.loads(t)
        except ValueError:
            return sonuc
        for anahtar in sorted(kayitlar):                 # eski -> yeni, yeni üstüne yazar
            try:
                blob = json.loads(kayitlar[anahtar].get("message", ""))
                if isinstance(blob, dict) and blob.get("k"):
                    sonuc[blob["k"].lower()] = blob
            except (ValueError, AttributeError):
                pass
    return sonuc


def hesap_yaz(blob, token, uid):
    veri = {"time": {".sv": "timestamp"}, "message": json.dumps(blob, ensure_ascii=False), "uid": uid}
    kod, _ = istek(f"/odalar/{HESAP_ODASI}.json?auth={token}", json.dumps(veri).encode("utf-8"))
    return 200 <= kod < 300


def yeni_kimlik():
    """Yeni anonim Firebase kimliği açar: (uid, rt, token)."""
    kod, t = http_istek("https://identitytoolkit.googleapis.com/v1/accounts:signUp?key=" + API_ANAHTARI,
                        b'{"returnSecureToken":true}')
    if kod != 200:
        raise OSError(f"kimlik alınamadı ({kod})")
    j = json.loads(t)
    return j["localId"], j["refreshToken"], j["idToken"]


def token_al(rt):
    """Bir refresh token'dan geçerli giriş anahtarı (idToken) üretir."""
    govde = ("grant_type=refresh_token&refresh_token=" + urllib.parse.quote(rt)).encode()
    kod, t = http_istek("https://securetoken.googleapis.com/v1/token?key=" + API_ANAHTARI,
                        govde, tur="application/x-www-form-urlencoded")
    if kod != 200:
        raise OSError(f"giriş yenilenemedi ({kod})")
    return json.loads(t)["id_token"]


class Kimlik:
    """Firebase anonim kimliği: her DWChat'in değiştirilemez kimliği (uid).
    Veritabanı her mesajın gerçekten bu kimlikten geldiğini kendisi kontrol eder,
    bu yüzden kimse (curl ile bile) başkasının adına yazamaz / komut veremez."""

    def __init__(self, ayar):
        self.ayar = ayar
        self.token = None
        self.bitis = 0
        self.kilit = threading.Lock()

    @property
    def uid(self):
        return (self.ayar.get("kimlik") or {}).get("uid")

    def hazirla(self):
        """Geçerli giriş anahtarını (token) verir; gerekirse yeni kimlik açar / yeniler."""
        with self.kilit:
            k = self.ayar.get("kimlik")
            if not k:
                kod, t = http_istek("https://identitytoolkit.googleapis.com/v1/accounts:signUp?key=" + API_ANAHTARI,
                                    b'{"returnSecureToken":true}')
                if kod != 200:
                    raise OSError(f"kimlik alınamadı ({kod})")
                j = json.loads(t)
                self.ayar["kimlik"] = {"uid": j["localId"], "rt": j["refreshToken"]}
                # eski sistemden kalan sahip/yönetici kayıtları yeni kimliklerle uyuşmaz
                self.ayar["sahipler"], self.ayar["yoneticiler"] = {}, {}
                ayarlari_yaz(self.ayar)
                self.token, self.bitis = j["idToken"], time.time() + int(j.get("expiresIn", 3600)) - 300
            elif not self.token or time.time() > self.bitis:
                govde = ("grant_type=refresh_token&refresh_token=" + urllib.parse.quote(k["rt"])).encode()
                kod, t = http_istek("https://securetoken.googleapis.com/v1/token?key=" + API_ANAHTARI,
                                    govde, tur="application/x-www-form-urlencoded")
                if kod != 200:
                    raise OSError(f"giriş yenilenemedi ({kod})")
                j = json.loads(t)
                self.token, self.bitis = j["id_token"], time.time() + int(j.get("expires_in", 3600)) - 300
            return self.token


def mesaj_cevir(anahtar, v):
    """Veritabanındaki kaydı DWChat mesajına çevirir. Kimlik etiketi (c_) her zaman
    veritabanının doğruladığı uid'den alınır; mesajın kendi yazdığı c_ etiketine güvenilmez."""
    if not isinstance(v, dict) or "message" not in v:
        return None
    etiketler = [t for t in (v.get("tags") or []) if isinstance(t, str) and not t.startswith("c_")]
    if v.get("uid"):
        etiketler.append("c_" + v["uid"])
    return {"id": anahtar, "time": (v.get("time") or 0) / 1000, "title": v.get("title"),
            "message": v.get("message"), "tags": etiketler}


def canli_akis(yol):
    """Veritabanındaki bir yeri canlı dinler; gelen satırları beklemeden verir."""
    url = VERITABANI + yol
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers={
            "Accept": "text/event-stream", "User-Agent": "DWChat/2.0"}), timeout=90, context=SSL_CTX)
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, ssl.SSLError, OSError):
        r = None
    if r is not None:
        with r:
            for satir in satirlar(r):
                yield satir.decode("utf-8", "replace").rstrip("\r")
        return
    # Python bağlanamadıysa curl ile dinle (90 sn hiç veri gelmezse bağlantı yenilenir)
    p = subprocess.Popen([CURL, "-sN", "--speed-time", "90", "--speed-limit", "1",
                          "-H", "Accept: text/event-stream", url],
                         stdout=subprocess.PIPE, creationflags=PENCERESIZ)
    try:
        for satir in p.stdout:
            yield satir.decode("utf-8", "replace").rstrip("\r\n")
    finally:
        p.kill()


def satirlar(r):
    """Gelen veriyi beklemeden satır satır verir (tamponda bekletmez)."""
    tampon = b""
    while True:
        parca = r.read1(65536)
        if not parca:
            return
        tampon += parca
        while b"\n" in tampon:
            satir, tampon = tampon.split(b"\n", 1)
            yield satir


def oda_kodu(ad):
    """Yazılan oda adını internette geçerli bir koda çevirir."""
    kod = re.sub(r"[^A-Za-z0-9_-]+", "-", ad.strip().lower()).strip("-")
    return ("dwchat-" + kod)[:64] if kod else None

# ------------------------------------------------------------- Arayüz ---

BG = "#1e1f26"
PANEL = "#2a2c36"
FG = "#e8e8ee"
MUTED = "#8a8d9a"
ACCENT = "#5b8cff"
FONT = ("Segoe UI", 11)
AYAR_DOSYASI = os.path.join(KAYIT_KLASORU, "ayarlar.json")

EMOJILER = {
    "Yüzler": "😀😃😄😁😆😅😂🤣😊😇🙂😉😍🥰😘😋😛😜🤪😎🤩🥳😏😒😞😔😟😕🙁😣😖😫😩🥺😢😭😤😠😡🤯😳🥵🥶😱😨😰😓🤗🤔🤭🤫🤥😶😐😑😬🙄😯😴🤤😪😵🤐🥴🤢🤮🤧😷🤒🤕🤑🤠😈👿👻💀👽🤖💩",
    "Eller": "👍👎👌✌️🤞🤟🤘🤙👈👉👆👇☝️✋🤚🖐️🖖👋🤝👏🙌👐🤲🙏✍️💪🦾",
    "Kalpler": "❤️🧡💛💚💙💜🖤🤍🤎💔❣️💕💞💓💗💖💘💝💯💢💥💫💦💨🔥⭐🌟✨⚡",
    "Diğer": "🎉🎊🎁🎂🏆🥇⚽🏀🎮🕹️🎧🎵🎶📱💻🖥️⌨️🖱️🚗🚀✈️🏠🍕🍔🍟🌭🍿🍩🍪🍫🍦☕🥤🐶🐱🐭🐰🦊🐻🐼🐸🐵🦁🐯🌈☀️🌙⛄✅❌❓❗👀🤡",
}


def emoji_listesi(metin):
    """Emojileri (️ ile bitenleri bozmadan) tek tek ayırır."""
    liste, i = [], 0
    while i < len(metin):
        e = metin[i]
        if i + 1 < len(metin) and metin[i + 1] == "\ufe0f":
            e += "\ufe0f"
            i += 1
        liste.append(e)
        i += 1
    return liste


def ayarlari_oku():
    try:
        with open(AYAR_DOSYASI, encoding="utf-8") as f:
            a = json.load(f)
    except (OSError, ValueError):
        a = {}
    a.setdefault("ad", "")
    a.setdefault("odalar", [])
    a.setdefault("temizlendi", {})
    a.setdefault("sahipler", {})          # oda -> [sahip adı, sahip kimliği]
    a.setdefault("banlar", {})            # oda -> [banlı adlar]
    a.setdefault("yoneticiler", {})       # oda -> [[ad, kimlik], ...]
    # eski sistemin kısa kimlikleri (Firebase kimliği 28 karakter) artık geçersiz
    a["sahipler"] = {k: v for k, v in a["sahipler"].items() if v and len(v[1]) >= 20}
    a["yoneticiler"] = {k: [y for y in v if len(y[1]) >= 20] for k, v in a["yoneticiler"].items()}
    return a


def ayarlari_yaz(a):
    try:
        os.makedirs(KAYIT_KLASORU, exist_ok=True)
        with open(AYAR_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(a, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


class DWChat:
    def __init__(self, root):
        self.root = root
        root.title("DWChat")
        root.geometry("900x560+100+90")   # biraz aşağıda açılsın, başlık görev çubuğunun altında kalmasın
        root.minsize(640, 380)
        root.configure(bg=BG)

        self.ayar = ayarlari_oku()
        self.kimlik = Kimlik(self.ayar)
        self.name = None
        self.oda_adi = None
        self.topic = None
        self.gen = 0                      # oda her değiştiğinde artar
        self.q = queue.Queue()
        self.calisiyor = True
        self.emoji_pencere = None

        # Mevcut (eski) kimliği olan varsa, kullanıcı adına şifre belirlesin diye Kayıt ekranı açılır
        ilk = "register" if (self.ayar.get("kimlik") or {}).get("rt") else "login"
        self.build_hesap(ilk)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)
        threading.Thread(target=self.surum_kontrol, daemon=True).start()

    # ---------- Güncelleme ----------
    def surum_kontrol(self):
        try:
            kod, t = http_istek(SURUM_ADRESI + "?t=" + str(int(time.time())), timeout=10)
            bilgi = json.loads(t) if kod == 200 else {}
        except Exception:
            return
        if bilgi.get("masaustu", 0) > SURUM and bilgi.get("masaustu_url"):
            self.q.put({"_guncelle": bilgi["masaustu_url"], "_gen": None})

    def guncelle(self, url):
        if not messagebox.askyesno("DWChat", "DWChat'in yeni sürümü var! 🎉\n\nŞimdi güncelleyeyim mi?\n"
                                             "(Eski sürüm mesaj gönderemeyebilir.)"):
            return
        try:
            kod, yeni = http_istek(url + "?t=" + str(int(time.time())), timeout=30)
            if kod != 200 or "class DWChat" not in yeni:
                raise OSError(f"indirilemedi ({kod})")
            dosya = os.path.abspath(__file__)
            with open(dosya, "w", encoding="utf-8") as f:
                f.write(yeni)
        except Exception as e:
            messagebox.showerror("DWChat", f"Güncellenemedi: {e}")
            return
        messagebox.showinfo("DWChat", "Güncellendi ✅ DWChat yeniden açılıyor.")
        self.calisiyor = False
        subprocess.Popen([sys.executable, os.path.abspath(__file__)], cwd=KLASOR)
        os._exit(0)

    # ---------- Hesap ekranı (Giriş / Kayıt) ----------
    def build_hesap(self, mod="login"):
        self.hesap_mod = mod
        for w in self.root.winfo_children():
            w.destroy()
        self.root.unbind("<Return>")
        f = tk.Frame(self.root, bg=BG)
        f.place(relx=0.5, rely=0.5, anchor="center")
        self.hesap_frame = f

        tk.Label(f, text="DWChat", font=("Segoe UI", 28, "bold"), bg=BG, fg=ACCENT).pack(pady=(0, 6))
        baslik = "Giriş Yap" if mod == "login" else "Kayıt Ol"
        tk.Label(f, text=baslik, font=("Segoe UI", 14), bg=BG, fg=FG).pack(pady=(0, 16))

        if mod == "register" and (self.ayar.get("kimlik") or {}).get("rt"):
            tk.Label(f, text="Mevcut kimliğin var — kullanıcı adını yaz ve bir şifre belirle.\n"
                             "Böyle sahipliğin korunur ve her cihazdan girebilirsin.",
                     bg=BG, fg="#7fd88f", font=("Segoe UI", 9), wraplength=300,
                     justify="center").pack(pady=(0, 10))

        tk.Label(f, text="Kullanıcı adı", bg=BG, fg=MUTED, font=FONT).pack(anchor="w")
        self.kadi_entry = self.giris_kutusu(f)
        self.kadi_entry.pack(ipady=6, pady=(0, 12))

        tk.Label(f, text="Şifre", bg=BG, fg=MUTED, font=FONT).pack(anchor="w")
        self.sifre_entry = self.giris_kutusu(f)
        self.sifre_entry.config(show="•")
        self.sifre_entry.pack(ipady=6, pady=(0, 8))

        self.hesap_durum = tk.Label(f, text="", bg=BG, fg="#ff7b7b", font=("Segoe UI", 9),
                                    wraplength=280, justify="left")
        self.hesap_durum.pack(pady=(0, 8))

        self.hesap_btn = self.btn(f, baslik, self.hesap_gonder)
        self.hesap_btn.pack(fill="x")

        if mod == "login":
            alt_yazi, alt_hedef = "Hesabın yok mu?  Kayıt Ol", "register"
        else:
            alt_yazi, alt_hedef = "Zaten hesabın var mı?  Giriş Yap", "login"
        link = tk.Label(f, text=alt_yazi, bg=BG, fg=ACCENT,
                        font=("Segoe UI", 13, "bold"), cursor="hand2")
        link.pack(pady=(16, 0))
        link.bind("<Button-1>", lambda e: self.build_hesap(alt_hedef))

        self.root.bind("<Return>", lambda e: self.hesap_gonder())
        self.kadi_entry.focus()

    def hesap_gonder(self):
        kadi = self.kadi_entry.get().strip()[:20]
        sifre = self.sifre_entry.get()
        if len(kadi) < 2:
            self.hesap_durum.config(fg="#ff7b7b", text="Kullanıcı adı en az 2 karakter olmalı.")
            return
        if len(sifre) < 3:
            self.hesap_durum.config(fg="#ff7b7b", text="Şifre en az 3 karakter olmalı.")
            return
        self.hesap_btn.config(state="disabled")
        self.hesap_durum.config(fg=MUTED, text="Lütfen bekle...")
        threading.Thread(target=self._hesap_islem, args=(self.hesap_mod, kadi, sifre),
                         daemon=True).start()

    def _hesap_islem(self, mod, kadi, sifre):
        try:
            hesaplar = hesaplari_oku()
        except Exception as e:
            self.q.put({"_hesap": ("hata", f"Bağlanılamadı: {e}")})
            return
        var = hesaplar.get(kadi.lower())
        if mod == "login":
            if not var:
                self.q.put({"_hesap": ("hata", "Böyle bir hesap yok. Kayıt Ol'a geç.")})
                return
            res = hesap_coz(var, sifre)
            if not res:
                self.q.put({"_hesap": ("hata", "Şifre yanlış.")})
                return
            uid, rt = res
            ad = var.get("k", kadi)
        else:   # register
            if var:
                self.q.put({"_hesap": ("hata", "Bu kullanıcı adı alınmış. Giriş Yap'ı dene.")})
                return
            try:
                # yerelde kimlik varsa onu koru (sahipliğin kaybolmasın), yoksa yeni aç
                k = self.ayar.get("kimlik")
                if k and k.get("rt") and k.get("uid"):
                    uid, rt = k["uid"], k["rt"]
                    token = token_al(rt)
                else:
                    uid, rt, token = yeni_kimlik()
                blob = hesap_blob_olustur(kadi, sifre, uid, rt)
                if not hesap_yaz(blob, token, uid):
                    self.q.put({"_hesap": ("hata", "Hesap kaydedilemedi, tekrar dene.")})
                    return
            except Exception as e:
                self.q.put({"_hesap": ("hata", f"Kayıt olunamadı: {e}")})
                return
            ad = kadi
        self.ayar["kimlik"] = {"uid": uid, "rt": rt}
        ayarlari_yaz(self.ayar)
        self.q.put({"_hesap": ("ok", ad)})

    def hesap_basarili(self, ad):
        self.name = ad
        self.ayar["ad"] = ad
        self.kimlik.token, self.kimlik.bitis = None, 0     # yeni kimliğe göre token yenilensin
        self.root.unbind("<Return>")
        self.hesap_frame.destroy()
        self.build_oda_secim()

    # ---------- Oda seçimi ----------
    def build_oda_secim(self):
        self.login = tk.Frame(self.root, bg=BG)
        self.login.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(self.login, text=f"Hoş geldin, {self.name} 👋", font=("Segoe UI", 20, "bold"),
                 bg=BG, fg=ACCENT).pack(pady=(0, 18))
        tk.Label(self.login, text="Sunucu (oda) adı — aynı adı yazan herkes aynı odaya girer",
                 bg=BG, fg=MUTED, font=FONT).pack(anchor="w")
        self.oda_entry = self.giris_kutusu(self.login)
        if self.ayar["odalar"]:
            self.oda_entry.insert(0, self.ayar.get("son_oda") or self.ayar["odalar"][0])
        self.oda_entry.pack(ipady=6, pady=(0, 18))
        self.btn(self.login, "Odaya Gir", self.gir).pack(fill="x")
        self.btn(self.login, "+ Yeni Oda Oluştur", lambda: self.gir(olustur=True),
                 renk="#3a7d4f").pack(fill="x", pady=(8, 0))
        self.root.bind("<Return>", lambda e: self.gir())
        self.oda_entry.focus()

    def giris_kutusu(self, parent):
        return tk.Entry(parent, font=FONT, width=34, bg=PANEL, fg=FG,
                        insertbackground=FG, relief="flat")

    def btn(self, parent, text, cmd, renk=ACCENT):
        return tk.Button(parent, text=text, command=cmd, font=FONT, bg=renk, fg="white",
                         activebackground="#4a78e0", activeforeground="white",
                         relief="flat", cursor="hand2", padx=10, pady=6)

    def gir(self, olustur=False):
        oda = self.oda_entry.get().strip()
        if not oda_kodu(oda):
            messagebox.showwarning("DWChat", "Bir oda adı yaz (harf veya rakam içermeli)."
                                   if not olustur else "Yeni odanın adını oda kutusuna yaz.")
            return
        try:
            self.kimlik.hazirla()                  # hesabın kimliğiyle giriş anahtarını hazırla
        except Exception as e:
            messagebox.showerror("DWChat", f"Sunucuya bağlanılamadı: {e}\nİnternet bağlantını kontrol et.")
            return
        self.root.unbind("<Return>")
        self.login.destroy()
        self.build_chat()
        if olustur:
            self.oda_olustur(oda)
        else:
            self.oda_degistir(oda)

    # ---------- Sohbet ekranı ----------
    def build_chat(self):
        top = tk.Frame(self.root, bg=PANEL)
        top.pack(fill="x")
        tk.Label(top, text="DWChat", font=("Segoe UI", 14, "bold"), bg=PANEL,
                 fg=ACCENT).pack(side="left", padx=12, pady=8)
        self.bilgi = tk.Label(top, text="", font=("Segoe UI", 10), bg=PANEL, fg=MUTED)
        self.bilgi.pack(side="left")

        # Yazma alanı (en altta sabit)
        bottom = tk.Frame(self.root, bg=PANEL)
        bottom.pack(side="bottom", fill="x")
        self.entry = tk.Entry(bottom, font=FONT, bg=BG, fg=FG, insertbackground=FG, relief="flat")
        self.entry.pack(side="left", fill="x", expand=True, padx=(10, 6), pady=10, ipady=6)
        self.entry.bind("<Return>", lambda e: self.send_msg())
        self.btn(bottom, "Gönder", self.send_msg).pack(side="right", padx=(0, 10), pady=10)
        self.emoji_btn = tk.Button(bottom, text="😀", command=self.emoji_ac,
                                   font=("Segoe UI Emoji", 14), bg=PANEL, fg=FG,
                                   activebackground=BG, relief="flat", cursor="hand2")
        self.emoji_btn.pack(side="right", padx=(0, 6))
        self.dosya_btn = tk.Button(bottom, text="📎", command=self.dosya_ac,
                                   font=("Segoe UI Emoji", 14), bg=PANEL, fg=FG,
                                   activebackground=BG, relief="flat", cursor="hand2")
        self.dosya_btn.pack(side="right", padx=(0, 6))

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True)

        # Sol: Sunucular
        sol = tk.Frame(body, bg=PANEL, width=180)
        sol.pack(side="left", fill="y")
        sol.pack_propagate(False)
        tk.Label(sol, text="Sunucular", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 4))
        tk.Button(sol, text="Listeden Kaldır", command=self.sunucu_kaldir, font=("Segoe UI", 9),
                  bg=BG, fg=MUTED, activebackground=PANEL, relief="flat",
                  cursor="hand2").pack(side="bottom", fill="x", padx=8, pady=(0, 8))
        self.btn(sol, "Odaya Katıl", self.sunucu_ekle, renk="#3a7d4f").pack(side="bottom", fill="x", padx=8, pady=(4, 4))
        self.btn(sol, "+ Oda Oluştur", self.oda_olustur).pack(side="bottom", fill="x", padx=8, pady=(4, 0))
        self.sunucu_box = tk.Listbox(sol, height=1, bg=PANEL, fg=FG, font=FONT, relief="flat",
                                     highlightthickness=0, selectbackground=ACCENT,
                                     selectforeground="white", activestyle="none",
                                     exportselection=False)
        self.sunucu_box.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.sunucu_box.bind("<<ListboxSelect>>", self.sunucu_secildi)

        # Sağ: Odada görülenler + Sohbeti temizle
        sag = tk.Frame(body, bg=PANEL, width=170)
        sag.pack(side="right", fill="y")
        sag.pack_propagate(False)
        tk.Label(sag, text="Odada görülenler", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 4))
        self.btn(sag, "🧹 Sohbeti Temizle", self.sohbeti_temizle,
                 renk="#c0504d").pack(side="bottom", fill="x", padx=8, pady=8)
        self.users_box = tk.Listbox(sag, height=1, bg=PANEL, fg=FG, font=FONT, relief="flat",
                                    highlightthickness=0, selectbackground=PANEL,
                                    activestyle="none")
        self.users_box.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.users_box.bind("<Button-3>", self.kisi_sag_tik)
        self.kisi_sirasi = []

        # Orta: Mesajlar
        chat = tk.Frame(body, bg=BG)
        chat.pack(side="left", fill="both", expand=True)
        scroll = tk.Scrollbar(chat)
        scroll.pack(side="right", fill="y")
        self.text = tk.Text(chat, height=1, bg=BG, fg=FG, font=FONT, wrap="word", relief="flat",
                            state="disabled", yscrollcommand=scroll.set, padx=12, pady=10,
                            cursor="arrow")
        self.text.pack(fill="both", expand=True)
        scroll.config(command=self.text.yview)
        self.text.tag_config("me", foreground=ACCENT, font=("Segoe UI", 11, "bold"))
        self.text.tag_config("other", foreground="#7fd88f", font=("Segoe UI", 11, "bold"))
        self.text.tag_config("time", foreground=MUTED, font=("Segoe UI", 9))
        self.text.tag_config("system", foreground=MUTED, font=("Segoe UI", 10, "italic"))
        self.text.tag_config("error", foreground="#ff7b7b", font=("Segoe UI", 10, "italic"))
        self.text.tag_config("etiket", foreground="#ffcc00", font=("Segoe UI", 11, "bold"))
        self.text.tag_config("etiket_ben", foreground="#1e1f26", background="#ffcc00",
                             font=("Segoe UI", 11, "bold"))
        self.text.tag_config("dosya", foreground="#6fb3ff", font=("Segoe UI", 11, "underline"))
        self.dosya_sayac = 0
        self.durt_yazisi = None

    # ---------- Sunucular (odalar) ----------
    def sunucu_listesini_ciz(self):
        self.sunucu_box.delete(0, "end")
        for i, oda in enumerate(self.ayar["odalar"]):
            self.sunucu_box.insert("end", "  # " + oda)
            if oda == self.oda_adi:
                self.sunucu_box.selection_set(i)

    def sunucu_secildi(self, _e=None):
        sec = self.sunucu_box.curselection()
        if sec:
            oda = self.ayar["odalar"][sec[0]]
            # aynı odaya tıklamak da odaya yeniden girer (atıldıysa / yazma yeri kilitlendiyse)
            if oda != self.oda_adi or self.atildim or str(self.entry.cget("state")) == "disabled":
                self.oda_degistir(oda)

    def oda_olustur(self, ad=None):
        if ad is None:
            ad = simpledialog.askstring("Oda Oluştur", "Yeni odanın adı ne olsun?\n(ör. arkadaşlar, sınıf, oyun)",
                                        parent=self.root)
        if not ad or not ad.strip():
            return
        temel = (oda_kodu(ad) or "dwchat-oda")[len("dwchat-"):][:40]
        import random
        kod = f"{temel}-{random.randint(1000, 9999)}"     # numara sayesinde oda yepyeni olur
        self.oda_degistir(kod)
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(kod)
        except tk.TclError:
            pass
        messagebox.showinfo("Oda oluşturuldu 👑",
                            f"Odan hazır, sahibi sensin!\n\nOda kodu:  {kod}\n\n"
                            "Arkadaşların 'Odaya Katıl'a basıp bu kodu yazınca odana girer.\n"
                            "(Kod panoya kopyalandı, Ctrl+V ile yapıştırıp gönderebilirsin.)",
                            parent=self.root)

    def sunucu_ekle(self):
        oda = simpledialog.askstring("Odaya Katıl",
                                     "Katılmak istediğin odanın kodunu / adını yaz:",
                                     parent=self.root)
        if oda and oda.strip():
            if not oda_kodu(oda):
                messagebox.showwarning("DWChat", "Oda adı harf veya rakam içermeli.")
                return
            self.oda_degistir(oda.strip())

    def sunucu_kaldir(self):
        sec = self.sunucu_box.curselection()
        if not sec:
            return
        oda = self.ayar["odalar"][sec[0]]
        if len(self.ayar["odalar"]) == 1:
            messagebox.showinfo("DWChat", "Son sunucuyu kaldıramazsın.")
            return
        if messagebox.askyesno("DWChat", f"'{oda}' listeden kaldırılsın mı?\n"
                                         "(Oda internette açık kalır, sadece listenden çıkar.)"):
            self.ayar["odalar"].remove(oda)
            ayarlari_yaz(self.ayar)
            if oda == self.oda_adi:
                self.oda_degistir(self.ayar["odalar"][0])
            else:
                self.sunucu_listesini_ciz()

    def oda_degistir(self, oda):
        self.gen += 1
        self.oda_adi, self.topic = oda, oda_kodu(oda)
        self.gorulen_idler, self.gecmis, self.kisiler = set(), [], set()
        s = self.ayar["sahipler"].get(self.topic)
        self.sahip = tuple(s) if s else None
        self.sahip_goruldu = False
        self.banlar = set(self.ayar["banlar"].get(self.topic, []))
        self.yoneticiler = {tuple(y) for y in self.ayar["yoneticiler"].get(self.topic, [])}
        self.kisi_cid = {}                       # ad -> son mesajındaki kimlik
        self.giris_zamani = time.time()
        self.atildim = False

        if oda not in self.ayar["odalar"]:
            self.ayar["odalar"].insert(0, oda)      # yeni oda en üste eklenir, sıra değişmez
        self.ayar["son_oda"] = oda
        ayarlari_yaz(self.ayar)
        self.sunucu_listesini_ciz()

        self.root.title(f"DWChat - {oda} - {self.name}")
        self.bilgi.config(text=f"# {oda}  ·  Bu adı yazan herkes internetten katılabilir")
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.config(state="disabled")
        self.users_box.delete(0, "end")
        self.entry.config(state="normal")
        self.entry.focus()

        self.yerel_gecmisi_yukle()
        gen, topic = self.gen, self.topic
        threading.Thread(target=self.dinle, args=(gen, topic), daemon=True).start()
        if self.name in self.banlar:
            self.engelle("⛔ Bu odadan banlandın. Oda sahibi banını kaldırana kadar yazamazsın.")
        elif time.time() - self.ayar.setdefault("son_giris", {}).get(topic, 0) > 1800:
            # günlük mesaj sınırı dolmasın diye "odaya girdi" en fazla yarım saatte bir yazılır
            self.ayar["son_giris"][topic] = time.time()
            ayarlari_yaz(self.ayar)
            threading.Thread(target=self.yayinla, args=(topic, f"{self.name} odaya girdi",
                                                        "", [SISTEM_ETIKETI]), daemon=True).start()
        self.root.after(5000, lambda: self.sahiplik_kontrol(gen))

    # ---------- Oda sahibi, at / banla ----------
    def cid_etiketi(self, cid=None):
        return "c_" + (cid or self.kimlik.uid)

    def ben_sahip_miyim(self):
        return self.sahip == (self.name, self.kimlik.uid)

    def ben_yonetici_miyim(self):
        return (self.name, self.kimlik.uid) in self.yoneticiler

    def yonetici_adlari(self):
        return {a for a, _ in self.yoneticiler}

    def sahiplik_kontrol(self, gen):
        """Odanın sahibi yoksa sahip ol; sahibi biliniyorsa yeni gelenler öğrensin diye duyur."""
        if gen != self.gen or self.sahip_goruldu:
            return
        if self.sahip is None:
            ad, cid, metin = self.name, self.kimlik.uid, f"👑 {self.name} odanın sahibi oldu"
        else:
            ad, cid = self.sahip
            metin = f"👑 Oda sahibi: {ad}"
        threading.Thread(target=self.yayinla, args=(self.topic, metin, ad,
                                                    [SISTEM_ETIKETI, SAHIP_ETIKETI, self.cid_etiketi(cid)]),
                         daemon=True).start()

    def engelle(self, yazi):
        self.add_line([(f"• {yazi}", "error")])
        self.entry.delete(0, "end")
        self.entry.config(state="disabled")

    def kisi_sag_tik(self, e):
        if not self.kisi_sirasi:
            return
        i = self.users_box.nearest(e.y)
        if i < 0 or i >= len(self.kisi_sirasi):
            return
        hedef = self.kisi_sirasi[i]
        menu = tk.Menu(self.root, tearoff=0, bg=PANEL, fg=FG, activebackground=ACCENT,
                       font=("Segoe UI", 10))
        menu.add_command(label=hedef, state="disabled")
        menu.add_separator()
        sahip, yonetici = self.ben_sahip_miyim(), self.ben_yonetici_miyim()
        if not (sahip or yonetici):
            menu.add_command(label="Sadece oda sahibi ve yöneticiler atabilir", state="disabled")
        elif hedef == self.name:
            menu.add_command(label="Kendini atamazsın 🙂", state="disabled")
        elif self.sahip and hedef == self.sahip[0]:
            menu.add_command(label="Oda sahibine dokunulmaz 👑", state="disabled")
        else:
            menu.add_command(label="👢 Odadan At", command=lambda: self.mod_komut("kick", hedef))
            if hedef in self.banlar:
                menu.add_command(label="✅ Banı Kaldır", command=lambda: self.mod_komut("unban", hedef))
            else:
                menu.add_command(label="⛔ Banla", command=lambda: self.mod_komut("ban", hedef))
            if sahip:
                menu.add_separator()
                if hedef in self.yonetici_adlari():
                    menu.add_command(label="⭐ Yöneticiliği Al", command=lambda: self.mod_komut("unadmin", hedef))
                elif self.kisi_cid.get(hedef):
                    menu.add_command(label="⭐ Yönetici Yap", command=lambda: self.mod_komut("admin", hedef))
                else:
                    menu.add_command(label="⭐ Yönetici yapmak için önce bir mesaj yazması lazım",
                                     state="disabled")
        menu.tk_popup(e.x_root, e.y_root)

    def mod_komut(self, tur, hedef):
        metin = {"kick": f"👢 {hedef} odadan atıldı",
                 "ban": f"⛔ {hedef} odadan banlandı",
                 "unban": f"✅ {hedef} adlı kişinin banı kaldırıldı",
                 "admin": f"⭐ {hedef} artık yönetici",
                 "unadmin": f"{hedef} artık yönetici değil"}[tur]
        if tur == "ban" and not messagebox.askyesno("DWChat", f"{hedef} banlansın mı?"):
            return
        etiketler = [SISTEM_ETIKETI, MOD_ETIKETI, tur, self.cid_etiketi(),
                     "h_" + hedef.encode("utf-8").hex()]
        if tur == "admin":
            etiketler.append("y_" + self.kisi_cid[hedef])
        threading.Thread(target=self.yayinla, args=(self.topic, metin, self.name, etiketler),
                         daemon=True).start()

    def sahip_mesaji(self, m, etiketler):
        cid = next((t[2:] for t in etiketler if t.startswith("c_")), None)
        ad = m.get("title")
        # eski sistemden kalan (doğrulanmamış) sahiplik duyuruları geçersiz
        if not ad or not cid or m.get("time", 0) < ESKI_MESAJ_SINIRI:
            return
        if self.sahip is None:
            self.sahip = (ad, cid)
            self.ayar["sahipler"][self.topic] = [ad, cid]
            ayarlari_yaz(self.ayar)
        if self.sahip == (ad, cid):
            self.sahip_goruldu = True
            self.kisiler.add(ad)
            self.kisileri_ciz()

    def mod_mesaji(self, m, etiketler):
        """Oda sahibinden / yöneticiden gelen komutu uygular."""
        if m.get("time", 0) < ESKI_MESAJ_SINIRI:
            return False                                   # eski sistemin komutları geçersiz
        cid = next((t[2:] for t in etiketler if t.startswith("c_")), None)
        veren = (m.get("title"), cid)
        sahipten = bool(self.sahip) and veren == self.sahip
        if not (sahipten or veren in self.yoneticiler):
            return False                                   # yetkisiz / sahte komut, yok say
        try:
            hedef = next((bytes.fromhex(t[2:]).decode("utf-8", "ignore")
                          for t in etiketler if t.startswith("h_")), None)
        except ValueError:
            return False
        tur = next((t for t in ("kick", "ban", "unban", "admin", "unadmin") if t in etiketler), None)
        if not hedef or not tur:
            return False
        if tur in ("admin", "unadmin") and not sahipten:
            return False                                   # yönetici atamayı sadece sahip yapar
        if self.sahip and hedef == self.sahip[0]:
            return False                                   # sahibe dokunulmaz
        if tur == "ban":
            self.banlar.add(hedef)
        elif tur == "unban":
            self.banlar.discard(hedef)
        elif tur == "admin":
            ycid = next((t[2:] for t in etiketler if t.startswith("y_")), None)
            if not ycid:
                return False
            self.yoneticiler = {y for y in self.yoneticiler if y[0] != hedef} | {(hedef, ycid)}
        elif tur == "unadmin":
            self.yoneticiler = {y for y in self.yoneticiler if y[0] != hedef}
        self.ayar["banlar"][self.topic] = sorted(self.banlar)
        self.ayar["yoneticiler"][self.topic] = sorted(list(y) for y in self.yoneticiler)
        ayarlari_yaz(self.ayar)
        self.kisileri_ciz()

        if hedef == self.name:
            if tur == "ban":
                self.engelle("⛔ Bu odadan banlandın.")
            elif tur == "admin":
                self.add_line([("• ⭐ Artık bu odanın yöneticisisin! Sağdaki listede birine sağ tıklayıp "
                                "atabilir / banlayabilirsin.", "system")])
            elif tur == "unban":
                self.entry.config(state="normal")
                self.add_line([("• ✅ Banın kaldırıldı, tekrar yazabilirsin.", "system")])
            elif tur == "kick" and m.get("time", 0) > self.giris_zamani:
                self.atildim = True
                self.engelle("👢 Odadan atıldın. Tekrar girmek için soldaki "
                             "Sunucular listesinden odaya tıkla.")
        return True

    # ---------- Sohbeti temizle ----------
    def sohbeti_temizle(self):
        if not messagebox.askyesno("DWChat", "Bu odadaki eski mesajlar senin ekranından silinsin mi?\n"
                                             "(Sadece sende silinir, diğer kişilerde kalır.)"):
            return
        self.ayar["temizlendi"][self.topic] = time.time()
        ayarlari_yaz(self.ayar)
        self.gecmis = []
        self.yerel_gecmisi_kaydet()
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.config(state="disabled")
        self.add_line([("• Sohbet temizlendi", "system")])

    # ---------- Emoji sekmesi ----------
    def emoji_ac(self):
        if self.emoji_pencere and self.emoji_pencere.winfo_exists():
            self.emoji_pencere.destroy()
            return
        p = tk.Toplevel(self.root)
        self.emoji_pencere = p
        p.title("Emoji")
        p.configure(bg=PANEL)
        p.resizable(False, False)
        p.transient(self.root)
        x = self.emoji_btn.winfo_rootx() - 300
        y = self.emoji_btn.winfo_rooty() - 330
        p.geometry(f"+{max(x, 0)}+{max(y, 60)}")

        sekmeler = tk.Frame(p, bg=PANEL)
        sekmeler.pack(fill="x", padx=6, pady=(6, 0))
        izgara = tk.Frame(p, bg=PANEL)
        izgara.pack(padx=6, pady=6)

        def goster(ad):
            for w in izgara.winfo_children():
                w.destroy()
            for n, e in enumerate(emoji_listesi(EMOJILER[ad])):
                tk.Button(izgara, text=e, font=("Segoe UI Emoji", 15), width=2,
                          bg=PANEL, fg=FG, activebackground=BG, relief="flat",
                          cursor="hand2", command=lambda e=e: self.emoji_ekle(e)
                          ).grid(row=n // 10, column=n % 10)

        for ad in EMOJILER:
            tk.Button(sekmeler, text=ad, font=("Segoe UI", 9), bg=BG, fg=FG,
                      activebackground=ACCENT, relief="flat", cursor="hand2",
                      command=lambda ad=ad: goster(ad)).pack(side="left", padx=2)
        goster("Yüzler")

    def emoji_ekle(self, e):
        if str(self.entry.cget("state")) == "disabled":
            return
        self.entry.insert("insert", e)
        self.entry.focus()

    # ---------- @etiket: dürtme ----------
    def durtuldum(self, kim):
        try:
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)
            self.root.after(800, lambda: self.root.attributes("-topmost", False))
            self.root.bell()
        except tk.TclError:
            pass
        if self.durt_yazisi:
            self.durt_yazisi.destroy()
        yazi = tk.Label(self.root, text=f"👉 {kim}\nSENİ DÜRTTÜ!", font=("Segoe UI", 34, "bold"),
                        bg="#ffcc00", fg="#1e1f26", padx=40, pady=25)
        yazi.place(relx=0.5, rely=0.5, anchor="center")
        self.durt_yazisi = yazi
        self.root.after(3000, lambda: yazi.destroy() if yazi.winfo_exists() else None)

        # pencereyi salla
        try:
            x, y = self.root.winfo_x(), self.root.winfo_y()
        except tk.TclError:
            return
        for i, dx in enumerate([12, -12, 10, -10, 6, -6, 3, -3, 0]):
            self.root.after(40 * i, lambda dx=dx: self.root.geometry(f"+{x + dx}+{y}"))

    # ---------- Mesajları göster ----------
    def add_line(self, parts):
        self.text.config(state="normal")
        for txt, tag in parts:
            self.text.insert("end", txt, tag)
        self.text.insert("end", "\n")
        self.text.config(state="disabled")
        self.text.see("end")

    def kisi_ekle(self, ad):
        if ad and ad not in self.kisiler:
            self.kisiler.add(ad)
            self.kisileri_ciz()

    def kisileri_ciz(self):
        self.users_box.delete(0, "end")
        self.kisi_sirasi = sorted(self.kisiler, key=str.lower)
        for u in self.kisi_sirasi:
            if self.sahip and u == self.sahip[0]:
                isaret = "👑 "
            elif u in self.banlar:
                isaret = "⛔ "
            elif u in self.yonetici_adlari():
                isaret = "⭐ "
            else:
                isaret = "● "
            self.users_box.insert("end", isaret + u + (" (sen)" if u == self.name else ""))

    def mesaj_goster(self, m):
        """m: veritabanından gelen mesaj sözlüğü"""
        if m.get("id") in self.gorulen_idler:
            return
        if m.get("time", 0) <= self.ayar["temizlendi"].get(self.topic, 0):
            return                                      # temizlenmeden önceki mesaj
        self.gorulen_idler.add(m.get("id"))
        saat = datetime.datetime.fromtimestamp(m.get("time", time.time()))
        bugun = saat.date() == datetime.date.today()
        zaman = saat.strftime("%H:%M" if bugun else "%d.%m %H:%M")

        etiketler = m.get("tags") or []
        if SAHIP_ETIKETI in etiketler:
            self.sahip_mesaji(m, etiketler)
            self.add_line([(f"• {zaman}  {m.get('message', '')}", "system")])
        elif MOD_ETIKETI in etiketler:
            if not self.mod_mesaji(m, etiketler):
                return
            self.add_line([(f"• {zaman}  {m.get('message', '')}", "system")])
        elif SISTEM_ETIKETI in etiketler:
            self.add_line([(f"• {zaman}  {m.get('message', '')}", "system")])
        else:
            ad = m.get("title") or "Anonim"
            if ad in self.banlar:
                return                                    # banlı kişinin mesajı gizlenir
            cid = next((t[2:] for t in etiketler if t.startswith("c_")), None)
            # SAHTE uyarısı kaldırıldı (komut güvenliği yine kimlikle korunuyor)
            sahte = False
            claude_mu = (ad, cid) == CLAUDE
            if cid and not sahte:
                self.kisi_cid[ad] = cid
            tag = "me" if ad == self.name and not sahte else "other"
            metin = m.get("message", "")
            parcalar = [(f"{zaman}  ", "time")]
            if sahte:
                parcalar.append(("⚠️ SAHTE ", "error"))
            elif not cid:
                parcalar.append(("🌐 ", "time"))
            elif claude_mu:
                parcalar.append(("🤖 ", None))
            parcalar += [(ad, tag), (": ", None)]
            if metin.startswith(DOSYA_ISARET):               # dosya eki mesajı
                try:
                    dad, durl = metin[len(DOSYA_ISARET):].split("\x01", 1)
                except ValueError:
                    dad, durl = "dosya", ""
                self.dosya_satiri(parcalar, dad, durl)
                self.kisi_ekle(ad)
            else:
                for p in re.split(r"(@[^\s@]+)", metin):     # @etiketleri renklendir
                    if p.startswith("@") and len(p) > 1:
                        parcalar.append((p, "etiket_ben" if p[1:].lower() == self.name.lower() else "etiket"))
                    elif p:
                        parcalar.append((p, None))
                self.add_line(parcalar)
                self.kisi_ekle(ad)
                if (ad != self.name and m.get("time", 0) > self.giris_zamani
                        and re.search(r"@" + re.escape(self.name) + r"(?![^\s@])", metin, re.IGNORECASE)):
                    self.durtuldum(ad)

        self.gecmis.append({k: m.get(k) for k in ("id", "time", "title", "message", "tags")})
        self.yerel_gecmisi_kaydet()

    # ---------- Yerel geçmiş (12 saatten eski mesajlar kaybolmasın) ----------
    def gecmis_dosyasi(self):
        return os.path.join(KAYIT_KLASORU, self.topic + ".json")

    def yerel_gecmisi_yukle(self):
        try:
            with open(self.gecmis_dosyasi(), encoding="utf-8") as f:
                for m in json.load(f):
                    self.mesaj_goster(m)
        except (OSError, ValueError):
            pass

    def yerel_gecmisi_kaydet(self):
        try:
            os.makedirs(KAYIT_KLASORU, exist_ok=True)
            with open(self.gecmis_dosyasi(), "w", encoding="utf-8") as f:
                json.dump(self.gecmis[-500:], f, ensure_ascii=False)
        except OSError:
            pass

    # ---------- İnternet ----------
    def yayinla(self, topic, mesaj, baslik, etiketler=None):
        gen = self.gen
        try:
            token = self.kimlik.hazirla()
            veri = {"time": {".sv": "timestamp"}, "message": mesaj, "uid": self.kimlik.uid}
            if baslik:
                veri["title"] = baslik
            if etiketler:
                veri["tags"] = etiketler
            kod, cevap = istek(f"/odalar/{topic}.json?auth={token}",
                               json.dumps(veri, ensure_ascii=False).encode("utf-8"))
            if 200 <= kod < 300:
                return True
            self.q.put({"_gen": gen, "_hata": "Mesaj gönderilemedi: uygulaman eski olabilir, güncelle (hata 401)."
                        if kod == 401 else f"Mesaj gönderilemedi (hata {kod})."})
        except Exception as e:
            self.q.put({"_gen": gen, "_hata": f"Mesaj gönderilemedi: {e}"})
        return False

    def dinle(self, gen, topic):
        """Odayı canlı dinler; bağlantı koparsa yeniden bağlanır (kaçan mesajlar da gelir).
        Oda değişince (gen değişince) kendiliğinden durur."""
        hata_gosterildi = False

        def mesaj_ekle(anahtar, v):
            m = mesaj_cevir(anahtar, v)
            if m:
                m["_gen"] = gen
                self.q.put(m)

        def olay(tur, veri):
            yol, icerik = veri.get("path", "/"), veri.get("data")
            if yol == "/":
                if isinstance(icerik, dict):          # ilk açılış ya da toplu güncelleme
                    for k in sorted(icerik):
                        mesaj_ekle(k, icerik[k])
            else:
                parcalar = yol.strip("/").split("/")
                if len(parcalar) == 1:                # yeni tek mesaj
                    mesaj_ekle(parcalar[0], icerik)

        while self.calisiyor and self.gen == gen:
            try:
                tur = None
                for satir in canli_akis(f"/odalar/{topic}.json{SORGU_SON_100}"):
                    if not self.calisiyor or self.gen != gen:
                        return
                    if hata_gosterildi:
                        self.q.put({"_gen": gen, "_bilgi": "Bağlantı geri geldi."})
                        hata_gosterildi = False
                    if satir.startswith("event:"):
                        tur = satir[6:].strip()
                    elif satir.startswith("data:") and tur in ("put", "patch"):
                        try:
                            olay(tur, json.loads(satir[5:].strip()))
                        except ValueError:
                            pass
                    elif satir.startswith("data:") and tur in ("cancel", "auth_revoked"):
                        raise OSError("erişim reddedildi")
                time.sleep(1)                         # sunucu bağlantıyı kapattı: sessizce yeniden bağlan
                continue
            except Exception as e:
                if self.gen != gen:
                    return
                if not hata_gosterildi:
                    self.q.put({"_gen": gen, "_hata": f"Odaya bağlanılamıyor ({e}), tekrar deneniyor..."})
                    hata_gosterildi = True
                time.sleep(5)

    def send_msg(self):
        if str(self.entry.cget("state")) == "disabled":
            return
        text = self.entry.get().strip()[:3000]
        if not text:
            return
        self.entry.delete(0, "end")
        threading.Thread(target=self.yayinla, args=(self.topic, text, self.name, [self.cid_etiketi()]),
                         daemon=True).start()

    def dosya_satiri(self, onek, ad, url):
        """Önek parçalarını yazar, sonuna tıklanınca Downloads'a inen dosya bağlantısı ekler."""
        self.dosya_sayac += 1
        etiket = "dosya_%d" % self.dosya_sayac
        self.text.config(state="normal")
        for txt, tag in onek:
            self.text.insert("end", txt, tag)
        self.text.insert("end", "📎 " + ad + "  (indir)", ("dosya", etiket))
        self.text.insert("end", "\n")
        if url:
            self.text.tag_bind(etiket, "<Button-1>", lambda e, u=url, a=ad: self.dosya_indir(u, a))
            self.text.tag_bind(etiket, "<Enter>", lambda e: self.text.config(cursor="hand2"))
            self.text.tag_bind(etiket, "<Leave>", lambda e: self.text.config(cursor="arrow"))
        self.text.config(state="disabled")
        self.text.see("end")

    def dosya_ac(self):
        """Dosya seçtirir, catbox'a yükler, sonra odaya dosya mesajı atar."""
        if str(self.entry.cget("state")) == "disabled":
            return
        yol = filedialog.askopenfilename(title="Gönderilecek dosya")
        if not yol:
            return
        ad = os.path.basename(yol)
        self.add_line([(f"• {ad} yükleniyor...", "system")])
        gen = self.gen

        def isle():
            try:
                url = dosya_yukle(yol)
            except Exception as e:
                self.q.put({"_gen": gen, "_hata": f"Dosya yüklenemedi: {e}"})
                return
            mesaj = DOSYA_ISARET + ad + "\x01" + url
            self.yayinla(self.topic, mesaj, self.name, [self.cid_etiketi()])

        threading.Thread(target=isle, daemon=True).start()

    def dosya_indir(self, url, ad):
        """Dosyayı Downloads klasörüne indirir."""
        self.add_line([(f"• {ad} indiriliyor...", "system")])
        gen = self.gen

        def isle():
            try:
                klasor = os.path.join(os.path.expanduser("~"), "Downloads")
                os.makedirs(klasor, exist_ok=True)
                hedef = os.path.join(klasor, ad)
                taban, uzanti = os.path.splitext(hedef)
                i = 1
                while os.path.exists(hedef):
                    hedef = f"{taban} ({i}){uzanti}"
                    i += 1
                try:
                    with urllib.request.urlopen(
                            urllib.request.Request(url, headers={"User-Agent": "DWChat/2.0"}),
                            timeout=180, context=SSL_CTX) as c, open(hedef, "wb") as f:
                        while True:
                            parca = c.read(65536)
                            if not parca:
                                break
                            f.write(parca)
                except (urllib.error.URLError, ssl.SSLError, OSError):
                    subprocess.run([CURL, "-s", "-L", "-o", hedef, url],
                                   timeout=240, creationflags=PENCERESIZ)
                if not os.path.exists(hedef) or os.path.getsize(hedef) == 0:
                    raise OSError("dosya inmedi")
                self.q.put({"_gen": gen, "_bilgi": f"📥 {os.path.basename(hedef)} indirildi (Downloads)."})
            except Exception as e:
                self.q.put({"_gen": gen, "_hata": f"İndirilemedi: {e}"})

        threading.Thread(target=isle, daemon=True).start()

    def poll(self):
        try:
            while True:
                m = self.q.get_nowait()
                if "_guncelle" in m:
                    self.guncelle(m["_guncelle"])
                    continue
                if "_hesap" in m:
                    tur, veri = m["_hesap"]
                    if tur == "ok":
                        self.hesap_basarili(veri)
                    elif getattr(self, "hesap_btn", None):
                        self.hesap_btn.config(state="normal")
                        self.hesap_durum.config(fg="#ff7b7b", text=veri)
                    continue
                if m.get("_gen") != self.gen:
                    continue                            # eski odadan kalan mesaj
                if "_hata" in m:
                    self.add_line([(f"• {m['_hata']}", "error")])
                elif "_bilgi" in m:
                    self.add_line([(f"• {m['_bilgi']}", "system")])
                else:
                    self.mesaj_goster(m)
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def close(self):
        self.calisiyor = False
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    DWChat(root)
    root.mainloop()
