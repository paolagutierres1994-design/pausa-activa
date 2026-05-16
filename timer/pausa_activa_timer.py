"""
Pausa Activa Timer v2 — Windows Desktop App
────────────────────────────────────────────
Instalar deps:  pip install customtkinter pystray pillow
Generar .exe:   pyinstaller --onefile --windowed --name PausaActiva pausa_activa_timer.py
"""

import customtkinter as ctk
import threading
import time
import sys
import winsound          # stdlib de Windows — sin instalación extra
import random
import json
import os
from PIL import Image, ImageDraw
import pystray
from pystray import MenuItem as item


# ─── Frases por defecto ───────────────────────────────────────────────────────
DEFAULT_PHRASES = {
    "phrases_break": [
        "Levántate, estira los brazos y respira profundo 🌬️",
        "Tus ojos te lo agradecen: mira algo lejano 20 segundos 👀",
        "Camina aunque sea hasta la ventana 🚶",
        "¿Ya tomaste agua hoy? Hidratación primero 💧",
        "Haz 5 círculos lentos con los hombros 🔄",
        "Inclínate hacia adelante y toca el piso (o intenta) 😄",
        "Sonríe. Sin razón. Solo hazlo 😊",
    ],
    "phrases_long": [
        "¡Pausa larga! Sal a caminar 5 minutos si puedes 🌿",
        "Es hora de moverse de verdad: saltos, sentadillas, lo que quieras 💪",
        "Cierra los ojos y respira 10 veces. Tú mandas 🧘",
        "Estira espalda baja: inclínate 30 segundos hacia adelante 🙆",
        "Llama a alguien que quieras o mándale un mensaje 💬",
    ],
    "phrases_work": [
        "¡Vamos! El enfoque es tu superpoder 🔥",
        "Un paso a la vez. Tú puedes ⚡",
        "De vuelta al trabajo — ¡ánimo! 🎯",
        "Descansado y listo. A por ello 💡",
    ],
}

CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".pausa_activa_config.json")


def load_config() -> dict:
    defaults = {
        "work_minutes": 50,
        "break_minutes": 5,
        "long_break_minutes": 15,
        "cycles_before_long": 4,
        "sound_enabled": True,
        **DEFAULT_PHRASES,
    }
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            defaults.update(json.load(f))
    except Exception:
        pass
    return defaults


def save_config(cfg: dict):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ─── Sonidos (winsound — sin archivos externos, funciona en cualquier Windows) ─
def _play(notes):
    for freq, dur in notes:
        winsound.Beep(freq, dur)
        time.sleep(0.03)


def play_break_sound():
    _play([(523, 120), (659, 140), (784, 220), (659, 120), (523, 320)])


def play_work_sound():
    _play([(784, 100), (659, 100), (523, 220)])


def play_tick_sound():
    winsound.Beep(880, 70)


def sound_async(fn):
    threading.Thread(target=fn, daemon=True).start()


# ─── Ventana emergente de pausa ───────────────────────────────────────────────
class BreakPopup(ctk.CTkToplevel):
    PHASE_CFG = {
        "break":      ("☕  PAUSA CORTA", "#0077b6"),
        "long_break": ("🌿  PAUSA LARGA", "#2d6a4f"),
        "work":       ("▸  ¡A TRABAJAR!", "#7b2d8b"),
    }

    def __init__(self, master, phase: str, phrase: str, duration_sec: int):
        super().__init__(master)
        label, accent = self.PHASE_CFG.get(phase, self.PHASE_CFG["break"])

        self.title("Pausa Activa")
        self.geometry("500x360")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.configure(fg_color="#0d0d0d")

        # Centrar
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"500x360+{(sw-500)//2}+{(sh-360)//2}")

        # Banda de color superior
        ctk.CTkFrame(self, height=6, fg_color=accent, corner_radius=0).pack(fill="x")

        ctk.CTkLabel(self, text=label,
                     font=("Segoe UI", 21, "bold"),
                     text_color=accent).pack(pady=(26, 8))

        ctk.CTkLabel(self, text=phrase,
                     font=("Segoe UI", 14),
                     text_color="#bbbbbb",
                     wraplength=450, justify="center").pack(padx=28)

        self._secs_var = ctk.StringVar(value=self._fmt(duration_sec))
        ctk.CTkLabel(self, textvariable=self._secs_var,
                     font=("Courier New", 52, "bold"),
                     text_color=accent).pack(pady=(20, 4))

        ctk.CTkButton(self, text="Cerrar", width=160, height=36,
                      font=("Segoe UI", 12),
                      fg_color="#1e1e1e", hover_color="#2e2e2e",
                      command=self._close).pack(pady=(12, 0))

        self._alive = True
        self._remaining = duration_sec
        threading.Thread(target=self._countdown, daemon=True).start()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _fmt(self, s):
        return f"{s // 60:02d}:{s % 60:02d}"

    def _countdown(self):
        while self._alive and self._remaining > 0:
            time.sleep(1)
            self._remaining -= 1
            try:
                self._secs_var.set(self._fmt(self._remaining))
            except Exception:
                break
        if self._alive and self._remaining <= 0:
            try:
                self.after(0, self._close)
            except Exception:
                pass

    def _close(self):
        self._alive = False
        try:
            self.destroy()
        except Exception:
            pass


