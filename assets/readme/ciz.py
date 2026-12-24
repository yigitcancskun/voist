# Voist README çizimleri. Bütün görseller bu dosyadaki ızgaralardan üretilir.
# Çalıştır: uv run --no-project --with pillow python assets/readme/ciz.py [ad ...]
# Bir mantıksal piksel, dosyada OLCEK x OLCEK piksellik karedir.
import random
import sys
from pathlib import Path

from PIL import Image

OLCEK = 8
EN = 210
KLASOR = Path(__file__).parent
RENK = dict(
    k="#0c0a08", w="#fff2e4", o="#f5814a", r="#a92d0b", y="#ffd98a", b="#4b9bd6", n="#035695",
    N="#002050", M="#013473", g="#939c9e", v="#c5ccd0", a="#9b9281", t="#b67033", T="#c7661b",
    s="#d9a27a", d="#6b4a35", e="#6f8f5a", m="#4a6340", q="#171310", u="#221c17", c="#3a312a",
    z="#2a1d28", x="#a89b8f", h="#141318", R="#e5484d",
)
SAYDAM = 0
SIRA = {".": SAYDAM, **{ad: i + 1 for i, ad in enumerate(RENK)}}
PALET = [255, 0, 255] + [int(v[i:i + 2], 16) for v in RENK.values() for i in (1, 3, 5)]

# ---------------------------------------------------------------- yazı
# Her harf: başladığı satır ve satırları. 0-1 büyük harf işareti, 2-8 gövde, 9-10 kuyruk.
HARF = {
    "a": (4, ".##. ...# .### #..# .###"), "b": (2, "#... #... ###. #..# #..# #..# ###."),
    "c": (4, ".## #.. #.. #.. .##"), "ç": (4, ".## #.. #.. #.. .## .#. #.."),
    "d": (2, "...# ...# .### #..# #..# #..# .###"), "e": (4, ".##. #..# #### #... .###"),
    "f": (2, ".## #.. ### #.. #.. #.. #.."), "g": (4, ".### #..# #..# #..# .### ...# .##."),
    "ğ": (1, "#..# .##. .... .### #..# #..# #..# .### ...# .##."),
    "h": (2, "#... #... ###. #..# #..# #..# #..#"), "ı": (4, "# # # # #"), "i": (2, "# . # # # # #"),
    "j": (2, ".# .. .# .# .# .# .# .# #."), "k": (2, "#... #... #..# #.#. ##.. #.#. #..#"),
    "l": (2, "# # # # # # #"), "m": (4, "####. #.#.# #.#.# #.#.# #.#.#"),
    "n": (4, "###. #..# #..# #..# #..#"), "o": (4, ".##. #..# #..# #..# .##."),
    "ö": (2, "#..# .... .##. #..# #..# #..# .##."), "p": (4, "###. #..# #..# #..# ###. #... #..."),
    "r": (4, "#.# ##. #.. #.. #.."), "s": (4, ".### #... .##. ...# ###."),
    "ş": (4, ".### #... .##. ...# ###. ..#. .#.."), "t": (3, ".#. ### .#. .#. .#. .##"),
    "u": (4, "#..# #..# #..# #..# .###"), "ü": (2, "#..# .... #..# #..# #..# #..# .###"),
    "v": (4, "#...# #...# .#.#. .#.#. ..#.."), "y": (4, "#..# #..# #..# #..# .### ...# .##."),
    "z": (4, "#### ...# .##. #... ####"),
    "A": (2, ".##. #..# #..# #### #..# #..# #..#"), "B": (2, "###. #..# #..# ###. #..# #..# ###."),
    "D": (2, "###. #..# #..# #..# #..# #..# ###."), "F": (2, "#### #... #... ###. #... #... #..."),
    "G": (2, ".### #... #... #.## #..# #..# .###"), "H": (2, "#..# #..# #..# #### #..# #..# #..#"),
    "İ": (0, "# . # # # # # # #"), "I": (2, "# # # # # # #"),
    "K": (2, "#..# #..# #.#. ##.. #.#. #..# #..#"), "L": (2, "#... #... #... #... #... #... ####"),
    "M": (2, "#...# ##.## #.#.# #.#.# #...# #...# #...#"), "N": (2, "#..# ##.# ##.# #.## #.## #..# #..#"),
    "O": (2, ".##. #..# #..# #..# #..# #..# .##."), "P": (2, "###. #..# #..# ###. #... #... #..."),
    "R": (2, "###. #..# #..# ###. #.#. #..# #..#"), "S": (2, ".### #... #... .##. ...# ...# ###."),
    "T": (2, "##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#.."), "Y": (2, "#...# #...# .#.#. ..#.. ..#.. ..#.. ..#.."),
    "0": (2, ".##. #..# #..# #..# #..# #..# .##."), "1": (2, ".# ## .# .# .# .# .#"),
    "4": (2, "#..# #..# #..# #### ...# ...# ...#"), "5": (2, "#### #... ###. ...# ...# #..# .##."),
    ",": (7, ".# .# #."), ".": (8, "#"), "?": (2, "###. ...# ...# .##. .#.. .... .#.."), ":": (5, "# . . #"),
}


def genislik(yazi):
    return sum(3 if h == " " else len(HARF[h][1].split()[0]) + 1 for h in yazi) - 1


