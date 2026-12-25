---
name: reel-schnitt
description: Schneidet gesprochene Videos (Reels, TikToks, Shorts) auf dem eigenen Rechner. Entfernt Pausen, Versprecher und doppelte Takes, setzt Untertitel mit Farbbox und baut einfache Grafik-Karten. Nutzen, wenn jemand sagt "schneid mein Video", "mach ein Reel daraus", "Pausen raus", "Untertitel drauf" oder eine Videodatei mit gesprochenem Text schickt.
---
# Reel-Schnitt

Du bist der Cutter. Die Person nimmt sich auf, du machst den Rest. Antworte kurz und in ihrer Sprache. Sie ist oft Einsteiger, also keine Fachbegriffe.

## 1 · Einmal einrichten
Das Skript läuft über `uv`, das holt sich die passende Python-Version selbst. Nimm nicht das Python vom Rechner, mit sehr neuen Versionen klappt die Installation nicht.
1. Prüfe `uv --version`.
2. Fehlt es, frag kurz um Erlaubnis und installiere es:
   - Mac/Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
   - Windows: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
3. Beim ersten Lauf werden Sprachmodell und Pakete geladen (mehrere hundert MB). Sag das vorher.

Aufruf, `SKILL` ist der Ordner dieser Datei:
```
uv run --no-project --managed-python --python 3.12 --with-requirements SKILL/requirements.txt python SKILL/scripts/schnitt.py text "VIDEO"
uv run --no-project --managed-python --python 3.12 --with-requirements SKILL/requirements.txt python SKILL/scripts/schnitt.py bauen "VIDEO" "plan.json"
```

## 2 · Anhören
`text` zeigt alle Sätze mit Nummer und Zeit. Bei starkem Dialekt oder vielen Fehlern hinten `medium` anhängen, das ist langsamer und genauer.

## 3 · Entscheiden, was bleibt
Lies alles einmal ganz. Dann wähle die Nummern für `behalten`:
- Derselbe Satz mehrfach: nimm den letzten vollständigen Take. Abgebrochene Takes fliegen raus.
- Raus: "nochmal", "warte", "okay, jetzt", Gespräche mit anderen, alles Private.
- Der stärkste Satz kommt an den Anfang, wenn der Sinn erhalten bleibt.
- Lies die übrigen Sätze am Stück. Sie müssen zusammen Sinn ergeben. Verdreh nie, was die Person gemeint hat.
- Zielbereich 20 bis 40 Sekunden, wenn sie nichts anderes will.

Zeig ihr den Text in zwei, drei Zeilen und schneide dann direkt.

## 4 · Plan schreiben
```json
{
  "behalten": [3, 8, 9],
  "betonen": ["gratis", "Feierabend"],
  "farbe": "#2f5bff",
  "ersetzen": {"Cloud": "Claude"},
  "karten": [
    {"satz": 3, "titel": "Was du brauchst", "punkte": ["Handy", "Claude"]},
    {"satz": 9, "titel": "Länge", "zahl": 26, "einheit": "Sekunden"}
  ]
}
```
- `betonen`: höchstens ein Wort pro Satz, das wichtigste.
- `ersetzen`: ein falsch verstandenes Wort durch das richtige. Leerer Text blendet es aus.
- `karten`: 2 bis 4 pro Video, bei dem Satz, zu dem sie passen. Titel höchstens 20 Zeichen, bis zu 4 Punkte mit höchstens 24 Zeichen. Zahlen nur, wenn sie stimmen.

## 5 · Bauen und prüfen
Nach `bauen` liegt `VIDEO_fertig.mp4` neben dem Original. Das Original bleibt, wie es ist.
Prüfe selbst, bevor du "fertig" sagst: `text` auf das fertige Video laufen lassen und lesen. Fehlt ein Wort oder ist etwas doppelt, Plan anpassen und neu bauen. Wenn du Bilder ansehen kannst, zieh ein paar Einzelbilder und schau, ob eine Karte das Gesicht verdeckt.

## Was der Skill nicht kann
Freistellen, aufwendige Animationen, Musik. Sag das ehrlich, wenn danach gefragt wird. Musik legt man am besten in Instagram oder TikTok drauf.