# ─── Editor de frases ─────────────────────────────────────────────────────────
class PhrasesEditor(ctk.CTkToplevel):
    TABS = [
        ("phrases_break", "Pausa corta ☕"),
        ("phrases_long",  "Pausa larga 🌿"),
        ("phrases_work",  "Regreso al trabajo ▸"),
    ]

    def __init__(self, master, cfg: dict, on_save):
        super().__init__(master)
        self.title("✏️ Editar frases motivacionales")
        self.geometry("560x560")
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self._cfg = cfg
        self._on_save = on_save

        ctk.CTkLabel(self, text="FRASES MOTIVACIONALES",
                     font=("Segoe UI", 14, "bold"),
                     text_color="#00d4ff").pack(pady=(18, 2))
        ctk.CTkLabel(self, text="Una frase por línea  •  Puedes usar emojis",
                     font=("Segoe UI", 11), text_color="#555").pack()

        tabs = ctk.CTkTabview(self, width=520, height=420)
        tabs.pack(padx=16, pady=10)

        self._boxes = {}
        for key, label in self.TABS:
            tabs.add(label)
            tb = ctk.CTkTextbox(tabs.tab(label), width=490, height=360,
                                font=("Segoe UI", 12))
            tb.pack(padx=8, pady=8)
            tb.insert("end", "\n".join(cfg.get(key, [])))
            self._boxes[key] = tb

        ctk.CTkButton(self, text="💾  Guardar", width=180, height=38,
                      font=("Segoe UI", 12, "bold"),
                      fg_color="#0077b6", hover_color="#00a8e8",
                      command=self._save).pack(pady=(0, 16))

    def _save(self):
        for key, tb in self._boxes.items():
            lines = [l.strip() for l in tb.get("0.0", "end").splitlines() if l.strip()]
            self._cfg[key] = lines
        self._on_save(self._cfg)
        self.destroy()


