"""Small local desktop interface and browser-based before/after preview."""
import base64
import html
import io
import tempfile
import threading
import webbrowser
import xml.etree.ElementTree as ET
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps

from .convert import RASTER_FORMATS, convert_cad, convert_image


def preview_html(source, svg_bytes, cad_preview=None, notices=()):
    """Build a self-contained HTML preview without embedding executable SVG markup."""
    svg_data = base64.b64encode(svg_bytes).decode("ascii")
    name = html.escape(source.name)
    if source.suffix.lower() in RASTER_FORMATS:
        with Image.open(source) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((1600, 1600))
            stream = io.BytesIO()
            image.save(stream, format="PNG")
        original = base64.b64encode(stream.getvalue()).decode("ascii")
        before = f'<img alt="Original" src="data:image/png;base64,{original}">'
    elif cad_preview is not None:
        original = base64.b64encode(cad_preview.encode("utf-8")).decode("ascii")
        before = f'<img alt="CAD-Zeichnung" src="data:image/svg+xml;base64,{original}">'
    else:
        raise ValueError("CAD preview was not generated")
    root = ET.fromstring(svg_bytes)
    def dimension(key):
        value = root.get(key, "")
        if not value:
            return "?"
        return value + " px" if value[-1].isdigit() else html.escape(value)

    messages = list(sorted(notices))
    if cad_preview is None and not any(p.get("d", "").strip() for p in root.iter("{http://www.w3.org/2000/svg}path")):
        messages.append("Die Ausgabe enthält keine Konturen. Prüfe Schwellenwert und Mindestfläche.")
    hints = "".join(f"<p>{html.escape(msg)}</p>" for msg in messages)
    return f'''<!doctype html>
<html lang="de"><head><meta charset="utf-8"><title>Vorschau – {name}</title>
<style>body{{font:16px sans-serif;background:#f1f3f5;margin:2rem;color:#222}}
.panels{{display:flex;flex-wrap:wrap;gap:1rem}} section{{flex:1 1 400px;background:white;padding:1rem;border-radius:8px;min-width:0}}
.view{{height:55vh;overflow:auto;background:white;scrollbar-gutter:stable}}
.canvas{{width:100%;height:100%}} img{{width:100%;height:100%;object-fit:contain;display:block}}
</style></head><body><h1>Vorschau: {name}</h1>
<p>SVG-Größe: {dimension("width")} × {dimension("height")}</p>{hints}
<label>Gemeinsamer Zoom <input type="range" id="zoom" min="100" max="800" step="25" value="100"></label> <output id="level">100 %</output>
<div class="panels"><section><h2>Original{(' (CAD-Darstellung)' if cad_preview is not None else '')}</h2>
<div class="view"><div class="canvas">{before}</div></div></section><section><h2>SVG</h2>
<div class="view"><div class="canvas"><img alt="SVG-Ergebnis" src="data:image/svg+xml;base64,{svg_data}"></div></div></section></div>
<script>
const views = [...document.querySelectorAll('.view')];
const zoom = document.querySelector('#zoom');
zoom.oninput = () => {{
  const first = views[0];
  const centerX = (first.scrollLeft + first.clientWidth / 2) / first.scrollWidth;
  const centerY = (first.scrollTop + first.clientHeight / 2) / first.scrollHeight;
  for (const view of views) {{
    view.firstElementChild.style.width = view.firstElementChild.style.height = zoom.value + '%';
    view.scrollTo(centerX * view.scrollWidth - view.clientWidth / 2, centerY * view.scrollHeight - view.clientHeight / 2);
  }}
  document.querySelector('#level').value = zoom.value + ' %';
}};
views.forEach((view, i) => view.onscroll = () => {{
  const other = views[1-i];
  other.scrollTo(view.scrollLeft, view.scrollTop);
}});
</script></body></html>'''


