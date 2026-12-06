# SvgDrawer

Eine lokale Kommandozeilen-Anwendung, die PNG, JPG, BMP, TIFF, WebP, DXF und DWG in SVG umwandelt.

## Installation

Python 3.10 oder neuer wird benötigt. Im Projektordner:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e .
```

Für die Installation werden die Python-Pakete Pillow, ezdxf und VTracer benötigt. Für DWG ist zusätzlich der [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) erforderlich. Das Programm erkennt ihn im lokalen Ordner `.oda`, über die ezdxf-Konfiguration oder über den expliziten Parameter `--oda`. Weitere Hinweise stehen in der [ezdxf-Dokumentation](https://ezdxf.readthedocs.io/en/stable/addons/odafc.html).

## Verwendung

### Grafische Oberfläche

```powershell
.\.venv\Scripts\python -m svgdrawer gui
```

In der Oberfläche eine Datei auswählen und die Einstellungen festlegen. **Vorschau** öffnet Original und SVG im Browser, ohne eine SVG-Datei am gewählten Ziel zu speichern. Bei CAD-Dateien zeigt die Originalseite eine farbige Darstellung des Modellbereichs. Sie wird mit demselben CAD-Renderer wie die SVG-Ausgabe erzeugt und ersetzt keine Prüfung in einem CAD-Programm. Mit **SVG speichern** wird das Ergebnis geschrieben; vor dem Überschreiben fragt das Programm nach. Die Vorschau verwendet temporäre Dateien, die beim Schließen der Oberfläche entfernt werden.

### Kommandozeile

```powershell
.\.venv\Scripts\svgdrawer convert logo.png --output logo.svg
.\.venv\Scripts\svgdrawer convert bild.jpg -o bild.svg --threshold 150
.\.venv\Scripts\svgdrawer convert logo.png -o logo.svg --width 100mm --min-area 5 --smooth 0.8
.\.venv\Scripts\svgdrawer convert logo.png -o logo.svg --curves
.\.venv\Scripts\svgdrawer convert zeichnung.dxf -o zeichnung.svg
.\.venv\Scripts\svgdrawer convert zeichnung.dwg -o zeichnung.svg --height 50mm
.\.venv\Scripts\svgdrawer convert zeichnung.dwg -o zeichnung.svg --oda 'C:\Pfad\ODAFileConverter.exe'
.\.venv\Scripts\svgdrawer convert logo.png -o logo.svg --force
.\.venv\Scripts\svgdrawer batch .\vorlagen -o .\svg-ausgabe --curves
.\.venv\Scripts\svgdrawer convert --help
```

Helle und transparente Bereiche werden weiß behandelt; dunklere Pixel werden als schwarze, gefüllte SVG-Pfade ausgegeben. `--threshold` bestimmt den Grenzwert von 0 bis 255; Standard ist 128. Vorhandene Dateien werden nur mit `--force` überschrieben.

`batch` verarbeitet unterstützte Dateien direkt im angegebenen Ordner und erstellt den Ausgabeordner bei Bedarf. Unterordner werden nicht durchsucht. Gleichnamige Eingabedateien mit verschiedenen Endungen werden abgelehnt, da sie denselben SVG-Namen ergeben würden. Einzelne fehlerhafte Dateien werden gemeldet; die übrigen werden weiterverarbeitet. Bei mindestens einem Fehler ist der Rückgabecode ungleich null. Mehrseitige TIFF-Dateien und animierte Bilder werden nicht unterstützt.

`--min-area` entfernt zusammenhängende dunkle Bereiche, die kleiner als die angegebene Pixelzahl sind. `--smooth` zeichnet das Bild vor der Vektorisierung mit dem angegebenen Radius in Pixeln weich; dabei können kleine Details verschwinden. Mit `--curves` erzeugt VTracer geschlossene Bézierkurven statt pixelgenauer Umrisse. Die Kurven sind eine Annäherung an das Bild und können kleine Details oder Maße verändern. Ohne `--curves` folgen Konturen den Pixelkanten. Für Fotos und direkte Laser-Schnittpfade ist das Ergebnis daher nur eingeschränkt geeignet.

Mit `--width` oder `--height` lässt sich die Ausgabegröße in Millimetern festlegen; das Seitenverhältnis bleibt erhalten. Ohne Größenangabe werden Bilder in Pixeln ausgegeben und bei DXF/DWG die angegebenen CAD-Einheiten verwendet. Fehlen CAD-Einheiten, nimmt das Programm Millimeter an und gibt eine Warnung aus.

DXF/DWG werden aus dem Modellbereich gerendert, in Schwarz auf transparentem Hintergrund. Nicht unterstützte Elemente werden, soweit vom Renderer erkannt, gemeldet. Die Darstellung komplexer CAD-Elemente hängt von ezdxf und dem Konverter ab und sollte überprüft werden. DWG wird über eine temporäre DXF-Datei verarbeitet; diese wird automatisch aufgeräumt.

## Tests

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -v
```

## Windows-EXE erstellen

Im Projektordner PowerShell öffnen und ausführen:

```powershell
.\build_windows.ps1
```

Das Skript erstellt bei Bedarf `.venv`, installiert die fehlenden Python-Abhängigkeiten und PyInstaller, baut die Anwendung und führt einen Selbsttest aus. Die Installation benötigt beim ersten Mal Internetzugang. Python 3.10 oder neuer muss installiert sein. Das Ergebnis liegt unter `dist\SvgDrawer\SvgDrawer.exe`. Zum Weitergeben oder Verschieben muss der gesamte Ordner `dist\SvgDrawer` zusammenbleiben. Wenn `.oda` im Projekt vorhanden ist, wird der Konverter für die lokale DWG-Unterstützung mitkopiert. Beim Weitergeben die Lizenzbedingungen der enthaltenen Komponenten beachten.

Im Projektordner kann die Anwendung auch per Doppelklick auf `SvgDrawer-starten.cmd` gestartet werden. Dateien in `build` oder `.build` sind Zwischenprodukte und nicht zum Starten geeignet.
