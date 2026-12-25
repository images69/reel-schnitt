#!/usr/bin/env python3
"""reel-schnitt: Pausen raus, doppelte Takes raus, Untertitel rein, einfache Grafik-Karten.

  python schnitt.py text  VIDEO                 -> schreibt VIDEO.text.json und zeigt alle Sätze mit Nummer
  python schnitt.py bauen VIDEO plan.json       -> schneidet und speichert VIDEO_fertig.mp4

plan.json:
{
  "behalten": [1, 2, 5, 6],              Nummern der Sätze, in dieser Reihenfolge
  "betonen": ["gratis", "Claude"],       Wörter, die eine Farbbox bekommen
  "farbe": "#2f5bff",
  "ersetzen": {"Cloud": "Claude"},       falsch verstandene Wörter in den Untertiteln
  "karten": [
    {"satz": 2, "titel": "Was du brauchst", "punkte": ["Handy", "Claude"]},
    {"satz": 5, "titel": "So viel kürzer", "zahl": 22, "einheit": "Sekunden"}
  ]
}
Alles läuft auf deinem Rechner. Das Original wird nie verändert.
"""
import json
import os
import subprocess
import sys

FPS = 30
PAUSE = 0.35            # längere Pausen werden geschnitten
VOR, NACH = 0.06, 0.10  # Luft vor und nach jedem Stück


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def groesse(video):
    """Breite und Höhe so, wie man das Video sieht (Handyvideos sind oft gedreht gespeichert)."""
    from PIL import Image
    import io
    r = subprocess.run([ffmpeg(), "-v", "error", "-i", video, "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"],
                       capture_output=True)
    if not r.stdout:
        sys.exit("Das Video lässt sich nicht lesen: " + r.stderr.decode(errors="ignore")[-300:])
    return Image.open(io.BytesIO(r.stdout)).size


def text(video, modell="small"):
    import wave
    import numpy as np
    from faster_whisper import WhisperModel
    wav = video + ".tmp.wav"
    subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000",
                    "-af", "aresample=async=1:first_pts=0", wav], check=True)
    print("Ich höre mir das Video an, das kann ein paar Minuten dauern ...", flush=True)
    with wave.open(wav) as w:
        ton = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    teile, info = WhisperModel(modell, device="cpu", compute_type="int8").transcribe(
        ton, word_timestamps=True, vad_filter=True, condition_on_previous_text=False)
    woerter = [[round(w.start, 3), round(w.end, 3), w.word.strip()] for t in teile for w in t.words if w.word.strip()]
    os.remove(wav)
    saetze, akt = [], []
    for w in woerter:
        if akt and (w[0] - akt[-1][1] > 0.7 or akt[-1][2][-1] in ".!?"):
            saetze.append(akt)
            akt = []
        akt.append(w)
    if akt:
        saetze.append(akt)
    json.dump({"sprache": info.language, "saetze": saetze}, open(video + ".text.json", "w", encoding="utf-8"), ensure_ascii=False)
    for i, s in enumerate(saetze, 1):
        print(f"{i:3d}  {int(s[0][0] // 60)}:{s[0][0] % 60:04.1f}  {' '.join(w[2] for w in s)}")
    print(f"\n{len(saetze)} Sätze, gespeichert in {video}.text.json")


def schrift(px):
    from PIL import ImageFont
    for p in ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "C:/Windows/Fonts/segoeuib.ttf",
              "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(p):
            f = ImageFont.truetype(p, px)
            if p.endswith("SFNS.ttf"):
                try:
                    f.set_variation_by_name("Bold")
                except Exception:
                    pass
            return f
    return ImageFont.load_default(px)