class SvgDrawerApp:
    def __init__(self, root):
        self.root = root
        root.title("SvgDrawer")
        root.resizable(True, False)
        self.temp = tempfile.TemporaryDirectory(prefix="svgdrawer_preview_")
        self.source = tk.StringVar()
        self.output = tk.StringVar()
        self.threshold = tk.StringVar(value="128")
        self.min_area = tk.StringVar(value="1")
        self.smooth = tk.StringVar(value="0")
        self.width = tk.StringVar()
        self.curves = tk.BooleanVar(value=True)
        self.render_dimensions = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Datei auswählen, dann Vorschau oder SVG speichern.")
        frame = ttk.Frame(root, padding=16)
        frame.grid(sticky="nsew")
        root.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        self.file_row(frame, 0, "Eingabedatei", self.source, self.choose_source)
        self.file_row(frame, 1, "SVG-Datei", self.output, self.choose_output)
        for row, (label, variable) in enumerate((("Schwellenwert (0–255)", self.threshold),
                                                  ("Kleinste Fläche (Pixel)", self.min_area),
                                                  ("Weichzeichnung (Pixel)", self.smooth),
                                                  ("Breite in mm (optional)", self.width)), start=2):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ttk.Entry(frame, textvariable=variable, width=15).grid(row=row, column=1, sticky="w", pady=4)
        ttk.Checkbutton(frame, text="Geglättete Kurven", variable=self.curves).grid(row=6, column=1, sticky="w", pady=4)
        buttons = ttk.Frame(frame)
        dimensions = ttk.Checkbutton(frame, text="Bemaßungen rendern", variable=self.render_dimensions)
        dimensions.grid(row=7, column=1, sticky="w", pady=4)
        def update_dimensions_state(*_):
            is_cad = Path(self.source.get()).suffix.lower() in {".dwg", ".dxf"}
            dimensions.state(["!disabled"] if is_cad else ["disabled"])
        self.source.trace_add("write", update_dimensions_state)
        update_dimensions_state()
        buttons.grid(row=8, column=0, columnspan=3, sticky="e", pady=(12, 4))
        self.preview_button = ttk.Button(buttons, text="Vorschau", command=lambda: self.start(True))
        self.preview_button.pack(side="left", padx=4)
        self.save_button = ttk.Button(buttons, text="SVG speichern", command=lambda: self.start(False))
        self.save_button.pack(side="left", padx=4)
        ttk.Label(frame, textvariable=self.status, wraplength=600).grid(row=9, column=0, columnspan=3, sticky="w", pady=(8, 0))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.busy = False

    def file_row(self, frame, row, label, variable, command):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Entry(frame, textvariable=variable, width=54).grid(row=row, column=1, sticky="ew", pady=4)
        ttk.Button(frame, text="Durchsuchen …", command=command).grid(row=row, column=2, padx=(8, 0), pady=4)

    def choose_source(self):
        name = filedialog.askopenfilename(filetypes=[("Unterstützte Dateien", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp *.dxf *.dwg"), ("Alle Dateien", "*.*")])
        if name:
            self.source.set(name)
            self.output.set(str(Path(name).with_suffix(".svg")))

    def choose_output(self):
        name = filedialog.asksaveasfilename(defaultextension=".svg", filetypes=[("SVG", "*.svg")])
        if name:
            self.output.set(name)

    def start(self, preview):
        try:
            if not self.source.get().strip():
                raise ValueError("Bitte eine Eingabedatei auswählen.")
            source = Path(self.source.get())
            if not preview and not self.output.get().strip():
                raise ValueError("Bitte eine SVG-Datei auswählen.")
            target = Path(self.temp.name) / "preview.svg" if preview else Path(self.output.get())
            threshold, area = int(self.threshold.get()), int(self.min_area.get())
            smooth = float(self.smooth.get().replace(",", "."))
            width = float(self.width.get().replace(",", ".")) if self.width.get().strip() else None
        except ValueError as exc:
            messagebox.showerror("Ungültige Eingabe", str(exc), parent=self.root)
            return
        overwrite = preview
        if not preview and target.exists():
            overwrite = messagebox.askyesno("Datei ersetzen?", f"{target.name} existiert bereits. Ersetzen?", parent=self.root)
            if not overwrite:
                return
        self.busy = True
        self.preview_button.state(["disabled"])
        self.save_button.state(["disabled"])
        self.status.set("Wird verarbeitet …")
        curves = self.curves.get()
        render_dimensions = self.render_dimensions.get()

        def worker():
            try:
                convert_image(source, target, threshold=threshold, force=overwrite, width_mm=width,
                              min_area=area, smooth=smooth, curves=curves, render_dimensions=render_dimensions)
                if preview:
                    page = Path(self.temp.name) / "preview.html"
                    notices = set()
                    cad_preview = convert_cad(source, preview=True, notices=notices) if source.suffix.lower() in {".dxf", ".dwg"} else None
                    page.write_text(preview_html(source, target.read_bytes(), cad_preview, notices), encoding="utf-8")
                    if not webbrowser.open(page.as_uri()):
                        raise OSError("Vorschau konnte nicht im Browser geöffnet werden.")
                self.root.after(0, lambda: self.done(None, preview, target))
            except Exception as exc:
                error = str(exc)
                self.root.after(0, lambda: self.done(error, preview, target))

        threading.Thread(target=worker, daemon=True).start()

    def done(self, error, preview, target):
        self.busy = False
        self.preview_button.state(["!disabled"])
        self.save_button.state(["!disabled"])
        if error:
            self.status.set("Verarbeitung fehlgeschlagen.")
            messagebox.showerror("Fehler", error, parent=self.root)
        else:
            self.status.set("Vorschau im Browser geöffnet." if preview else f"Gespeichert: {target}")

    def close(self):
        if self.busy:
            messagebox.showinfo("Bitte warten", "Die Verarbeitung läuft noch.", parent=self.root)
            return
        self.temp.cleanup()
        self.root.destroy()


def launch():
    root = tk.Tk()
    root.minsize(720, 340)
    SvgDrawerApp(root)
    root.mainloop()
    return 0
