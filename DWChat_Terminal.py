"""
DWChat Terminal - DWChat sohbetlerine CMD'den (pencere olmadan) bağlanır.

Çalıştırmak için: CMD'de  python DWChat_Terminal.py  (ya da dosyaya çift tıkla)

Mesaj yazıp Enter'a bas. Komutlar (başına / koymana gerek yok):
  yardim              komutları gösterir
  kim                 odada görülenleri ve rollerini listeler
  op <ad>             yönetici yapar          (sadece oda sahibi)
  deop <ad>           yöneticiliği alır       (sadece oda sahibi)
  kick <ad>           odadan atar             (sahip / yönetici)
  ban <ad>            banlar                  (sahip / yönetici)
  unban <ad>          banı kaldırır           (sahip / yönetici)
  oda <ad>            başka odaya geçer
  olustur <ad>        yeni oda oluşturur (sahibi sen olursun)
  odalar              kayıtlı odaları listeler
  temizle             ekranı temizler
  cikis               çıkar

DWChat.py ile aynı klasördeyse aynı kimliği ve oda listesini kullanır
(yani orada oda sahibiysen burada da sahipsin).
"""

import getpass
import hashlib
import json
import os
import queue
import random
import re
import ssl
import subprocess
import sys
import threading
import time
import datetime
import urllib.error
import urllib.parse
import urllib.request

# ------------------------------------------------------------------ ayarlar
VERITABANI = "https://dwchat-c6ee4-default-rtdb.europe-west1.firebasedatabase.app"
SURUM = 3                                                       # bu dosyanın sürümü
SURUM_ADRESI = "https://raw.githubusercontent.com/eymenegetekiner-alt/DWChat/main/surum.json"
API_ANAHTARI = "AIzaSyBy0z9EYh7wIe2sfgbp6_U7p7BUDeDy0lU"
GIRIS_SIFRESI_OZETI = "1be8c0f146e05ecac0004f32da7d28bd6a4519d9e42570387a7e70af87d4ec46"
SISTEM, SAHIP, MOD = "dwchat_sistem", "dwchat_sahip", "dwchat_mod"
CLAUDE = ("Claude", "fnWS9wFVdJS22TSH92zIgeoE3OG3")
ESKI_MESAJ_SINIRI = 1797672800
KLASOR = os.path.dirname(os.path.abspath(__file__))
AYAR_DOSYASI = os.path.join(KLASOR, "DWChat_gecmis", "ayarlar.json")   # DWChat.py ile ortak
SORGU_SON_100 = "?orderBy=%22%24key%22&limitToLast=100"

try:
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CTX = ssl.create_default_context()
CURL = "curl.exe" if os.name == "nt" else "curl"
PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# ------------------------------------------------------------------ renkler
if os.name == "nt":
    os.system("")            # Windows CMD'de renkleri aç
R = {"sifirla": "\x1b[0m", "gri": "\x1b[90m", "kirmizi": "\x1b[91m", "yesil": "\x1b[92m",
     "sari": "\x1b[93m", "mavi": "\x1b[94m", "mor": "\x1b[95m", "camgobegi": "\x1b[96m",
     "kalin": "\x1b[1m", "sariarka": "\x1b[30;103m"}
AD_RENKLERI = ["yesil", "camgobegi", "mor", "sari", "kirmizi"]


def renk(metin, *adlar):
    return "".join(R[a] for a in adlar) + metin + R["sifirla"]


# ------------------------------------------------------------------ internet
def http_istek(url, veri=None, tur="application/json", timeout=15):
    try:
        r = urllib.request.Request(url, data=veri, method="POST" if veri is not None else "GET",
                                   headers={"User-Agent": "DWChat-Terminal/1.0", "Content-Type": tur})
        with urllib.request.urlopen(r, timeout=timeout, context=SSL_CTX) as c:
            return c.status, c.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, ssl.SSLError, OSError):
        pass
    komut = [CURL, "-s", "-m", str(timeout), "-w", "\n%{http_code}"]
    if veri is not None:
        komut += ["-X", "POST", "-H", "Content-Type: " + tur, "--data-binary", "@-"]
    komut.append(url)
    p = subprocess.run(komut, input=veri, capture_output=True, timeout=timeout + 5, creationflags=PENCERESIZ)
    govde, _, kod = p.stdout.decode("utf-8", "replace").rpartition("\n")
    return int(kod or 0), govde