def weich(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def lautstaerke(ton):
    """Pegel in 20-ms-Schritten und die Grenze zwischen Stimme und Stille."""
    import numpy as np
    n = len(ton) // 320
    pegel = 20 * np.log10(np.sqrt((ton[:n * 320].reshape(-1, 320) ** 2).mean(1)) + 1e-6)
    return pegel, (np.percentile(pegel, 10) + np.percentile(pegel, 90)) / 2 - 3


def kanten_finder(video, grenzen):
    """Zieht jeden Schnitt bis in die nächste leise Stelle, damit kein Wort angeschnitten wird."""
    import numpy as np
    r = subprocess.run([ffmpeg(), "-v", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000",
                        "-af", "aresample=async=1:first_pts=0,highpass=f=90", "-f", "s16le", "-"], capture_output=True).stdout
    ton = np.frombuffer(r, np.int16).astype(np.float32) / 32768
    pegel, grenze = lautstaerke(ton)
    n = len(pegel)
    starts, enden = [g[0] for g in grenzen], [g[1] for g in grenzen]

    def finde(a, e):
        i, j = int(a / 0.02), int(e / 0.02)
        frueh = max([x for x in enden if x <= a - 0.001], default=0.0)      # nie ins Nachbarwort hinein
        spaet = min([x for x in starts if x >= e + 0.001], default=n * 0.02)
        k = 0
        while i > 0 and k < 15 and pegel[min(i, n - 1)] > grenze and (i - 1) * 0.02 > frueh:
            i, k = i - 1, k + 1
        k = 0
        while j < n - 1 and k < 20 and pegel[j] > grenze and (j + 1) * 0.02 < spaet:
            j, k = j + 1, k + 1
        return max(0.0, frueh, min(a, i * 0.02) - VOR), min(spaet, max(e, j * 0.02) + NACH)
    return finde


def nackt(w):
    return w.lower().strip(".,!?:;\"'„“»«")


def bauen(video, plan_datei):
    from PIL import Image, ImageDraw, ImageFilter
    plan = json.load(open(plan_datei, encoding="utf-8"))
    saetze = json.load(open(video + ".text.json", encoding="utf-8"))["saetze"]
    b0, h0 = groesse(video)
    hoch = h0 >= b0
    B, H = (1080, 1920) if hoch else (1920, 1080)
    farbe = tuple(int(plan.get("farbe", "#2f5bff").lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    ersetzen = {nackt(k): v for k, v in plan.get("ersetzen", {}).items()}
    betonen = {nackt(w) for w in plan.get("betonen", [])}
    behalten = plan.get("behalten") or list(range(1, len(saetze) + 1))

    kanten = kanten_finder(video, [(w[0], w[1]) for s in saetze for w in s])
    # 1. Stücke: Sätze an Pausen teilen, neue Zeiten berechnen
    stuecke, woerter, start_satz, t = [], [], {}, 0.0
    for nr in behalten:
        if not 1 <= nr <= len(saetze):
            sys.exit(f"Satz {nr} gibt es nicht, es sind {len(saetze)} Sätze.")
        gruppen, akt = [], []
        for w in saetze[nr - 1]:
            if akt and w[0] - akt[-1][1] > PAUSE:
                gruppen.append(akt)
                akt = []
            akt.append(w)
        gruppen.append(akt)
        start_satz.setdefault(nr, t)
        for g in gruppen:
            a, e = kanten(g[0][0], g[-1][1])
            d = round((e - a) * FPS) / FPS
            stuecke.append((a, d))
            for w in g:
                wort = w[2]
                if nackt(wort) in ersetzen:
                    neu = ersetzen[nackt(wort)]
                    if not neu:             # leer = Wort nicht anzeigen
                        continue
                    wort = neu + wort[len(wort.rstrip(".,!?")):]
                woerter.append([t + w[0] - a, t + w[1] - a, wort])
            t += d
    dauer = t

    # 2. Untertitel: 1 bis 3 Wörter
    gruppen, akt = [], []
    for w in woerter:
        if akt and (len(akt) >= 3 or len(" ".join(x[2] for x in akt) + w[2]) > 16 or akt[-1][2][-1] in ".,!?" or w[0] - akt[-1][1] > 0.4):
            gruppen.append(akt)
            akt = []
        akt.append(w)
    if akt:
        gruppen.append(akt)

    px = int(B * (0.068 if hoch else 0.036))
    f, f_titel, f_punkt, f_zahl = schrift(px), schrift(int(px * 0.9)), schrift(int(px * 0.68)), schrift(int(px * 2.2))
    y_text = int(H * (0.68 if hoch else 0.80))

    def bild_text(g):
        im = Image.new("RGBA", (B, int(px * 2)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        ws = [x[2].rstrip(".,") for x in g]
        luecke = int(px * 0.26)
        breiten = [d.textlength(w, font=f) for w in ws]
        x = (B - sum(breiten) - luecke * (len(ws) - 1)) / 2
        schatten = Image.new("L", im.size, 0)
        sd, xx = ImageDraw.Draw(schatten), x
        for w, br in zip(ws, breiten):
            sd.text((xx, px * 0.35), w, font=f, fill=255)
            xx += br + luecke
        im.paste((0, 0, 0, 255), (0, 0), schatten.filter(ImageFilter.GaussianBlur(px * 0.14)).point(lambda v: min(255, int(v * 1.5))))
        d = ImageDraw.Draw(im)
        for w, br in zip(ws, breiten):
            if nackt(w) in betonen:
                d.rounded_rectangle((x - px * 0.16, px * 0.24, x + br + px * 0.16, px * 1.5), px * 0.2, fill=farbe + (255,))
            d.text((x, px * 0.35), w, font=f, fill=(255, 255, 255, 255))
            x += br + luecke
        return im

    texte = []
    for i, g in enumerate(gruppen):
        ende = gruppen[i + 1][0][0] if i + 1 < len(gruppen) else dauer
        texte.append((g[0][0] - 0.05, min(ende - 0.05, g[-1][1] + 0.5), bild_text(g)))

    karten = []
    for k in plan.get("karten", []):
        if k["satz"] not in start_satz:
            sys.exit(f"Karte bei Satz {k['satz']}: dieser Satz ist nicht in 'behalten'.")
        a = start_satz[k["satz"]]
        spaeter = [s for s in start_satz.values() if s > a]
        karten.append((a, min(spaeter) if spaeter else dauer, k))

    def bild_karte(k, lt):
        kb = int(B * (0.86 if hoch else 0.42))
        punkte = k.get("punkte", [])[:4]
        kh = int(px * 2.0 + (px * 2.9 if "zahl" in k else 0) + px * 1.15 * len(punkte))
        im = Image.new("RGBA", (kb, kh), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, kb - 1, kh - 1), px * 0.4, fill=(18, 19, 24, 242))
        d.text((px * 0.6, px * 0.5), k.get("titel", ""), font=f_titel, fill=(255, 255, 255, 255))
        y = px * 1.75
        if "zahl" in k:
            z = f"{round(k['zahl'] * weich(lt / 0.8)):,}".replace(",", ".")
            d.text((px * 0.6, y - px * 0.2), z, font=f_zahl, fill=farbe + (255,))
            d.text((px * 0.9 + d.textlength(z, font=f_zahl), y + px * 1.25), k.get("einheit", ""), font=f_punkt, fill=(200, 203, 212, 255))
            y += px * 2.7
        for i, p in enumerate(punkte):
            al = int(255 * weich((lt - 0.25 - i * 0.3) / 0.25))
            r = px * 0.17
            misch = lambda c: tuple(round(g + (v - g) * al / 255) for v, g in zip(c, (18, 19, 24))) + (242,)
            d.ellipse((px * 0.6, y + px * 0.27 - r / 2, px * 0.6 + 2 * r, y + px * 0.27 + 1.5 * r), fill=misch(farbe))
            d.text((px * 1.2, y), p, font=f_punkt, fill=misch((255, 255, 255)))
            y += px * 1.15
        return im

    # 3. Rendern: Stücke aneinander, Grafik als eigene Ebene darüber
    ausgabe = os.path.splitext(video)[0] + "_fertig.mp4"
    teile = []
    ein = []
    for i, (a, d) in enumerate(stuecke):
        # 3 s früher einsteigen und dann genau trimmen: direkt an der Sprungstelle fehlt bei manchen Kameras Ton
        vl = min(a, 3.0)
        ein += ["-ss", f"{a - vl:.3f}", "-t", f"{d + vl + 0.3:.3f}", "-i", video]
        teile.append(f"[{i}:v:0]trim=start={vl:.4f},setpts=PTS-STARTPTS,fps={FPS},scale={B}:{H}:force_original_aspect_ratio=increase,crop={B}:{H},setsar=1,trim=duration={d:.4f},setpts=PTS-STARTPTS[v{i}]")
        teile.append(f"[{i}:a:0]aresample=48000:async=1:first_pts=0,apad,atrim=start={vl:.4f}:duration={d:.4f},asetpts=PTS-STARTPTS,afade=t=in:d=0.012,afade=t=out:st={max(0, d - 0.02):.4f}:d=0.02[a{i}]")
    n = len(stuecke)
    teile.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]")
    teile.append(f"[v][{n}:v]overlay=0:0:eof_action=pass,format=yuv420p[vo]")
    teile.append("[a]highpass=f=80,acompressor=threshold=-20dB:ratio=3:attack=5:release=120,loudnorm=I=-14:TP=-1.5:LRA=8,aresample=48000[ao]")
    p = subprocess.Popen([ffmpeg(), "-y", "-v", "error", *ein, "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{B}x{H}", "-r", str(FPS), "-i", "-",
                          "-filter_complex", ";".join(teile), "-map", "[vo]", "-map", "[ao]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                          "-c:a", "aac", "-b:a", "192k", "-t", f"{dauer:.3f}", "-movflags", "+faststart", ausgabe], stdin=subprocess.PIPE)
    leer = bytes(B * H * 4)
    letzter, daten = None, leer
    for i in range(round(dauer * FPS)):
        z = i / FPS
        tx = next((j for j, x in enumerate(texte) if x[0] <= z < x[1]), None)
        ka = next((x for x in karten if x[0] <= z < x[1]), None)
        bewegt = ka is not None and z - ka[0] < 0.4 + 0.3 * len(ka[2].get("punkte", [])) + (0.9 if "zahl" in ka[2] else 0)
        schluessel = (tx, id(ka) if ka else None, i if bewegt else -1)
        if schluessel != letzter:
            letzter = schluessel
            if tx is None and ka is None:
                daten = leer
            else:
                bild = Image.new("RGBA", (B, H), (0, 0, 0, 0))
                if ka:
                    lt = z - ka[0]
                    k = bild_karte(ka[2], lt)
                    y = int(H * (0.13 if hoch else 0.08) + (1 - weich(lt / 0.3)) * px)
                    bild.alpha_composite(k, (int((B - k.width) / 2) if hoch else int(B * 0.04), y))
                if tx is not None:
                    bild.alpha_composite(texte[tx][2], (0, y_text))
                daten = bild.tobytes()
        try:
            p.stdin.write(daten)
        except BrokenPipeError:
            break
    p.stdin.close()
    if p.wait():
        sys.exit("Beim Rendern ist etwas schiefgegangen, siehe Meldung oben.")
    orig = saetze[-1][-1][1]
    print(f"Fertig: {ausgabe}\nLänge {dauer:.1f} s (Aufnahme bis zum letzten Wort: {orig:.1f} s), {n} Stücke, {len(texte)} Untertitel, {len(karten)} Karten")


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("text", "bauen"):
        sys.exit(__doc__)
    if not os.path.exists(sys.argv[2]):
        sys.exit("Datei nicht gefunden: " + sys.argv[2])
    if sys.argv[1] == "text":
        text(sys.argv[2], *(sys.argv[3:4]))
    else:
        bauen(sys.argv[2], sys.argv[3])