# ─── App principal ────────────────────────────────────────────────────────────
class PausaActivaApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()

        # Variables UI
        self.work_minutes       = ctk.IntVar(value=self.cfg["work_minutes"])
        self.break_minutes      = ctk.IntVar(value=self.cfg["break_minutes"])
        self.long_break_minutes = ctk.IntVar(value=self.cfg["long_break_minutes"])
        self.cycles_before_long = ctk.IntVar(value=self.cfg["cycles_before_long"])
        self.sound_enabled      = ctk.BooleanVar(value=self.cfg["sound_enabled"])

        # Estado del timer
        self.running       = False
        self.paused        = False
        self.current_phase = "work"
        self.cycle_count   = 0
        self.seconds_left  = 0
        self.timer_thread  = None
        self.tray_icon     = None

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title("⏱ Pausa Activa")
        self.geometry("480x670")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self._hide_to_tray)

        self._build_ui()
        self._start_tray()
        self._update_display()

    # ── UI ────────────────────────────────────────────────────────────────────
    def _build_ui(self):
        # Header
        hdr = ctk.CTkFrame(self, fg_color="#0d1117", corner_radius=0)
        hdr.pack(fill="x")
        ctk.CTkLabel(hdr, text="PAUSA ACTIVA",
                     font=("Courier New", 22, "bold"),
                     text_color="#00d4ff").pack(side="left", padx=20, pady=14)
        ctk.CTkButton(hdr, text="✏️ Frases", width=92, height=32,
                      font=("Segoe UI", 11),
                      fg_color="#1e1e2e", hover_color="#2a2a3e",
                      command=self._open_phrases).pack(side="right", padx=12)

        # Fase
        self.phase_label = ctk.CTkLabel(self, text="TRABAJO",
                                        font=("Courier New", 13), text_color="#888")
        self.phase_label.pack(pady=(22, 0))

        # Reloj
        self.clock_label = ctk.CTkLabel(self, text="50:00",
                                        font=("Courier New", 78, "bold"),
                                        text_color="#00d4ff")
        self.clock_label.pack(pady=(2, 0))

        # Frase activa (debajo del reloj)
        self.phrase_label = ctk.CTkLabel(self, text="",
                                         font=("Segoe UI", 12), text_color="#555",
                                         wraplength=420, justify="center")
        self.phrase_label.pack(pady=(4, 0))

        # Ciclos
        self.cycle_label = ctk.CTkLabel(self, text="Ciclo 0",
                                        font=("Courier New", 11), text_color="#444")
        self.cycle_label.pack(pady=(5, 8))

        # Progreso
        self.progress = ctk.CTkProgressBar(self, width=400, height=6, corner_radius=3)
        self.progress.set(0)
        self.progress.pack(pady=(0, 20))

        # Botones control
        bf = ctk.CTkFrame(self, fg_color="transparent")
        bf.pack(pady=4)

        self.btn_start = ctk.CTkButton(
            bf, text="▶  INICIAR", width=142, height=46,
            font=("Courier New", 13, "bold"),
            fg_color="#0077b6", hover_color="#00a8e8",
            command=self._toggle_start)
        self.btn_start.grid(row=0, column=0, padx=6)

        self.btn_pause = ctk.CTkButton(
            bf, text="⏸  PAUSAR", width=130, height=46,
            font=("Courier New", 13, "bold"),
            fg_color="#2d6a4f", hover_color="#40916c",
            state="disabled", command=self._toggle_pause)
        self.btn_pause.grid(row=0, column=1, padx=6)

        self.btn_skip = ctk.CTkButton(
            bf, text="⏭  SALTAR", width=118, height=46,
            font=("Courier New", 13, "bold"),
            fg_color="#4a4e69", hover_color="#6b6f9e",
            state="disabled", command=self._skip_phase)
        self.btn_skip.grid(row=0, column=2, padx=6)

        # Separador
        ctk.CTkFrame(self, height=1, fg_color="#1e1e1e").pack(fill="x", padx=20, pady=18)

        # Configuración
        ctk.CTkLabel(self, text="CONFIGURACIÓN",
                     font=("Courier New", 10, "bold"), text_color="#3a3a3a").pack()

        cf = ctk.CTkFrame(self, fg_color="#0f0f0f", corner_radius=12)
        cf.pack(padx=20, pady=8, fill="x")

        for label, var, mn, mx in [
            ("Trabajo (min)",          self.work_minutes,       1,  120),
            ("Pausa corta (min)",       self.break_minutes,      1,   30),
            ("Pausa larga (min)",       self.long_break_minutes, 5,   60),
            ("Ciclos → pausa larga",    self.cycles_before_long, 1,   10),
        ]:
            row = ctk.CTkFrame(cf, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=5)
            ctk.CTkLabel(row, text=label, font=("Segoe UI", 11),
                         text_color="#999", anchor="w").pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(row, textvariable=var, width=28,
                         font=("Courier New", 11, "bold"),
                         text_color="#00d4ff").pack(side="right", padx=4)
            ctk.CTkSlider(row, from_=mn, to=mx, variable=var,
                          width=130, number_of_steps=mx - mn,
                          command=lambda v, vr=var: vr.set(int(v))
                          ).pack(side="right", padx=6)

        # Fila inferior: sonido + aplicar
        bot = ctk.CTkFrame(self, fg_color="transparent")
        bot.pack(pady=10, fill="x", padx=20)

        ctk.CTkSwitch(bot, text="Sonido activado",
                      variable=self.sound_enabled,
                      font=("Segoe UI", 12), text_color="#777").pack(side="left")

        ctk.CTkButton(bot, text="Aplicar", width=110, height=34,
                      font=("Segoe UI", 11),
                      fg_color="#1e1e1e", hover_color="#2e2e2e",
                      command=self._apply_config).pack(side="right")

    # ── Lógica ────────────────────────────────────────────────────────────────
    def _pick_phrase(self, phase):
        key = {"work": "phrases_work",
               "break": "phrases_break",
               "long_break": "phrases_long"}.get(phase, "phrases_break")
        pool = self.cfg.get(key) or DEFAULT_PHRASES.get(key, ["¡Ánimo!"])
        return random.choice(pool)

    def _apply_config(self):
        self.cfg.update({
            "work_minutes":       self.work_minutes.get(),
            "break_minutes":      self.break_minutes.get(),
            "long_break_minutes": self.long_break_minutes.get(),
            "cycles_before_long": self.cycles_before_long.get(),
            "sound_enabled":      self.sound_enabled.get(),
        })
        save_config(self.cfg)
        if self.running:
            self._stop()
        self._update_display()

    def _update_display(self):
        total = self._phase_secs()
        if not self.running:
            self.seconds_left = total
        mins, secs = divmod(self.seconds_left, 60)
        self.clock_label.configure(text=f"{mins:02d}:{secs:02d}")
        self.progress.set(max(0.0, min(1.0, 1 - self.seconds_left / total if total else 0)))
        names = {"work": "▸ TRABAJO", "break": "☕ PAUSA CORTA", "long_break": "🌿 PAUSA LARGA"}
        self.phase_label.configure(text=names.get(self.current_phase, ""))
        self.cycle_label.configure(text=f"Ciclo {self.cycle_count}")

    def _phase_secs(self):
        if self.current_phase == "work":
            return self.work_minutes.get() * 60
        if self.current_phase == "break":
            return self.break_minutes.get() * 60
        return self.long_break_minutes.get() * 60

    def _toggle_start(self):
        self._stop() if self.running else self._start()

    def _start(self):
        self.running, self.paused = True, False
        self.cycle_count = 0
        self.current_phase = "work"
        self.seconds_left = self._phase_secs()
        phrase = self._pick_phrase("work")
        self.phrase_label.configure(text=phrase)
        self.btn_start.configure(text="⏹  DETENER", fg_color="#c1121f", hover_color="#e63946")
        self.btn_pause.configure(state="normal")
        self.btn_skip.configure(state="normal")
        self._launch_timer()

    def _stop(self):
        self.running, self.paused = False, False
        self.current_phase = "work"
        self.cycle_count = 0
        self.phrase_label.configure(text="")
        self.btn_start.configure(text="▶  INICIAR", fg_color="#0077b6", hover_color="#00a8e8")
        self.btn_pause.configure(text="⏸  PAUSAR", state="disabled")
        self.btn_skip.configure(state="disabled")
        self._update_display()

    def _toggle_pause(self):
        self.paused = not self.paused
        self.btn_pause.configure(text="▶  REANUDAR" if self.paused else "⏸  PAUSAR")

    def _skip_phase(self):
        self._next_phase()

    def _launch_timer(self):
        self.timer_thread = threading.Thread(target=self._run_timer, daemon=True)
        self.timer_thread.start()

    def _run_timer(self):
        while self.running and self.seconds_left > 0:
            if not self.paused:
                time.sleep(1)
                self.seconds_left -= 1
                # Tick suave en los últimos 5 segundos de una pausa
                if self.current_phase != "work" and 0 < self.seconds_left <= 5:
                    if self.sound_enabled.get():
                        sound_async(play_tick_sound)
                self.after(0, self._update_display)
            else:
                time.sleep(0.2)
        if self.running and self.seconds_left <= 0:
            self.after(0, self._next_phase)

    def _next_phase(self):
        if not self.running:
            return

        if self.current_phase == "work":
            self.cycle_count += 1
            self.current_phase = (
                "long_break"
                if self.cycle_count % self.cycles_before_long.get() == 0
                else "break"
            )
        else:
            self.current_phase = "work"

        self.seconds_left = self._phase_secs()
        phrase = self._pick_phrase(self.current_phase)
        self.phrase_label.configure(text=phrase)
        self._update_display()

        if self.sound_enabled.get():
            fn = play_work_sound if self.current_phase == "work" else play_break_sound
            sound_async(fn)

        # Mostrar ventana emergente
        self.after(0, lambda p=self.current_phase, ph=phrase: self._show_popup(p, ph))
        self._launch_timer()

    def _show_popup(self, phase, phrase):
        self.deiconify()
        self.lift()
        try:
            BreakPopup(self, phase, phrase, self._phase_secs()).focus_force()
        except Exception:
            pass

    def _open_phrases(self):
        def on_save(updated):
            self.cfg.update(updated)
            save_config(self.cfg)
        PhrasesEditor(self, self.cfg, on_save)

    # ── Bandeja del sistema ───────────────────────────────────────────────────
    def _make_icon(self):
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse([2, 2, 62, 62], fill="#0077b6")
        d.rectangle([18, 16, 27, 48], fill="white")
        d.rectangle([37, 16, 46, 48], fill="white")
        return img

    def _start_tray(self):
        menu = pystray.Menu(
            item("Mostrar",  self._show_window, default=True),
            item("Salir",    self._quit_app),
        )
        self.tray_icon = pystray.Icon(
            "pausa_activa", self._make_icon(), "Pausa Activa Timer", menu
        )
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _hide_to_tray(self):
        self.withdraw()

    def _show_window(self, *_):
        self.after(0, self.deiconify)

    def _quit_app(self, *_):
        self.running = False
        if self.tray_icon:
            self.tray_icon.stop()
        self.destroy()
        sys.exit(0)


# ─── Entry point ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = PausaActivaApp()
    app.mainloop()