def satirlar(r):
    tampon = b""
    while True:
        parca = r.read1(65536)
        if not parca:
            return
        tampon += parca
        while b"\n" in tampon:
            satir, tampon = tampon.split(b"\n", 1)
            yield satir


def canli_akis(yol):
    url = VERITABANI + yol
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers={
            "Accept": "text/event-stream", "User-Agent": "DWChat-Terminal/1.0"}), timeout=90, context=SSL_CTX)
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, ssl.SSLError, OSError):
        r = None
    if r is not None:
        with r:
            for s in satirlar(r):
                yield s.decode("utf-8", "replace").rstrip("\r")
        return
    p = subprocess.Popen([CURL, "-sN", "--speed-time", "90", "--speed-limit", "1",
                          "-H", "Accept: text/event-stream", url], stdout=subprocess.PIPE, creationflags=PENCERESIZ)
    try:
        for s in p.stdout:
            yield s.decode("utf-8", "replace").rstrip("\r\n")
    finally:
        p.kill()


def oda_kodu(ad):
    kod = re.sub(r"[^A-Za-z0-9_-]+", "-", ad.strip().lower()).strip("-")
    return ("dwchat-" + kod)[:64] if kod else None


def ayar_oku():
    try:
        with open(AYAR_DOSYASI, encoding="utf-8") as f:
            a = json.load(f)
    except (OSError, ValueError):
        a = {}
    for k, v in (("ad", ""), ("odalar", []), ("sahipler", {}), ("banlar", {}), ("yoneticiler", {})):
        a.setdefault(k, v)
    a["sahipler"] = {k: v for k, v in a["sahipler"].items() if v and len(v[1]) >= 20}
    a["yoneticiler"] = {k: [y for y in v if len(y[1]) >= 20] for k, v in a["yoneticiler"].items()}
    return a