# ---------------------------------------------------------------- tuval
class Tuval:
    def __init__(self, en, boy, zemin="."):
        self.en, self.boy = en, boy
        self.p = [[SIRA[zemin]] * en for _ in range(boy)]

    def kopya(self):
        t = Tuval.__new__(Tuval)
        t.en, t.boy, t.p = self.en, self.boy, [s[:] for s in self.p]
        return t

    def nokta(self, x, y, r):
        if 0 <= x < self.en and 0 <= y < self.boy:
            self.p[y][x] = SIRA[r]

    def kutu(self, x, y, en, boy, r):
        for j in range(y, y + boy):
            for i in range(x, x + en):
                self.nokta(i, j, r)

    def cerceve(self, x, y, en, boy, ic, kenar):
        """Köşeleri boş piksel çerçeve."""
        self.kutu(x + 1, y, en - 2, boy, kenar)
        self.kutu(x, y + 1, en, boy - 2, kenar)
        self.kutu(x + 1, y + 1, en - 2, boy - 2, ic)

    def bas(self, x, y, izgara, degis=None):
        for j, satir in enumerate(izgara):
            for i, h in enumerate(satir):
                if h != ".":
                    self.nokta(x + i, y + j, (degis or {}).get(h, h))

    def yaz(self, x, y, yazi, r):
        for h in yazi:
            if h == " ":
                x += 3
                continue
            ust, satirlar = HARF[h]
            satirlar = satirlar.split()
            for j, satir in enumerate(satirlar):
                for i, n in enumerate(satir):
                    if n == "#":
                        self.nokta(x + i, y + ust + j, r)
            x += len(satirlar[0]) + 1

    def orta(self, x, y, en, yazi, r):
        self.yaz(x + (en - genislik(yazi)) // 2, y, yazi, r)

    def balon(self, x, y, satirlar, kuyruk=None, harf=None, en=None, zemin="w", renk="k", kuyruk_yon=1):
        """Konuşma balonu. harf verilirse yalnız o kadar harf yazılır."""
        en = en or max(genislik(s) for s in satirlar) + 10
        boy = 11 * len(satirlar) + 7
        self.kutu(x + 2, y, en - 4, boy, zemin)
        self.kutu(x + 1, y + 1, en - 2, boy - 2, zemin)
        self.kutu(x, y + 2, en, boy - 4, zemin)
        if kuyruk is not None:
            for i in range(4):
                for j in range(4 - i):
                    self.nokta(kuyruk + j * kuyruk_yon, y + boy + i, zemin)
        kalan = 999 if harf is None else harf
        for i, s in enumerate(satirlar):
            self.yaz(x + 5, y + 2 + i * 11, s[:max(0, kalan)], renk)
            kalan -= len(s)

    def kirp(self):
        """Dört köşeyi basamaklı boşaltır; görsel açık ve koyu temada aynı durur."""
        for j, n in enumerate((3, 1, 1)):
            for i in range(n):
                for x, y in ((i, j), (self.en - 1 - i, j), (i, self.boy - 1 - j), (self.en - 1 - i, self.boy - 1 - j)):
                    self.p[y][x] = SAYDAM

    def resim(self, olcek=OLCEK):
        im = Image.new("P", (self.en, self.boy))
        im.putpalette(PALET)
        im.putdata([v for s in self.p for v in s])
        return im.resize((self.en * olcek, self.boy * olcek), Image.NEAREST)


def gif(ad, kareler, ilk=0):
    """kareler: (tuval, milisaniye). Art arda aynı kareler birleşir.
    ilk: döngünün başladığı kare. Hareketi kapatan okur yalnızca bunu görür, boş kare olmasın."""
    kareler = kareler[ilk:] + kareler[:ilk]
    birlesik = []
    for t, ms in kareler:
        t.kirp()
        if birlesik and birlesik[-1][0].p == t.p:
            birlesik[-1][1] += ms
        else:
            birlesik.append([t, ms])
    resimler = [t.resim() for t, _ in birlesik]
    resimler[0].save(KLASOR / ad, save_all=True, append_images=resimler[1:], duration=[ms for _, ms in birlesik],
                     loop=0, transparency=SAYDAM, disposal=1, optimize=False)
    rapor(ad, len(resimler), sum(ms for _, ms in birlesik))


def png(ad, t, kirp=True, olcek=OLCEK):
    if kirp:
        t.kirp()
    t.resim(olcek).save(KLASOR / ad, transparency=SAYDAM, optimize=True)
    rapor(ad)


def rapor(ad, kare=1, ms=0):
    print(f"{ad:18} {(KLASOR / ad).stat().st_size / 1024:7.0f} KB  {kare} kare  {ms / 1000:.1f} sn")


# ---------------------------------------------------------------- parçalar
KISI = """
.....HHHHHH.....
....HHHHHHHH....
...HHHHHHHHHH...
...HHHSSSSSSH...
...HHSSSSSSS....
...HHSSkSSkS....
...HSSSSSSSS....
....SSSSSSSS....
.....SSSSSS.....
......SSSS......
....CCCCCCCC....
...CCCCCCCCCC...
..CCCCCCCCCCCC..
..CCCCCCCCCCCC..
..CC.CCCCCC.CC..
..CC.CCCCCC.CC..
..CC.CCCCCC.CC..
..SS.CCCCCC.SS..
.....CCCCCC.....
.....PPPPPP.....
.....PPPPPP.....
.....PP..PP.....
.....PP..PP.....
.....PP..PP.....
.....PP..PP.....
....kkk..kkk....
""".split()
# Telefonu kulağında tutan kol: gövdenin üstüne basılır.
TELEFON_KOL = """
..gg
..gg
.Sgg
SSgg
SSgg
.CC.
.CC.
.CC.
.CCC
.CCC
..CC
""".split()
MAKAS = """
.ooo...ooo.
oo.oo.oo.oo
oo.oo.oo.oo
.oooo.oooo.
...ooooo...
....vgv....
...vv.vv...
...v...v...
""".split()


def kisi(t, x, y, sac="d", ten="s", giysi="b", pantolon="n", telefon=False, kulaklik=False, boy=26):
    govde = KISI[:boy]
    if telefon:
        govde = [s if j < 14 else ".." + ".." + s[4:] for j, s in enumerate(govde)]
        govde = [s if j < 11 else "...." + s[4:] for j, s in enumerate(govde)]
    t.bas(x, y, govde, dict(H=sac, S=ten, C=giysi, P=pantolon))
    if telefon:
        t.bas(x, y + 3, TELEFON_KOL, dict(S=ten, C=giysi))
    if kulaklik:
        t.kutu(x + 4, y - 1, 8, 1, "w")
        t.nokta(x + 3, y, "w")
        t.nokta(x + 12, y, "w")
        t.kutu(x + 2, y + 1, 1, 3, "w")
        t.kutu(x + 2, y + 4, 2, 4, "o")
        t.nokta(x + 4, y + 8, "w")
        t.kutu(x + 5, y + 8, 2, 1, "y")


def dalga(faz, n, tepe):
    """Belirli bir faz için n çubuk yüksekliği. Rastgele değil, her üretimde aynı."""
    return [max(1, (abs(((i * 7 + faz * 5) * 13) % 23 - 11) * tepe) // 11) for i in range(n)]


def voist(t, x, y, renk="g", faz=0, tepe=0, satir=None):
    """Kulaklık takmış ekran, 38x36. tepe > 0 ise ekranda ses dalgası oynar; satir verilirse yazı satırları."""
    # kulaklık bandı
    t.kutu(x + 9, y, 20, 2, "w")
    t.kutu(x + 6, y + 1, 4, 2, "w")
    t.kutu(x + 28, y + 1, 4, 2, "w")
    t.kutu(x + 4, y + 3, 3, 3, "w")
    t.kutu(x + 31, y + 3, 3, 3, "w")
    t.kutu(x + 3, y + 6, 2, 6, "w")
    t.kutu(x + 33, y + 6, 2, 6, "w")
    # gövde
    t.kutu(x + 7, y + 4, 24, 1, "v")
    t.kutu(x + 6, y + 5, 26, 21, "v")
    t.kutu(x + 6, y + 23, 26, 3, "g")
    t.kutu(x + 7, y + 26, 24, 1, "g")
    t.kutu(x + 8, y + 7, 22, 15, "k")
    t.kutu(x + 9, y + 7, 20, 15, "N")
    t.kutu(x + 8, y + 8, 22, 13, "N")
    t.kutu(x + 26, y + 24, 3, 1, "o" if tepe or satir else "c")
    t.kutu(x + 15, y + 27, 8, 2, "g")
    t.kutu(x + 11, y + 29, 16, 2, "v")
    if satir:
        for i, n in enumerate(satir):
            t.kutu(x + 11, y + 10 + i * 3, n, 1, renk)
    else:
        for i, b in enumerate(dalga(faz, 8, tepe) if tepe else [1] * 8):
            t.kutu(x + 11 + i * 2 + (i > 3), y + 14 - b // 2, 1, b, renk if tepe else "n")
    # kulaklar ve mikrofon
    for kx in (x, x + 32):
        t.kutu(kx + 1, y + 10, 5, 12, "k")
        t.kutu(kx, y + 11, 6, 10, "k")
        t.kutu(kx + 1, y + 11, 4, 10, "o")
    t.kutu(x + 2, y + 13, 1, 5, "y")
    t.kutu(x + 35, y + 13, 1, 5, "y")
    t.kutu(x + 35, y + 22, 1, 3, "w")
    t.kutu(x + 32, y + 25, 4, 1, "w")
    t.kutu(x + 27, y + 25, 5, 2, "y")


BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def gok(t, bantlar, en=None):
    """bantlar: (renk, düz satır sayısı, sonraki renge geçiş satırı)."""
    y = 0
    for i, (r, duz, gecis) in enumerate(bantlar):
        t.kutu(0, y, en or t.en, duz, r)
        y += duz
        if i + 1 == len(bantlar):
            break
        for j in range(gecis):
            for x in range(en or t.en):
                t.nokta(x, y + j, bantlar[i + 1][0] if BAYER[(y + j) % 4][x % 4] < (j + 1) * 16 / (gecis + 1) else r)
        y += gecis
    return y


def sehir(t, taban, tohum, en=210, enaz=7, encok=22, renk="h", isik="ytd", siklik=.2, atla=()):
    """Şehir silueti. Yanan pencerelerin yerini döndürür."""
    rs, pencere, x = random.Random(tohum), [], 0
    while x < en:
        g, b = rs.randint(6, 13), rs.randint(enaz, encok)
        if any(x < s and x + g > l for l, s in atla):
            b = min(b, enaz)
        t.kutu(x, taban - b, g, b, renk)
        if rs.random() < .3:
            t.kutu(x + g // 2, taban - b - 3, 1, 3, renk)
        for j in range(taban - b + 2, taban - 1, 3):
            for i in range(x + 1, x + g - 1, 2):
                if rs.random() < siklik:
                    r = rs.choice(isik)
                    t.nokta(i, j, r)
                    pencere.append((i, j, r))
        x += g + rs.randint(0, 1)
    return pencere


def kopru(t, taban, sol, sag, renk="b"):
    """Boğaz köprüsü: iki ayak, ışıklı kablo ve yol."""
    a, b = sol + 26, sag - 26
    ust = taban - 30
    for x in range(sol, sag):
        t.nokta(x, taban - 9, "T")
        t.nokta(x, taban - 8, "r")
        if a <= x <= b:
            o = (x - (a + b) / 2) / ((b - a) / 2)
            y = ust + 1 + round(18 * (1 - o * o))
        elif x < a:
            y = ust + 1 + round((a - x) * 20 / 26)
        else:
            y = ust + 1 + round((x - b) * 20 / 26)
        if y < taban - 9:
            t.nokta(x, y, "y" if x % 4 == 0 else "T")
            if x % 4 == 0:
                for j in range(y + 2, taban - 9, 2):
                    t.nokta(x, j, "d")
    for x in (a, b):
        t.kutu(x - 2, ust, 2, 32, renk)
        t.kutu(x + 1, ust, 2, 32, "n")
        for j in (2, 10, 18):
            t.kutu(x, ust + j, 1, 2, renk)


BASLIK = dict(
    V="##......## ##......## ##......## ##......## ##......## .##....##. .##....##. ..##..##.. ..##..##.. ...####... ...####... ....##....",
    O="..######.. .########. ##......## ##......## ##......## ##......## ##......## ##......## ##......## ##......## .########. ..######..",
    I="#### #### .##. .##. .##. .##. .##. .##. .##. .##. #### ####",
    S="..######.. .########. ##......## ##........ ##........ .#######.. ..#######. ........## ........## ##......## .########. ..######..",
    T="########## ########## ....##.... ....##.... ....##.... ....##.... ....##.... ....##.... ....##.... ....##.... ....##.... ....##....",
)


def baslik(t, y):
    """VOIST yazısı; O harfi kulaklık takar."""
    ad, k = "VOIST", 2
    en = sum(len(BASLIK[h].split()[0]) * k + 6 for h in ad)
    bas = (t.en - en) // 2
    for kayma, renk in ((2, "k"), (0, "w")):
        x = bas
        for h in ad:
            satirlar = BASLIK[h].split()
            for j, s in enumerate(satirlar):
                for i, n in enumerate(s):
                    if n == "#":
                        t.kutu(x + i * k + (1 if kayma else 0), y + j * k + kayma, k, k, renk)
            if h == "O":
                ox = x
            x += len(satirlar[0]) * k + (9 if h in "VO" else 6)
    for kx in (ox - 3, ox + 17):
        t.kutu(kx, y + 7, 6, 12, "k")
        t.kutu(kx + 1, y + 8, 4, 10, "o")
        t.kutu(kx + 2, y + 10, 1, 5, "y")
    t.kutu(ox + 19, y + 19, 1, 4, "k")
    return ox


# ---------------------------------------------------------------- sahneler
def cagri():
    B = 124
    t = Tuval(EN, B)
    gok(t, [("N", 13, 4), ("n", 13, 4), ("g", 10, 4), ("a", 8, 4), ("t", 9, 4), ("T", 10, 3), ("r", 30, 0)])
    sehir(t, 100, 5, enaz=8, encok=20, renk="z", siklik=.05, isik="d")
    pencere = sehir(t, 104, 11, enaz=5, encok=15, atla=((60, 150),))
    t.kutu(0, 104, EN, 12, "M")
    rs = random.Random(3)
    for _ in range(46):
        t.kutu(rs.randrange(EN), rs.randint(105, 114), rs.randint(2, 6), 1, rs.choice("nnT"))
    kopru(t, 108, 50, 160)
    # iki çatı
    for x, en in ((0, 56), (154, 56)):
        t.kutu(x, 109, en, B - 109, "k")
        t.kutu(x, 107, en, 2, "c")
        for i in range(x + 4, x + en - 4, 7):
            for j in (113, 118):
                t.kutu(i, j, 3, 2, "y" if (i * j) % 5 < 2 else "u")
    t.kutu(56, 116, 98, 8, "k")
    baslik(t, 6)
    t.kutu(159, 104, 46, 3, "d")
    t.kutu(161, 104, 2, 4, "d")
    t.kutu(201, 104, 2, 4, "d")
    kisi(t, 20, 81, telefon=True)
    # hat: iki direk ve sarkan tel
    for x in (50, 158):
        t.kutu(x, 88, 1, 20, "k")
        t.kutu(x - 2, 90, 5, 1, "k")
    tel = [(x, 89 + round(9 * (1 - ((x - 104) / 54) ** 2))) for x in range(51, 158)]
    for x, y in tel:
        t.nokta(x, y, "k")

    def sahne(i, musteri=None, ajan=None, renk="y", tepe=0, isaret=None, cal=False, kes=None):
        k = t.kopya()
        for n, (x, y, r) in enumerate(pencere):
            if (n * 7 + i // 4) % 19 == 0:
                k.nokta(x, y, "h")
        voist(k, 163 + (i % 2 if cal else 0), 73, renk, faz=i, tepe=tepe)
        if cal and i % 2 == 0:
            for dx, dy in ((-4, 4), (-6, 9), (40, 4), (42, 9)):
                k.kutu(163 + dx, 73 + dy, 2, 2, "y")
        if isaret:
            yon, bas = isaret
            for n in range(0, 60, 12):
                p = bas - n
                if 0 <= p < len(tel):
                    x, y = tel[p if yon > 0 else len(tel) - 1 - p]
                    k.kutu(x - 1, y - 1, 3, 3, renk)
        if musteri is not None:
            k.balon(5, 45, ["Kartımı kaybettim,", "ne yapmalıyım?"], kuyruk=26, harf=musteri)
        if ajan is not None:
            k.balon(94, 37, ["Talebinizi aldım.", "Hemen kontrol ediyorum."], kuyruk=182, harf=ajan, zemin="y", kuyruk_yon=-1)
        return k

    kareler, i = [], 0

    def ekle(ms, **k):
        nonlocal i
        kareler.append((sahne(i, **k), ms))
        i += 1

    for _ in range(8):
        ekle(110, cal=True)
    ekle(500)
    for n in range(3, 33, 3):
        ekle(110, musteri=n, renk="o", tepe=9 if n > 9 else 0, isaret=(1, n * 5))
    for n in range(5):
        ekle(120, musteri=99, renk="o", tepe=9, isaret=(1, 165 + n * 15))
    ekle(1300, musteri=99)
    for n in range(3, 42, 3):
        ekle(110, ajan=n, renk="y", tepe=11, isaret=(-1, n * 4))
    for n in range(6):
        ekle(130, ajan=99, renk="y", tepe=11 if n < 4 else 5, isaret=(-1, 168 + n * 15))
    ekle(1800, ajan=99)
    ekle(700)
    gif("cagri.gif", kareler)


def pencere(t, x, y, en, boy, saat):
    """Duvarda İstanbul'u gören pencere. Sayfa aşağı indikçe saat ilerler: 0 gün batımı, 1 alacakaranlık, 2 gece."""
    ic = Tuval(en, boy)
    a = boy // 4
    bant = (
        [("a", a - 2, 3), ("t", a - 2, 3), ("T", a - 2, 3), ("r", boy, 0)],
        [("N", a, 3), ("n", a - 1, 3), ("t", a - 3, 3), ("r", boy, 0)],
        [("k", a - 2, 5), ("N", a + 4, 4), ("n", boy, 0)],
    )[saat]
    gok(ic, bant)
    if saat == 2:
        rs = random.Random(en)
        for _ in range(en * boy // 110):
            ic.nokta(rs.randrange(en), rs.randrange(boy // 2), rs.choice("wy"))
    sehir(ic, boy, 30 + saat, en=en, enaz=boy // 5, encok=boy // 2, renk="z", siklik=0)
    sehir(ic, boy, 7 + saat, en=en, enaz=4, encok=boy // 3, siklik=.1 + saat * .06, isik="yt")
    t.kutu(x - 3, y - 3, en + 6, boy + 6, "d")
    t.kutu(x - 1, y - 1, en + 2, boy + 2, "k")
    for j in range(boy):
        for i in range(en):
            if ic.p[j][i]:
                t.p[y + j][x + i] = ic.p[j][i]
    t.kutu(x + en // 2 - 1, y, 2, boy, "d")
    t.kutu(x - 5, y + boy + 3, en + 10, 2, "t")


def oda(boy, taban, saat=None, yer=None):
    """Duvarı, süpürgeliği ve ahşap zemini olan oda."""
    t = Tuval(EN, boy, "z")
    for x in range(10, EN, 14):
        t.kutu(x, 0, 1, taban, "h")
    if yer:
        pencere(t, *yer, saat)
    t.kutu(0, taban - 3, EN, 3, "h")
    t.kutu(0, taban, EN, boy - taban, "u")
    for j in range(taban, boy, 5):
        t.kutu(0, j, EN, 1, "c")
        for x in range((j * 7) % 31, EN, 31):
            t.kutu(x, j, 1, 5, "c")
    return t


def dinle():
    B = 84
    t = oda(B, 66, 0, (158, 10, 42, 36))
    bant_y, sag = 34, 112
    t.kutu(6, 14, sag - 6, 41, "k")
    for x in range(8, sag, 6):
        t.kutu(x, 16, 3, 2, "c")
        t.kutu(x, 51, 3, 2, "c")
    # makine
    t.cerceve(sag, 9, 30, 54, "g", "v")
    t.kutu(sag + 3, 16, 24, 14, "N")
    t.kutu(sag, 24, 3, 21, "k")
    t.kutu(sag + 27, 38, 3, 9, "k")
    t.kutu(sag + 4, 51, 8, 2, "u")
    t.kutu(sag + 4, 55, 8, 2, "u")
    t.kutu(sag + 2, 63, 4, 4, "c")
    t.kutu(sag + 24, 63, 4, 4, "c")
    # makinenin kulaklığı
    t.kutu(sag + 3, 5, 24, 2, "w")
    t.kutu(sag - 1, 7, 5, 2, "w")
    t.kutu(sag + 26, 7, 5, 2, "w")
    for kx in (sag - 5, sag + 29):
        t.kutu(kx, 9, 6, 13, "k")
        t.kutu(kx + 1, 10, 4, 11, "o")
        t.kutu(kx + 2, 12, 1, 6, "y")

    konusma = [4, 9, 15, 21, 13, 19, 25, 17, 9, 14, 23, 27, 19, 11, 17, 21, 12, 7]
    akis = [1] * 3 + konusma + [1] * 40

    def sahne(i, bas, sessiz=0, kesik=False, yutma=0):
        """bas: konuşmanın ilk çubuğunun bandın üstündeki yeri (sağdan sola sayılır)."""
        k = t.kopya()
        for n, b in enumerate(akis):
            x = bas - n * 4
            ses = b > 1
            if kesik and ses:
                x += yutma
            if 7 <= x <= sag - 3:
                if ses and kesik and yutma >= 80:
                    continue
                k.kutu(x, bant_y - b // 2, 2, b, "o" if ses else "x")
        dinliyor = not kesik and any(b > 1 and 7 <= bas - n * 4 <= sag - 3 for n, b in enumerate(akis))
        k.kutu(sag + 21, 51, 5, 5, "o" if dinliyor and not sessiz else "u")
        if dinliyor and not sessiz:
            k.nokta(sag + 22, 52, "y")
        for n, b in enumerate(dalga(i, 9, 9) if dinliyor and not sessiz else [1] * 9):
            k.kutu(sag + 6 + n * 2, 23 - b // 2, 1, b, "o" if dinliyor and not sessiz else "n")
        if sessiz or kesik:
            # sessizlik sayacı: 1,1 saniyede dolar
            k.cerceve(40, 57, 40, 6, "k", "x")
            k.kutu(41, 58, round(38 * min(sessiz, 11) / 11) if not kesik else 38, 4, "y")
            k.yaz(84, 53, "1,1 sn", "y" if sessiz >= 11 or kesik else "x")
        if sessiz >= 11 or (kesik and yutma < 40):
            kx = bas - 20 * 4 - 6
            for y in range(16, 52, 3):
                k.kutu(kx + 3, y, 1, 2, "w")
            k.bas(kx - 2, 6, MAKAS)
        return k

    def kagitli(k, en):
        x = sag + 30
        k.kutu(x, 24, en, 38, "w")
        for y in range(24, 62, 4):
            k.kutu(x + en - 1, y, 1, 2, "q")
        for n, s in enumerate(("Kartımı", "kaybettim,", "ne yapmalıyım?")):
            m = 0
            while m < len(s) and genislik(s[:m + 1]) + 2 <= en - 2:
                m += 1
            k.yaz(x + 2, 25 + n * 11, s[:m], "k")
        return k

    kareler, i = [], 0
    for adim in range(0, 26):
        kareler.append((sahne(i, 8 + adim * 4), 90))
        i += 1
    bas = 8 + 25 * 4
    for s in range(1, 12):
        kareler.append((sahne(i, bas, sessiz=s), 100))
        i += 1
    kareler.append((sahne(i, bas, sessiz=11), 500))
    for y in range(8, 105, 12):
        kareler.append((sahne(i, bas, kesik=True, yutma=y), 80))
        i += 1
    for en in range(5, 63, 6):
        kareler.append((kagitli(sahne(i, bas, kesik=True, yutma=104), en), 90))
    kareler.append((kagitli(sahne(i, bas, kesik=True, yutma=104), 64), 2400))
    kareler.append((sahne(0, 0), 500))
    gif("dinle.gif", kareler, ilk=24)


def ray(t, noktalar, renk="g"):
    for (x1, y1), (x2, y2) in zip(noktalar, noktalar[1:]):
        n = max(abs(x2 - x1), abs(y2 - y1))
        for i in range(n + 1):
            x, y = x1 + (x2 - x1) * i // n, y1 + (y2 - y1) * i // n
            if x % 5 == 0:
                t.kutu(x, y - 1, 2, 6, "d")
        for i in range(n + 1):
            x, y = x1 + (x2 - x1) * i // n, y1 + (y2 - y1) * i // n
            t.nokta(x, y, renk)
            t.nokta(x, y + 3, renk)


def karar():
    B = 122
    t = Tuval(EN, B, "N")
    gok(t, [("k", 6, 6), ("N", 26, 6), ("n", 14, 4), ("t", 4, 3), ("r", 20, 0)])
    sehir(t, 74, 13, enaz=8, encok=24, renk="z", siklik=0)
    sehir(t, 76, 8, enaz=4, encok=15, siklik=.12)
    t.kutu(0, 74, EN, B - 74, "q")
    rs = random.Random(2)
    for _ in range(90):
        t.kutu(rs.randrange(EN), rs.randrange(82, B), rs.randint(1, 3), 1, rs.choice("ucm"))
    yol, sag = 78, 134
    ust, alt = [(sag, yol), (sag + 20, 47), (EN, 47)], [(sag, yol), (sag + 20, 109), (EN, 109)]
    # peronlar
    t.kutu(150, 40, EN - 150, 11, "h")
    t.kutu(150, 39, EN - 150, 2, "a")
    t.kutu(158, 101, EN - 158, 12, "h")
    kapilar = [("Politika", 24), ("Kalite", 67), ("Belirsizlik", 108)]
    for ad, x in kapilar:
        t.kutu(x - 1, 27, 2, yol - 28, "k")
        t.kutu(x - 3, yol - 2, 6, 2, "k")
        en = genislik(ad) + 8
        t.cerceve(x - en // 2, 2, en, 13, "h", "c")
        t.orta(x - en // 2, 3, en, ad, "w")
    for yol_ in ([(0, yol), (sag, yol)], ust, alt):
        ray(t, yol_)
    voist(t, 170, 8)

    def tabela(x, y, ad):
        en = genislik(ad) + 8
        t.cerceve(x, y, en, 13, "h", "y")
        t.yaz(x + 4, y + 1, ad, "y")

    tabela(143, 3, "Ajan")
    tabela(146, 68, "İnsan")
    kisi(t, 185, 74, sac="k", ten="t", giysi="e", kulaklik=True, boy=17)
    t.kutu(178, 91, 30, 3, "t")
    t.kutu(180, 94, 2, 8, "d")
    t.kutu(204, 94, 2, 8, "d")
    t.kutu(178, 101, 30, 2, "a")

    def vagon(k, x, y, satirlar):
        en = max(genislik(s) for s in satirlar) + 8
        k.kutu(x + 1, y - 27, en - 2, 24, "w")
        k.kutu(x, y - 26, en, 22, "w")
        for n, s in enumerate(satirlar):
            k.yaz(x + 4, y - 26 + n * 10, s, "k")
        k.kutu(x + 1, y - 4, en - 2, 3, "o")
        k.kutu(x + 1, y - 2, en - 2, 1, "r")
        for tx in (x + 5, x + en - 10):
            k.kutu(tx, y - 2, 5, 5, "k")
            k.kutu(tx + 1, y - 1, 3, 3, "g")
            k.nokta(tx + 2, y, "k")

    def sahne(on, y, satirlar, yanan=None, makas="ust", i=0, varan=None):
        """on: vagonun ön ucu. Geçtiği lamba yeşil, riski yakalayan lamba kırmızı yanar."""
        k = t.kopya()
        for n, (ad, kx) in enumerate(kapilar):
            k.kutu(kx - 5, 16, 10, 12, "k")
            k.kutu(kx - 6, 17, 12, 10, "k")
            renk = "R" if yanan == n else "e" if satirlar and on >= kx + 12 else "c"
            k.kutu(kx - 3, 18, 6, 8, renk)
            k.kutu(kx - 4, 19, 8, 6, renk)
            if renk != "c":
                k.kutu(kx - 2, 19, 2, 2, "y")
        yon = -1 if makas == "ust" else 1
        for n in range(12):
            for d in (0, 3):
                k.kutu(sag + n, yol + d + yon * n * 31 // 20, 2, 1, "y")
        if satirlar:
            vagon(k, on - max(genislik(s) for s in satirlar) - 8, y, satirlar)
        if varan == "ajan":
            voist(k, 170, 8, "o", faz=i, tepe=11)
        if varan == "insan":
            for dx, dy in ((-3, 0), (-4, 5), (17, 0), (18, 5)):
                k.kutu(185 + dx, 74 + dy, 2, 2, "y")
        return k

    kareler, i = [], 0

    def tur(satirlar, dal, kapi, durak):
        """durak: vagonun ön ucunun perona vardığı yer."""
        nonlocal i
        yanan, p = None, 6
        while p <= durak:
            yuk = max(0, min(31, (p - sag) * 31 // 20))
            y = yol + (-yuk if dal == "ust" else yuk)
            if kapi is not None and yanan is None and p >= kapilar[kapi][1] + 12:
                yanan = kapi
                kareler.append((sahne(p, y, satirlar, yanan), 500))
                kareler.append((sahne(p, y, satirlar, yanan, dal), 800))
            kareler.append((sahne(p, y, satirlar, yanan, dal if yanan is not None else "ust", i), 80))
            p += 5
            i += 1
        p -= 5
        for n in range(9):
            varan = "ajan" if dal == "ust" else "insan" if n % 2 == 0 else None
            kareler.append((sahne(p, y, satirlar, yanan, dal, i, varan), 170))
            i += 1
        kareler.append((sahne(0, 0, None), 450))

    tur(["Kartımı", "kaybettim"], "ust", None, 166)
    tur(["SMS kodumu", "söyleyeyim mi?"], "alt", 0, 176)
    gif("karar.gif", kareler, ilk=16)


def not_kagidi(t, x, y, r="w"):
    t.kutu(x, y, 13, 15, r)
    t.nokta(x + 12, y, "x")
    for j, n in enumerate((8, 9, 6, 8)):
        t.kutu(x + 2, y + 3 + j * 3, n, 1, "t" if r == "w" else "k")


def cevap():
    B = 88
    t = oda(B, 72, 1, (160, 12, 40, 38))
    # raf
    t.kutu(10, 14, 56, 60, "d")
    t.kutu(13, 17, 50, 24, "k")
    t.kutu(13, 45, 50, 26, "k")
    t.kutu(10, 41, 56, 2, "t")
    t.orta(10, 1, 56, "bilgi tabanı", "y")
    # masa
    t.kutu(96, 58, 64, 3, "t")
    t.kutu(96, 61, 64, 2, "d")
    t.kutu(100, 63, 3, 15, "d")
    t.kutu(153, 63, 3, 15, "d")
    yerler = [(20, 25), (42, 25), (20, 55), (42, 55)]
    hedef = (118, 38)

    def sahne(i, ucan=None, alinan=0, satir=None, konus=0, tepe=0, ses=0):
        k = t.kopya()
        for n, (x, y) in enumerate(yerler):
            if n >= alinan:
                not_kagidi(k, x, y)
        voist(k, 109, 27, "y" if konus or satir else "o", faz=i, tepe=tepe, satir=satir)
        if ucan is not None:
            for n in range(4):
                a = ucan - n * 3
                if n < alinan and 0 <= a <= 8:
                    (x, y) = yerler[n]
                    xx = x + (hedef[0] - x) * a // 8
                    yy = y + (hedef[1] - y) * a // 8 - (a * (8 - a))
                    not_kagidi(k, xx, max(3, yy))
        if konus:
            for n in range(5):
                if (i - n) % 6 < 4:
                    r = 9 + n * 8
                    for aci in range(-r, r + 1):
                        dy = aci * 7 // 10
                        dx = int((r * r - dy * dy) ** .5 + .3)
                        k.kutu(143 + dx, 43 + dy, 2, 1, "y")
        return k

    kareler = []
    for i in range(4):
        kareler.append((sahne(i, tepe=9), 130))
    kareler.append((sahne(0), 300))
    for u in range(0, 19):
        kareler.append((sahne(u, ucan=u, alinan=min(4, u // 3 + 1)), 80))
    tam = [15, 12, 16, 9]
    for u in range(1, 14):
        kalan, satir = u * 4, []
        for n in tam:
            satir.append(max(0, min(n, kalan)))
            kalan -= n
        kareler.append((sahne(u, alinan=4, satir=satir), 90))
    kareler.append((sahne(0, alinan=4, satir=tam), 500))
    for i in range(16):
        kareler.append((sahne(i, alinan=4, konus=1, tepe=11), 130))
    kareler.append((sahne(0), 900))
    gif("cevap.gif", kareler)


def disket(t, x, y, ad, r):
    t.kutu(x, y, 30, 30, r)
    t.nokta(x + 29, y, "q")
    t.kutu(x + 7, y, 16, 9, "v")
    t.kutu(x + 17, y + 2, 3, 5, "k")
    t.kutu(x + 4, y + 13, 22, 15, "w")
    t.orta(x + 4, y + 14, 22, ad, "k")


BUST = """
.......HHHHHHHHH........
.....HHHHHHHHHHHHH......
....HHHHHHHHHHHHHHH.....
...HHHHHHHHHHHHHHHHH....
...HHHHSSSSSSSSSHHHH....
...HHHSSSSSSSSSSSHHH....
...HHSSSSSSSSSSSSSHH....
...HHSkkkkSSSkkkkSHH....
...HHSkvvkkkkkvvkSHH....
...HHSkkkkSSSkkkkSHH....
...HHSSSSSSSSSSSSSHH....
...HHSSSSSSSSSSSSSHH....
...HHHSSSSSSSSSSSHHH....
...HHHHSSSSSSSSSHHHH....
...HHHHHSSSSSSSHHHHH....
...HHH.HHSSSSSHH.HHH....
.......CCSSSSSCC........
.....CCCCCSSSCCCCC......
...CCCCCCCCCCCCCCCCC....
..CCCCCCCCCCCCCCCCCCC...
.CCCCCCCCCCCCCCCCCCCCC..
.CCCCCCCCCCCCCCCCCCCCC..
CCCCCCCCCCCCCCCCCCCCCCC.
CCCCCCCCCCCCCCCCCCCCCCC.
""".split()


def inceleme():
    B = 98
    t = oda(B, 98, 2, (92, 9, 56, 24))
    masa = 76
    # lamba
    t.kutu(10, masa - 2, 14, 2, "g")
    t.kutu(16, 36, 2, masa - 38, "g")
    t.kutu(16, 34, 18, 2, "g")
    t.kutu(28, 36, 14, 3, "o")
    t.kutu(26, 39, 18, 4, "o")
    t.kutu(28, 43, 14, 2, "y")
    # duvar rafı ve disketler
    t.kutu(160, 39, 46, 2, "t")
    t.kutu(160, 41, 46, 1, "d")
    disket(t, 168, 9, "SFT", "n")
    disket(t, 168, masa - 30, "DPO", "r")
    t.bas(60, masa - 24, BUST, dict(H="d", S="s", C="m"))
    t.kutu(0, masa, EN, 3, "t")
    t.kutu(0, masa + 3, EN, B - masa, "d")
    t.kutu(0, masa + 3, EN, 1, "u")
    for x in (52, 156):
        t.kutu(x, masa + 4, 1, B - masa, "u")
    t.kutu(99, masa + 9, 10, 2, "y")
    kart_x, kart_y = 86, masa - 29

    def kart(k, x, y, onay=False):
        k.kutu(x, y, 62, 29, "w")
        k.kutu(x, y + 28, 62, 1, "x")
        k.kutu(x + 4, y + 4, 5, 5, "b")
        k.kutu(x + 12, y + 4, 26, 2, "x")
        k.kutu(x + 12, y + 7, 18, 2, "x")
        k.kutu(x + 4, y + 13, 5, 5, "o")
        k.kutu(x + 12, y + 13, 16, 2, "x")
        k.kutu(x + 12, y + 16, 13, 2, "x")
        k.kutu(x + 4, y + 22, 18, 2, "a")
        if onay:
            k.cerceve(x + 29, y + 11, 30, 14, "w", "m")
            k.yaz(x + 33, y + 11, "ONAY", "m")

    def kucuk(k, x, y):
        k.kutu(x, y, 14, 9, "w")
        k.kutu(x + 2, y + 2, 7, 2, "b")
        k.kutu(x + 5, y + 5, 7, 2, "o")

    def damga_bas(k, y):
        """Kol omuzdan damgaya uzanır. y damganın alt kenarı."""
        x = kart_x + 37
        x0, y0, x1, y1 = 76, masa - 7, x, y - 17
        for n in range(33):
            k.kutu(x0 + (x1 - x0) * n // 32, y0 + (y1 - y0) * n // 32, 6, 6, "m")
        k.kutu(x + 3, y - 13, 8, 9, "t")
        k.kutu(x + 1, y - 18, 12, 8, "s")
        k.kutu(x + 1, y - 15, 12, 1, "t")
        k.kutu(x - 6, y - 4, 26, 4, "e")

    def sahne(kartx=None, onay=False, damga=None, n=5, ucan=(), parla=False):
        k = t.kopya()
        if parla:
            for y in (9, masa - 30):
                k.kutu(166, y - 2, 34, 32, "y")
            disket(k, 168, 9, "SFT", "n")
            disket(k, 168, masa - 30, "DPO", "r")
        for j in range(n):
            k.kutu(28 + j % 2, masa - 3 - j * 3, 23, 3, "w" if j % 2 else "v")
        if kartx is not None:
            kart(k, kartx, kart_y, onay)
        if damga is not None:
            damga_bas(k, damga)
        for x, y in ucan:
            kucuk(k, x, y)
        return k

    kareler = [(sahne(), 500)]
    for x in range(34, kart_x, 13):
        kareler.append((sahne(kartx=x, n=4), 80))
    kareler.append((sahne(kartx=kart_x, n=4), 1200))
    alt = kart_y + 24
    for y in (alt - 30, alt - 20, alt - 8, alt):
        kareler.append((sahne(kartx=kart_x, n=4, damga=y), 90))
    kareler.append((sahne(kartx=kart_x, n=4, onay=True, damga=alt), 250))
    for y in (alt - 14, alt - 26):
        kareler.append((sahne(kartx=kart_x, n=4, onay=True, damga=y), 90))
    kareler.append((sahne(kartx=kart_x, n=4, onay=True), 1200))
    for a in range(7):
        ucan = [(116 + 60 * a // 6, 54 + (h - 54) * a // 6) for h in (13, 50)]
        kareler.append((sahne(n=4, ucan=ucan), 90))
    for p in (True, False, True, False):
        kareler.append((sahne(n=4, parla=p), 180))
    kareler.append((sahne(n=4), 900))
    gif("inceleme.gif", kareler)


def kordon():
    """Kıvırcık telefon kordonu. Zemini saydam, iki temada da görünür."""
    t = Tuval(EN, 12)
    bas, son, adim = 14, EN - 20, 7
    for x in range(bas, son, adim):
        for y in range(8):
            t.kutu(x + 3 + y * 4 // 7, 2 + y, 2, 1, "r")
    for x in range(bas, son, adim):
        for y in range(8):
            t.kutu(x + 3 - y * 4 // 7, 2 + y, 3, 1, "o")
        t.nokta(x + 4, 3, "y")
        t.nokta(x + 3, 4, "y")
    t.kutu(0, 6, bas, 2, "o")
    t.kutu(son + 5, 6, EN - son - 5, 2, "o")
    png("kordon.png", t, kirp=False)


def kapanis():
    B = 72
    t = Tuval(EN, B, "N")
    gok(t, [("k", 8, 8), ("N", 26, 6), ("n", 24, 0)])
    rs = random.Random(9)
    for _ in range(26):
        t.nokta(rs.randrange(4, EN - 4), rs.randrange(3, 32), rs.choice("wgy"))
    for y in range(13):
        for x in range(13):
            if (x - 6) ** 2 + (y - 6) ** 2 <= 40:
                t.nokta(76 + x, 7 + y, "w" if (x - 2) ** 2 + (y - 4) ** 2 > 34 else "N" if y > 5 else "k")
    sehir(t, 60, 21, enaz=6, encok=20, renk="z", siklik=0)
    sehir(t, 62, 4, enaz=4, encok=14, siklik=.12)
    t.kutu(0, 60, EN, 2, "t")
    t.kutu(0, 62, EN, 10, "d")
    # ahizesi yerinde telefon
    x, y = 86, 34
    t.kutu(x + 6, y + 9, 26, 6, "r")
    t.kutu(x + 3, y + 15, 32, 5, "r")
    t.kutu(x, y + 20, 38, 6, "r")
    t.kutu(x + 12, y + 10, 14, 13, "w")
    t.kutu(x + 14, y + 12, 10, 9, "k")
    for j in range(3):
        for i in range(3):
            t.kutu(x + 15 + i * 3, y + 13 + j * 3, 2, 1, "y")
    t.kutu(x + 1, y, 36, 4, "o")
    t.kutu(x - 1, y + 1, 9, 8, "o")
    t.kutu(x + 30, y + 1, 9, 8, "o")
    t.kutu(x + 8, y + 5, 3, 4, "r")
    t.kutu(x + 27, y + 5, 3, 4, "r")
    t.kutu(x + 3, y + 1, 32, 1, "y")
    voist(t, 24, 29)
    t.orta(134, 17, 70, "Görüşme bitti.", "y")
    png("kapanis.png", t)


SIMGE = dict(
    ses="""
......gggg......
.....gwwwwg.....
.....gwgwgg.....
.....ggwgwg.....
.....gwgwgg.....
..o..ggwgwg..o..
..o..gwwwwg..o..
..oo..gggg..oo..
...oo......oo...
....oooooooo....
.......oo.......
.......oo.......
.....oooooo.....""",
    dil="""
..wwwwwwwwwwww..
.wwwwwwwwwwwwww.
.wwttttttttttww.
.wwwwwwwwwwwwww.
.wwtttttttwwwww.
.wwwwwwwwwwwwww.
.wwttttoowwwwww.
.wwwwwwwwwwwwww.
..wwwwwwwwwwww..
...www..........
...ww...........
...w............""",
    bilgi="""
.tttttttttttttt.
.tkkkkkkkkkkkkt.
.tkwwkyykbbkkkt.
.tkwwkyykbbkwwt.
.tkwwkyykbbkwwt.
.tkwwkyykbbkwwt.
.tttttttttttttt.
.tkkkkkkkkkkkkt.
.tkookwwwkkeekt.
.tkookwwwkkeekt.
.tkookwwwkkeekt.
.tkookwwwkkeekt.
.tttttttttttttt.
.dd..........dd.""",
    hat="""
...oooooooooo...
..oooooooooooo..
.oooyyyyyyyyooo.
.ooo........ooo.
.ooo.rrrrrr.ooo.
.....rrrrrr.....
....rrwwwwrr....
...rrwwkkwwrr...
...rrwkwwkwrr...
..rrrwwkkwwrrr..
..rrrrwwwwrrrr..
..rrrrrrrrrrrr..""",
    panel="""
gggggggggggggggg
gogyeggggggggggg
gggggggggggggggg
gkkkkkkkkkkkkkkg
gkkkokkkkkkkkkkg
gkokokokwwwwwkkg
gkokokokkkkkkkkg
gkokokokwwwkkkkg
gkkkokkkkkkkkkkg
gkkkkkkkeeekrrkg
gkkkkkkkkkkkkkkg
gggggggggggggggg""",
    veri="""
....bbbbbbbb....
..bbvvvvvvvvbb..
..bvvvvvvvvvvb..
..bbvvvvvvvvbb..
..nbbbbbbbbbbn..
..nnnnnnnnnnyn..
..bnnnnnnnnnnb..
..nbbbbbbbbbbn..
..nnnnnnnnnnyn..
..bnnnnnnnnnnb..
..nbbbbbbbbbbn..
..nnnnnnnnnnyn..
...nnnnnnnnnn...
.....nnnnnn.....""",
)


def simgeler():
    for ad, izgara in SIMGE.items():
        satirlar = izgara.split()
        t = Tuval(22, 22)
        t.cerceve(0, 0, 22, 22, "u", "c")
        t.bas(3, (22 - len(satirlar)) // 2, satirlar)
        png(f"simge-{ad}.png", t, kirp=False)


HEPSI = dict(cagri=cagri, dinle=dinle, karar=karar, cevap=cevap, inceleme=inceleme, kordon=kordon, kapanis=kapanis, simgeler=simgeler)
if __name__ == "__main__":
    for ad in sys.argv[1:] or HEPSI:
        HEPSI[ad]()