def ayar_yaz(yeni):
    """Ortak ayar dosyasına yazar; DWChat.py'nin bu arada yazdıklarını silmemek için önce okur."""
    try:
        os.makedirs(os.path.dirname(AYAR_DOSYASI), exist_ok=True)
        guncel = ayar_oku()
        for k in ("ad", "kimlik", "son_oda"):
            if k in yeni:
                guncel[k] = yeni[k]
        for o in yeni["odalar"]:
            if o not in guncel["odalar"]:
                guncel["odalar"].insert(0, o)
        if yeni.get("kimlik") and (guncel.get("kimlik") or {}).get("uid") != yeni["kimlik"]["uid"]:
            guncel["kimlik"] = yeni["kimlik"]               # yeni kimlik: eski kayıtlar geçersiz
            guncel["sahipler"], guncel["yoneticiler"] = {}, {}
        for k in ("sahipler", "banlar", "yoneticiler"):
            guncel[k].update(yeni[k])
        with open(AYAR_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(guncel, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


class Kimlik:
    def __init__(self, ayar):
        self.ayar, self.token, self.bitis, self.kilit = ayar, None, 0, threading.Lock()

    @property
    def uid(self):
        return (self.ayar.get("kimlik") or {}).get("uid")

    def hazirla(self):
        with self.kilit:
            k = self.ayar.get("kimlik")
            if not k:
                kod, t = http_istek("https://identitytoolkit.googleapis.com/v1/accounts:signUp?key=" + API_ANAHTARI,
                                    b'{"returnSecureToken":true}')
                if kod != 200:
                    raise OSError(f"kimlik alınamadı ({kod})")
                j = json.loads(t)
                self.ayar["kimlik"] = {"uid": j["localId"], "rt": j["refreshToken"]}
                self.ayar["sahipler"], self.ayar["yoneticiler"] = {}, {}
                ayar_yaz(self.ayar)
                self.token, self.bitis = j["idToken"], time.time() + 3300
            elif not self.token or time.time() > self.bitis:
                govde = ("grant_type=refresh_token&refresh_token=" + urllib.parse.quote(k["rt"])).encode()
                kod, t = http_istek("https://securetoken.googleapis.com/v1/token?key=" + API_ANAHTARI,
                                    govde, tur="application/x-www-form-urlencoded")
                if kod != 200:
                    raise OSError(f"giriş yenilenemedi ({kod})")
                self.token, self.bitis = json.loads(t)["id_token"], time.time() + 3300
            return self.token


# ------------------------------------------------------------------ ekran
class Ekran:
    """Gelen mesajları yazarken alttaki yazma satırını bozmaz."""
    def __init__(self):
        self.kilit = threading.Lock()
        self.tampon = []
        self.istem = "> "

    def ciz(self):
        sys.stdout.write("\r\x1b[2K" + renk(self.istem, "kalin") + "".join(self.tampon))
        sys.stdout.flush()

    def yaz(self, satir=""):
        with self.kilit:
            sys.stdout.write("\r\x1b[2K" + satir + "\n")
            self.ciz()

    def satir_oku(self):
        if os.name != "nt":
            return input(self.istem)
        import msvcrt
        self.tampon = []
        with self.kilit:
            self.ciz()
        while True:
            ch = msvcrt.getwch()
            with self.kilit:
                if ch in ("\r", "\n"):
                    satir = "".join(self.tampon)
                    self.tampon = []
                    sys.stdout.write("\r\x1b[2K")
                    sys.stdout.flush()
                    return satir
                if ch == "\x03":
                    raise KeyboardInterrupt
                if ch in ("\x00", "\xe0"):          # ok tuşları vb.
                    msvcrt.getwch()
                    continue
                if ch == "\b":
                    if self.tampon:
                        self.tampon.pop()
                elif ch == "\x1b":
                    self.tampon = []
                elif ch.isprintable():
                    if len(self.tampon) < 3000:
                        self.tampon.append(ch)
                self.ciz()


# ------------------------------------------------------------------ sohbet
class Terminal:
    def __init__(self):
        self.ayar = ayar_oku()
        self.kimlik = Kimlik(self.ayar)
        self.ekran = Ekran()
        self.ad = self.oda = self.topic = None
        self.gen = 0
        self.calisiyor = True

    # ----- yardımcılar
    def sis(self, t):
        self.ekran.yaz(renk("• " + t, "gri"))

    def hata(self, t):
        self.ekran.yaz(renk("• " + t, "kirmizi"))

    def ad_rengi(self, ad):
        if ad == self.ad:
            return renk(ad, "mavi", "kalin")
        return renk(ad, AD_RENKLERI[sum(map(ord, ad)) % len(AD_RENKLERI)], "kalin")

    def yonetici_adlari(self):
        return {a for a, _ in self.yoneticiler}

    def ben_sahip_miyim(self):
        return self.sahip == (self.ad, self.kimlik.uid)

    def ben_yonetici_miyim(self):
        return (self.ad, self.kimlik.uid) in self.yoneticiler

    def kaydet(self):
        if self.sahip:
            self.ayar["sahipler"][self.topic] = list(self.sahip)
        self.ayar["banlar"][self.topic] = sorted(self.banlar)
        self.ayar["yoneticiler"][self.topic] = sorted(list(y) for y in self.yoneticiler)
        ayar_yaz(self.ayar)

    # ----- gönderme
    def yayinla(self, mesaj, baslik=None, etiketler=None, topic=None):
        topic = topic or self.topic
        try:
            token = self.kimlik.hazirla()
            veri = {"time": {".sv": "timestamp"}, "message": mesaj, "uid": self.kimlik.uid}
            if baslik:
                veri["title"] = baslik
            if etiketler:
                veri["tags"] = etiketler
            kod, _ = http_istek(f"{VERITABANI}/odalar/{topic}.json?auth={token}",
                                json.dumps(veri, ensure_ascii=False).encode("utf-8"))
            if kod == 401:
                self.hata("Mesaj gönderilemedi: uygulaman eski olabilir, güncelle (hata 401).")
            elif not 200 <= kod < 300:
                self.hata(f"Mesaj gönderilemedi (hata {kod}).")
        except Exception as e:
            self.hata(f"Mesaj gönderilemedi: {e}")

    def arka_planda(self, *a, **k):
        threading.Thread(target=self.yayinla, args=a, kwargs=k, daemon=True).start()

    # ----- oda
    def oda_degistir(self, oda):
        self.gen += 1
        self.oda, self.topic = oda, oda_kodu(oda)
        s = self.ayar["sahipler"].get(self.topic)
        self.sahip = tuple(s) if s else None
        self.sahip_goruldu = False
        self.banlar = set(self.ayar["banlar"].get(self.topic, []))
        self.yoneticiler = {tuple(y) for y in self.ayar["yoneticiler"].get(self.topic, [])}
        self.kisiler, self.kisi_cid, self.gorulen = set(), {}, set()
        self.giris = time.time()
        self.engelli = False
        if oda not in self.ayar["odalar"]:
            self.ayar["odalar"].insert(0, oda)
        self.ayar["son_oda"] = oda
        ayar_yaz(self.ayar)
        if os.name == "nt":
            os.system("title DWChat Terminal - " + re.sub(r"[&|<>^]", "", oda))
        self.ekran.yaz(renk(f"━━━ # {oda} ━━━", "camgobegi", "kalin") + renk("  (yardım için: yardim)", "gri"))
        gen, topic = self.gen, self.topic
        threading.Thread(target=self.dinle, args=(gen, topic), daemon=True).start()
        if self.ad in self.banlar:
            self.engelli = True
            self.hata("⛔ Bu odadan banlandın, yazamazsın.")
        threading.Timer(5, self.sahiplik_kontrol, args=(gen,)).start()

    def sahiplik_kontrol(self, gen):
        if gen != self.gen or self.sahip_goruldu:
            return
        if self.sahip is None:
            self.yayinla(f"👑 {self.ad} odanın sahibi oldu", self.ad, [SISTEM, SAHIP, "c_" + self.kimlik.uid])
        else:
            self.yayinla(f"👑 Oda sahibi: {self.sahip[0]}", self.sahip[0], [SISTEM, SAHIP, "c_" + self.sahip[1]])

    # ----- dinleme
    def dinle(self, gen, topic):
        hata_var = False
        while self.calisiyor and self.gen == gen:
            try:
                tur = None
                for satir in canli_akis(f"/odalar/{topic}.json{SORGU_SON_100}"):
                    if not self.calisiyor or self.gen != gen:
                        return
                    if hata_var:
                        self.sis("Bağlantı geri geldi.")
                        hata_var = False
                    if satir.startswith("event:"):
                        tur = satir[6:].strip()
                    elif satir.startswith("data:") and tur in ("put", "patch"):
                        try:
                            d = json.loads(satir[5:].strip())
                        except ValueError:
                            continue
                        if not d:
                            continue
                        yol, icerik = d.get("path", "/"), d.get("data")
                        if yol == "/" and isinstance(icerik, dict):
                            for k in sorted(icerik):
                                self.mesaj(k, icerik[k], gen)
                        elif yol != "/" and len(yol.strip("/").split("/")) == 1:
                            self.mesaj(yol.strip("/"), icerik, gen)
                time.sleep(1)
            except Exception as e:
                if self.gen != gen:
                    return
                if not hata_var:
                    self.hata(f"Odaya bağlanılamıyor ({e}), tekrar deneniyor...")
                    hata_var = True
                time.sleep(5)

    def mesaj(self, anahtar, v, gen):
        if gen != self.gen or anahtar in self.gorulen or not isinstance(v, dict) or "message" not in v:
            return
        self.gorulen.add(anahtar)
        et = [t for t in (v.get("tags") or []) if isinstance(t, str) and not t.startswith("c_")]
        cid = v.get("uid")
        if cid:
            et.append("c_" + cid)
        zaman_s = (v.get("time") or 0) / 1000
        dt = datetime.datetime.fromtimestamp(zaman_s)
        zaman = renk(dt.strftime("%H:%M" if dt.date() == datetime.date.today() else "%d.%m %H:%M"), "gri")
        ad, metin = v.get("title") or "Anonim", v.get("message", "")

        if SAHIP in et:
            if v.get("title") and cid and zaman_s >= ESKI_MESAJ_SINIRI:
                if self.sahip is None:
                    self.sahip = (ad, cid)
                    self.kaydet()
                if self.sahip == (ad, cid):
                    self.sahip_goruldu = True
                    self.kisiler.add(ad)
            self.ekran.yaz(f"{zaman} " + renk("• " + metin, "gri"))
            return
        if MOD in et:
            if self.mod_komutu(v, et, cid, zaman_s):
                self.ekran.yaz(f"{zaman} " + renk("• " + metin, "sari"))
            return
        if SISTEM in et:
            self.ekran.yaz(f"{zaman} " + renk("• " + metin, "gri"))
            return

        if ad in self.banlar:
            return
        gercek = {a: c for a, c in self.yoneticiler}
        if self.sahip:
            gercek[self.sahip[0]] = self.sahip[1]
        gercek[CLAUDE[0]] = CLAUDE[1]
        eski = not cid and zaman_s < ESKI_MESAJ_SINIRI
        sahte = ad in gercek and gercek[ad] != cid and not eski
        if cid and not sahte:
            self.kisi_cid[ad] = cid
        isaret = ""
        if sahte:
            isaret = renk("⚠️ SAHTE ", "kirmizi", "kalin")
        elif not cid:
            isaret = "🌐 "
        elif (ad, cid) == CLAUDE:
            isaret = "🤖 "
        elif self.sahip and (ad, cid) == self.sahip:
            isaret = "👑 "
        elif (ad, cid) in self.yoneticiler:
            isaret = "⭐ "
        govde = re.sub(r"(@[^\s@]+)", lambda m_: renk(m_.group(1), "sariarka" if m_.group(1)[1:].lower()
                                                       == self.ad.lower() else "sari"), metin)
        self.ekran.yaz(f"{zaman} {isaret}{self.ad_rengi(ad)}: {govde}")
        self.kisiler.add(ad)
        if (ad != self.ad and zaman_s > self.giris
                and re.search(r"@" + re.escape(self.ad) + r"(?![^\s@])", metin, re.IGNORECASE)):
            self.ekran.yaz(renk(f"  👉 {ad} SENİ DÜRTTÜ!  ", "sariarka", "kalin") + "\a")

    def mod_komutu(self, v, et, cid, zaman_s):
        if zaman_s < ESKI_MESAJ_SINIRI:
            return False
        veren = (v.get("title"), cid)
        sahipten = bool(self.sahip) and veren == self.sahip
        if not (sahipten or veren in self.yoneticiler):
            return False
        try:
            hedef = next((bytes.fromhex(t[2:]).decode("utf-8", "ignore") for t in et if t.startswith("h_")), None)
        except ValueError:
            return False
        tur = next((t for t in ("kick", "ban", "unban", "admin", "unadmin") if t in et), None)
        if not hedef or not tur or (tur in ("admin", "unadmin") and not sahipten):
            return False
        if self.sahip and hedef == self.sahip[0]:
            return False
        if tur == "ban":
            self.banlar.add(hedef)
        elif tur == "unban":
            self.banlar.discard(hedef)
        elif tur == "admin":
            y = next((t[2:] for t in et if t.startswith("y_")), None)
            if not y:
                return False
            self.yoneticiler = {x for x in self.yoneticiler if x[0] != hedef} | {(hedef, y)}
        elif tur == "unadmin":
            self.yoneticiler = {x for x in self.yoneticiler if x[0] != hedef}
        self.kaydet()
        if hedef == self.ad:
            if tur == "ban":
                self.engelli = True
                self.hata("⛔ Bu odadan banlandın.")
            elif tur == "unban":
                self.engelli = False
                self.sis("✅ Banın kaldırıldı.")
            elif tur == "admin":
                self.sis("⭐ Artık bu odanın yöneticisisin!")
            elif tur == "kick" and zaman_s > self.giris:
                self.engelli = True
                self.hata("👢 Odadan atıldın. Tekrar girmek için: oda " + self.oda)
        return True

    # ----- komutlar
    def kisi_bul(self, ad):
        """Yazılan adı odadaki kişilerle eşleştirir (büyük/küçük harf fark etmez)."""
        for k in self.kisiler | set(self.kisi_cid) | {a for a, _ in self.yoneticiler}:
            if k.lower() == ad.lower():
                return k
        return None

    def mod_gonder(self, tur, hedef_yazi):
        hedef = self.kisi_bul(hedef_yazi)
        if not hedef:
            return self.hata(f"'{hedef_yazi}' adında birini görmedim. Kimler var: kim")
        sahip, yon = self.ben_sahip_miyim(), self.ben_yonetici_miyim()
        if tur in ("admin", "unadmin") and not sahip:
            return self.hata("Yönetici yapmayı / almayı sadece oda sahibi yapabilir.")
        if not (sahip or yon):
            return self.hata("Bunu sadece oda sahibi ve yöneticiler yapabilir.")
        if hedef == self.ad:
            return self.hata("Kendine bunu yapamazsın 🙂")
        if self.sahip and hedef == self.sahip[0]:
            return self.hata("Oda sahibine dokunulmaz 👑")
        if tur == "admin" and not self.kisi_cid.get(hedef):
            return self.hata(f"{hedef} önce bir mesaj yazmalı, sonra yönetici yapılabilir.")
        metin = {"kick": f"👢 {hedef} odadan atıldı", "ban": f"⛔ {hedef} odadan banlandı",
                 "unban": f"✅ {hedef} adlı kişinin banı kaldırıldı", "admin": f"⭐ {hedef} artık yönetici",
                 "unadmin": f"{hedef} artık yönetici değil"}[tur]
        et = [SISTEM, MOD, tur, "c_" + self.kimlik.uid, "h_" + hedef.encode("utf-8").hex()]
        if tur == "admin":
            et.append("y_" + self.kisi_cid[hedef])
        self.arka_planda(metin, self.ad, et)

    def yardim(self):
        for s in ["Komutlar (başına / koymana gerek yok):",
                  "  kim              odadakiler ve rolleri",
                  "  op <ad>          yönetici yap        (oda sahibi)",
                  "  deop <ad>        yöneticiliği al     (oda sahibi)",
                  "  kick <ad>        odadan at           (sahip / yönetici)",
                  "  ban <ad>         banla               (sahip / yönetici)",
                  "  unban <ad>       banı kaldır         (sahip / yönetici)",
                  "  oda <ad>         başka odaya geç",
                  "  olustur <ad>     yeni oda oluştur",
                  "  odalar           kayıtlı odalar",
                  "  temizle          ekranı temizle",
                  "  cikis            çık",
                  "Bunların dışında yazdığın her şey mesaj olarak gider. @ad yazarak birini dürtebilirsin."]:
            self.ekran.yaz(renk(s, "camgobegi"))

    def kim(self):
        if not self.kisiler:
            return self.sis("Henüz kimse görülmedi.")
        yon = self.yonetici_adlari()
        for k in sorted(self.kisiler, key=str.lower):
            rol = ("👑 sahip" if self.sahip and k == self.sahip[0] else "⛔ banlı" if k in self.banlar
                   else "⭐ yönetici" if k in yon else "")
            self.ekran.yaz(f"  {self.ad_rengi(k)} {renk(rol, 'gri')}{renk(' (sen)', 'gri') if k == self.ad else ''}")

    def komut_isle(self, satir):
        """Komutsa çalıştırır ve True döner; değilse False (mesaj olarak gönderilir)."""
        s = satir.strip()
        yalin = s.lstrip("/!")
        parca = yalin.split(None, 1)
        if not parca:
            return True
        k, arg = parca[0].lower(), (parca[1].strip() if len(parca) > 1 else "")
        acik = s[:1] in "/!"           # başında / ya da ! varsa kesin komut
        tek = {"yardim": self.yardim, "yardım": self.yardim, "help": self.yardim, "kim": self.kim,
               "odalar": lambda: self.sis("Odalar: " + ", ".join(self.ayar["odalar"])),
               "temizle": lambda: os.system("cls" if os.name == "nt" else "clear")}
        if k in tek and (not arg or acik):
            tek[k]()
            return True
        if k in ("cikis", "çıkış", "cıkıs", "exit", "quit") and (not arg or acik):
            raise KeyboardInterrupt
        modlar = {"op": "admin", "deop": "unadmin", "kick": "kick", "ban": "ban", "unban": "unban"}
        if k in modlar and arg and (acik or " " not in arg):
            self.mod_gonder(modlar[k], arg)
            return True
        if k in ("oda", "olustur", "oluştur") and arg and (acik or " " not in arg or k != "oda"):
            if not oda_kodu(arg):
                self.hata("Oda adı harf veya rakam içermeli.")
            elif k == "oda":
                self.oda_degistir(arg)
            else:
                kod = f"{oda_kodu(arg)[7:47]}-{random.randint(1000, 9999)}"
                self.oda_degistir(kod)
                self.sis(f"Odan hazır, sahibi sensin 👑  Oda kodu: {kod}")
            return True
        return False

    # ----- güncelleme
    def guncelleme_kontrol(self):
        try:
            kod, t = http_istek(SURUM_ADRESI + "?t=" + str(int(time.time())), timeout=10)
            bilgi = json.loads(t) if kod == 200 else {}
        except Exception:
            return
        if bilgi.get("terminal", 0) <= SURUM or not bilgi.get("terminal_url"):
            return
        cevap = input(renk("DWChat Terminal'in yeni sürümü var! Güncelleyeyim mi? (e/h): ", "sari", "kalin"))
        if cevap.strip().lower() not in ("e", "evet", "y", "yes"):
            return
        try:
            kod, yeni = http_istek(bilgi["terminal_url"] + "?t=" + str(int(time.time())), timeout=30)
            if kod != 200 or "class Terminal" not in yeni:
                raise OSError(f"indirilemedi ({kod})")
            with open(os.path.abspath(__file__), "w", encoding="utf-8") as f:
                f.write(yeni)
        except Exception as e:
            print(renk(f"Güncellenemedi: {e}", "kirmizi"))
            return
        print(renk("Güncellendi ✅ Yeniden başlatılıyor...", "yesil"))
        subprocess.call([sys.executable, os.path.abspath(__file__)])
        os._exit(0)

    # ----- başlat
    def calistir(self):
        if os.name == "nt":
            os.system("title DWChat Terminal")
        print(renk("""
  ____  __        __   ____ _           _
 |  _ \\ \\ \\      / /  / ___| |__   __ _| |_
 | | | | \\ \\ /\\ / /  | |   | '_ \\ / _` | __|
 | |_| |  \\ V  V /   | |___| | | | (_| | |_
 |____/    \\_/\\_/     \\____|_| |_|\\__,_|\\__|   Terminal
""", "mavi", "kalin"))
        self.guncelleme_kontrol()
        varsayilan = self.ayar.get("ad") or ""
        self.ad = (input(f"Adın [{varsayilan}]: ").strip() or varsayilan)[:20]
        while not self.ad:
            self.ad = input("Adın: ").strip()[:20]
        son = self.ayar.get("son_oda") or (self.ayar["odalar"][0] if self.ayar["odalar"] else "")
        oda = input(f"Oda [{son}]: ").strip() or son
        while not oda_kodu(oda):
            oda = input("Oda adı: ").strip()
        self.ayar["ad"] = self.ad
        try:
            self.kimlik.hazirla()
        except Exception as e:
            print(renk(f"Sunucuya bağlanılamadı: {e}", "kirmizi"))
            return
        print()
        self.oda_degistir(oda)
        self.ekran.yaz(renk("Mesajını yaz ve Enter'a bas. Komutlar için: yardim", "gri"))
        while True:
            satir = self.ekran.satir_oku()
            if not satir.strip():
                continue
            if self.komut_isle(satir):
                continue
            if self.engelli:
                self.hata("Bu odaya şu an yazamazsın.")
                continue
            self.arka_planda(satir.strip()[:3000], self.ad, ["c_" + self.kimlik.uid])


if __name__ == "__main__":
    t = Terminal()
    try:
        t.calistir()
    except (KeyboardInterrupt, EOFError):
        pass
    t.calisiyor = False
    print(renk("\nGörüşürüz 👋", "gri"))
    os._exit(0)
