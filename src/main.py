"""Main GTK application coordinator for cpupower-gtk"""
import os
import json
import logging
import threading
import subprocess
import init_gi  # noqa: F401

from gi.repository import Gtk, Adw, Gdk, Gio, GLib

from constants import APP_ID, APP_NAME, APP_VER

import backend
import system
import settings as settings_module
import styles
import ui as ui_module
from pages import _read_intel_pstate_info
from widgets import format_freq

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)



def get_backend_path() -> str:
    """Return the path to backend.py, preferring the installed system copy."""
    installed_backend = "/usr/share/cpupower-gtk/backend.py"
    if os.path.exists(installed_backend):
        return installed_backend
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend.py")


def _format_pkexec_error(res: subprocess.CompletedProcess) -> str:
    err = (res.stderr or res.stdout or "").strip()
    if res.returncode in (126, 127):
        return f"Elevation failed: {err}" if err else "Authorization cancelled."
    if err.startswith("ERROR:"):
        return err.removeprefix("ERROR:").strip()
    return err or "Failed to apply settings."


class CpupowerApp(Adw.Application):
    def __init__(self):
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self.win = None
        self.css_provider = Gtk.CssProvider()
        self.theme_css_provider = Gtk.CssProvider()
        self.cpu_caps: dict = {}
        self.pending_settings: dict = {}
        self.applied_settings: dict = {}
        self._refresh_timer_id: int | None = None
        self._refreshing: bool = False
        self._applying: bool = False
        self._current_toast: Adw.Toast | None = None
        self.ui_settings: dict = {
            "theme": "default",
            "color_scheme": "dark",
            "auto_switch": False,
            "ac_profile": "",
            "battery_profile": "",
            "sidebar_expanded": ["Tuning"],
        }
        self.last_ac_state: bool | None = None
        self.last_cpu_ticks: dict = {}

        # UI controls
        self.btn_refresh = None
        self.btn_apply = None
        self.window_title = None

        self._load_ui_settings()

    def _load_ui_settings(self):
        self.ui_config_path = os.path.expanduser("~/.config/cpupower-gtk/ui.json")
        if os.path.exists(self.ui_config_path):
            try:
                with open(self.ui_config_path, "r") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    for k, v in loaded.items():
                        if k == "sidebar_expanded":
                            if isinstance(v, list):
                                self.ui_settings[k] = [x for x in v if isinstance(x, str)]
                        elif k == "color_scheme":
                            if v in ("dark", "light", "system"):
                                self.ui_settings[k] = v
                        elif k in self.ui_settings and type(v) is type(self.ui_settings[k]):
                            self.ui_settings[k] = v
            except Exception as e:
                log.warning("Failed to load UI settings: %s", e)

    def _save_ui_settings(self):
        settings_module.atomic_write_json(self.ui_config_path, self.ui_settings)

    # ── Application lifecycle ──────────────────────────────────────────────────

    def do_activate(self) -> None:
        if self.win is not None:
            self.win.present()
            return

        self._apply_color_scheme(self.ui_settings.get("color_scheme", "dark"))

        # Load CSS
        display = Gdk.Display.get_default()
        if display:
            self.css_provider.load_from_string(styles.CSS)
            Gtk.StyleContext.add_provider_for_display(
                display,
                self.css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

            Gtk.StyleContext.add_provider_for_display(
                display,
                self.theme_css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_USER,
            )

            # Look for assets
            try:
                theme = Gtk.IconTheme.get_for_display(display)
                curr_dir = os.path.dirname(os.path.abspath(__file__))
                theme.add_search_path(os.path.join(curr_dir, "assets"))
            except Exception as e:
                log.debug("Failed to register icon search path: %s", e)

        self._register_actions()

        # Load saved settings
        saved = settings_module.load_settings()
        if saved:
            self.pending_settings.update(saved)
        self.applied_settings = dict(self.pending_settings)

        # Check if cpupower is installed
        if not backend.is_cpupower_installed():
            self.win = Adw.ApplicationWindow(application=self)
            self.win.set_default_size(620, 560)
            self.win.set_title("cpupower-gtk")
            missing_page = ui_module.build_dependency_missing_page(self)
            self.win.set_content(missing_page)
            self.win.present()
            return

        # Fetch capabilities from sysfs
        self.cpu_caps = backend.get_cpu_capabilities()

        # Build main window
        self.win = ui_module.build_main_window(self)
        self.win.set_icon_name(APP_ID)

        GLib.set_prgname(APP_ID)
        GLib.set_application_name(APP_NAME)

        self.win.present()

        # Wake-from-sleep settings restoration is now handled silently at the system level
        # via the systemd system-sleep hook script.

        # Load settings into UI components
        self._load_pending_settings_to_ui()
        self._update_active_preset_indicator(self.cpu_caps)
        if hasattr(self, "set_sidebar_badge"):
            self.set_sidebar_badge("profiles", len(settings_module.load_profiles()))

        # Start timer loop
        self._start_refresh_timer()

        # Auto AC switch profile check (skip Polkit prompt if live hardware already matches)
        if self.ui_settings.get("auto_switch", False):
            current_ac = system.is_on_ac_power()
            self.last_ac_state = current_ac
            self._apply_auto_power_profile(current_ac, skip_if_matching=True)

    def do_shutdown(self) -> None:
        if self._refresh_timer_id is not None:
            GLib.source_remove(self._refresh_timer_id)
            self._refresh_timer_id = None
        Adw.Application.do_shutdown(self)

    # ── Actions Registration ───────────────────────────────────────────────────

    def _register_actions(self) -> None:
        action_reload = Gio.SimpleAction.new("reload", None)
        action_reload.connect("activate", lambda a, p: self.on_refresh_clicked(None))
        self.add_action(action_reload)
        self.set_accels_for_action("app.reload", ["F5"])

        action_apply = Gio.SimpleAction.new("apply", None)
        action_apply.connect("activate", lambda a, p: self.on_settings_apply_clicked(None))
        self.add_action(action_apply)
        self.set_accels_for_action("app.apply", ["<Ctrl>s"])

        action_search = Gio.SimpleAction.new("search", None)
        action_search.connect("activate", self._on_focus_search)
        self.add_action(action_search)
        self.set_accels_for_action("app.search", ["<Control>f", "<Control>k"])

        action_toggle_sidebar = Gio.SimpleAction.new("toggle-sidebar", None)
        action_toggle_sidebar.connect("activate", self._on_toggle_sidebar)
        self.add_action(action_toggle_sidebar)
        self.set_accels_for_action("app.toggle-sidebar", ["F9"])

        action_about = Gio.SimpleAction.new("about", None)
        action_about.connect("activate", self.on_about_activated)
        self.add_action(action_about)

        # Appearance (color scheme) choice action
        initial_scheme = self.ui_settings.get("color_scheme", "dark")
        action_scheme = Gio.SimpleAction.new_stateful(
            "color-scheme",
            GLib.VariantType.new("s"),
            GLib.Variant.new_string(initial_scheme)
        )
        action_scheme.connect("change-state", self.on_color_scheme_changed)
        self.add_action(action_scheme)

        # Theme color choice action
        initial_theme = self.ui_settings.get("theme", "default")
        action_theme = Gio.SimpleAction.new_stateful(
            "theme-color",
            GLib.VariantType.new("s"),
            GLib.Variant.new_string(initial_theme)
        )
        action_theme.connect("change-state", self.on_theme_color_changed)
        self.add_action(action_theme)

        # Set initial color theme without rewriting ui.json on startup
        self._applying_initial_theme = True
        try:
            self.on_theme_color_changed(action_theme, GLib.Variant.new_string(initial_theme))
        finally:
            self._applying_initial_theme = False

    def _on_focus_search(self, _action, _param) -> None:
        if hasattr(self, "btn_sidebar") and self.btn_sidebar and not self.btn_sidebar.get_active():
            self.btn_sidebar.set_active(True)
        if hasattr(self, "sidebar_search") and self.sidebar_search:
            self.sidebar_search.grab_focus()
            self.sidebar_search.select_region(0, -1)

    def _on_toggle_sidebar(self, _action, _param) -> None:
        if hasattr(self, "btn_sidebar") and self.btn_sidebar:
            self.btn_sidebar.set_active(not self.btn_sidebar.get_active())

    @staticmethod
    def build_theme_css(color: str) -> str:
        """Build modern GTK 4.16+ / Libadwaita 1.6+ CSS variables for the chosen accent theme."""
        theme_palettes = {
            "default": {
                "accent": None,
                "cpu_fg": "#4cc9f0",
            },
            "ryzen": {
                "accent": "#ff3b30",
                "cpu_fg": "#ffd60a",
            },
            "geforce": {
                "accent": "#76ff03",
                "accent_fg": "#111111",
                "cpu_fg": "#00e5ff",
            },
            "intel": {
                "accent": "#0071e3",
                "cpu_fg": "#ffea00",
            },
            "arch": {
                "accent": "#1793d1",
                "cpu_fg": "#bf5af2",
            },
            "saints": {
                "accent": "#af52de",
                "cpu_fg": "#ff3700",
            },
            "noctua": {
                "accent": "#9c6644",
                "cpu_fg": "#e63946",
            },
        }

        tag_palettes = {
            "ryzen": {
                "amd": "#ed0022", "intel": "#0071c5", "system": "#bf5af2",
                "live": "#30d158", "energy": "#28a745", "perf": "#ff9500",
            },
            "intel": {
                "amd": "#ed0022", "intel": "#0071c5", "system": "#5ac8fa",
                "live": "#30d158", "energy": "#34c759", "perf": "#af52de",
            },
            "arch": {
                "amd": "#f4a261", "intel": "#34e8eb", "system": "#1793d1",
                "live": "#30d158", "energy": "#a8e6cf", "perf": "#e63946",
            },
            "geforce": {
                "amd": "#ccff00", "intel": "#00e5ff", "system": "#76b900",
                "live": "#30d158", "energy": "#00c853", "perf": "#d50000",
            },
            "saints": {
                "amd": "#ffd700", "intel": "#00bfff", "system": "#af52de",
                "live": "#30d158", "energy": "#00fa9a", "perf": "#ff4500",
            },
            "noctua": {
                "amd": "#ddb892", "intel": "#bde0fe", "system": "#9c6644",
                "live": "#30d158", "energy": "#a3b18a", "perf": "#e07a5f",
            },
            "default": {
                "amd": "#ff3b30", "intel": "#007aff", "system": "var(--accent-bg-color)",
                "live": "#30d158", "energy": "#30d158", "perf": "#ff9500",
            },
        }

        palette = theme_palettes.get(color, theme_palettes["default"])
        accent = palette["accent"]
        accent_fg = palette.get("accent_fg", "#ffffff")
        cpu_fg = palette["cpu_fg"]

        root_vars = [
            f"--cpu-badge-fg: oklab(from {cpu_fg} var(--standalone-color-oklab));",
            f"--cpu-badge-bg: color-mix(in srgb, {cpu_fg} 12%, transparent);",
            f"--cpu-badge-border: color-mix(in srgb, {cpu_fg} 40%, transparent);",
        ]

        extra_rules = []
        if color != "default" and accent:
            root_vars.extend([
                f"--accent-bg-color: {accent};",
                f"--accent-fg-color: {accent_fg};",
                "--accent-color: oklab(from var(--accent-bg-color) var(--standalone-color-oklab));",
            ])
            extra_rules.extend([
                ".suggested-action { background-color: var(--accent-bg-color); color: var(--accent-fg-color); }",
                "selection { background-color: var(--accent-bg-color); color: var(--accent-fg-color); }",
            ])

        tags = tag_palettes.get(color, tag_palettes["default"])
        for t_name, t_color in tags.items():
            if t_color == "var(--accent-bg-color)":
                root_vars.append(f"--{t_name}-badge-fg: var(--accent-color);")
            else:
                root_vars.append(f"--{t_name}-badge-fg: oklab(from {t_color} var(--standalone-color-oklab));")
            root_vars.append(f"--{t_name}-badge-bg: color-mix(in srgb, {t_color} 15%, transparent);")
            root_vars.append(f"--{t_name}-badge-border: color-mix(in srgb, {t_color} 30%, transparent);")

        css = ":root {\n    " + "\n    ".join(root_vars) + "\n}\n"
        if extra_rules:
            css += "\n".join(extra_rules) + "\n"
        return css

    def on_theme_color_changed(self, action, state) -> None:
        action.set_state(state)
        color = state.get_string()

        self.ui_settings["theme"] = color
        if not getattr(self, "_applying_initial_theme", False):
            self._save_ui_settings()

        full_css = self.build_theme_css(color)
        self.theme_css_provider.load_from_string(full_css)

    @staticmethod
    def _apply_color_scheme(mode: str) -> None:
        scheme_map = {
            "dark": Adw.ColorScheme.FORCE_DARK,
            "light": Adw.ColorScheme.FORCE_LIGHT,
            "system": Adw.ColorScheme.DEFAULT,
        }
        Adw.StyleManager.get_default().set_color_scheme(
            scheme_map.get(mode, Adw.ColorScheme.FORCE_DARK)
        )

    def on_color_scheme_changed(self, action, state) -> None:
        mode = state.get_string()
        if mode not in ("dark", "light", "system"):
            mode = "dark"
        action.set_state(GLib.Variant.new_string(mode))
        self.ui_settings["color_scheme"] = mode
        self._save_ui_settings()
        self._apply_color_scheme(mode)

    # ── Background telemetry refresh loop ──────────────────────────────────────

    def _start_refresh_timer(self) -> None:
        self._refresh_timer_id = GLib.timeout_add(1000, self._auto_refresh)

    def _auto_refresh(self) -> bool:
        # AC power check
        self._check_power_source()

        # Execute refresh async
        if not self._refreshing:
            self._do_refresh_async()
        return True

    def _do_refresh_async(self) -> None:
        self._refreshing = True
        need_intel = hasattr(self, "card_hwp_boost")

        def fetch():
            try:
                temp = system.get_cpu_temperature()
                clocks = system.get_live_cpu_clocks()
                online_clks = [v for v in clocks.values() if v is not None]
                avg_clk = (sum(online_clks) / len(online_clks)) if online_clks else None
                ticks = system.get_cpu_usage_ticks()
                caps = backend.get_cpu_capabilities()
                intel_data = _read_intel_pstate_info() if need_intel else {}
                GLib.idle_add(self._on_refresh_done, temp, avg_clk, clocks, ticks, caps, intel_data)
            except Exception:
                log.error("Refresh fetch error", exc_info=True)
                GLib.idle_add(self._on_refresh_done, None, None, {}, {}, {}, {})

        threading.Thread(target=fetch, daemon=True).start()

    def _on_refresh_done(
        self,
        temp: float | None,
        avg_clk: float | None,
        clocks: dict[int, float | None],
        ticks: dict,
        caps: dict,
        intel_data: dict | None = None,
    ) -> bool:
        self._refreshing = False
        if caps:
            self.cpu_caps = caps

        if self.btn_refresh:
            self.btn_refresh.set_sensitive(True)

        # 1. Calculate CPU usages
        usages = {}
        if ticks and self.last_cpu_ticks:
            for name, tick in ticks.items():
                last = self.last_cpu_ticks.get(name)
                if last:
                    tot_diff = tick["total"] - last["total"]
                    idle_diff = tick["idle"] - last["idle"]
                    if tot_diff > 0:
                        usages[name] = max(0.0, min(100.0, (tot_diff - idle_diff) / tot_diff * 100.0))
                    else:
                        usages[name] = 0.0
        self.last_cpu_ticks = ticks

        # 2. Update general dashboard cards
        if hasattr(self, "card_driver"):
            self.card_driver._val_lbl.set_text(caps.get("scaling_driver", "—"))
        if hasattr(self, "card_gov"):
            self.card_gov._val_lbl.set_text(caps.get("current_governor", "—"))
        if hasattr(self, "card_boost"):
            if caps.get("boost_supported"):
                self.card_boost._val_lbl.set_text("Active" if caps.get("boost_active") else "Inactive")
            else:
                self.card_boost._val_lbl.set_text("Unsupported")
            
        if hasattr(self, "card_min_limit"):
            self.card_min_limit._val_lbl.set_text(format_freq(caps.get("scaling_min")))
        if hasattr(self, "card_max_limit"):
            self.card_max_limit._val_lbl.set_text(format_freq(caps.get("scaling_max")))

        # Temp card (with progress bar)
        if hasattr(self, "card_temp"):
            self.card_temp.update_val(temp)

        # Avg frequency card (with progress bar)
        if hasattr(self, "card_avg_freq"):
            self.card_avg_freq.update_val(avg_clk / 1000.0 if avg_clk is not None else None)

        # Avg load card (with progress bar)
        if hasattr(self, "card_avg_load"):
            overall_load = usages.get("cpu", 0.0)
            self.card_avg_load.update_val(overall_load if ticks else None)

        # EPP / EPB
        if hasattr(self, "card_epp"):
            if caps.get("epp_available"):
                self.card_epp._val_lbl.set_text(caps.get("current_epp", "—"))
            elif caps.get("epb_available"):
                self.card_epp._val_lbl.set_text(str(caps.get("current_epb", "—")))

        # Intel P-State dynamic cards (if present)
        if intel_data:
            if hasattr(self, "card_hwp_boost"):
                self.card_hwp_boost._val_lbl.set_text(intel_data.get("hwp_dynamic_boost", "—"))
            if hasattr(self, "card_min_perf"):
                self.card_min_perf._val_lbl.set_text(intel_data.get("min_perf_pct", "—"))
            if hasattr(self, "card_max_perf"):
                self.card_max_perf._val_lbl.set_text(intel_data.get("max_perf_pct", "—"))

        # 3. Update individual core cards (keyed by logical CPU index)
        if hasattr(self, "_core_freq_cards"):
            for cpu_idx, card in self._core_freq_cards.items():
                freq = clocks.get(cpu_idx)
                load = usages.get(f"cpu{cpu_idx}") if ticks else None
                card.update_core(freq, load)

        # 4. Update frequency slider row live badges
        if hasattr(self, "settings_min_row") and self.settings_min_row:
            act_min = caps.get("scaling_min", 0.0)
            self.settings_min_row._current_live_val = act_min
            lbl = f"Live: {act_min/1000.0:.2f} GHz" if act_min > 0.0 else "Live: —"
            self.settings_min_row._cur_badge.set_text(lbl)

        if hasattr(self, "settings_max_row") and self.settings_max_row:
            act_max = caps.get("scaling_max", 0.0)
            self.settings_max_row._current_live_val = act_max
            lbl = f"Live: {act_max/1000.0:.2f} GHz" if act_max > 0.0 else "Live: —"
            self.settings_max_row._cur_badge.set_text(lbl)

        if hasattr(self, "settings_fixed_row") and self.settings_fixed_row:
            act_max = caps.get("scaling_max", 0.0)
            self.settings_fixed_row._current_live_val = act_max
            lbl = f"Live: {act_max/1000.0:.2f} GHz" if act_max > 0.0 else "Live: —"
            self.settings_fixed_row._cur_badge.set_text(lbl)

        # 5. Highlight matching preset button if live hardware state matches a preset
        self._update_active_preset_indicator(caps)

        return False

    def _update_active_preset_indicator(self, caps: dict) -> None:
        preset_buttons = getattr(self, "_preset_buttons", None)
        if not preset_buttons or not caps:
            return
        cur_gov = caps.get("current_governor", "")
        cur_epp = caps.get("current_epp", "")
        cur_epb = caps.get("current_epb")
        cur_boost = caps.get("boost_active")

        matched = None
        for preset_key in ("power-saving", "balanced", "max-performance"):
            target = backend.get_preset_settings(preset_key, caps)
            if not target:
                continue
            if target.get("governor") and cur_gov != target["governor"]:
                continue
            if caps.get("epp_available") and target.get("epp") and cur_gov != "performance":
                if cur_epp != target["epp"]:
                    continue
            if caps.get("epb_available") and target.get("epb") is not None:
                if cur_epb != target["epb"]:
                    continue
            if caps.get("boost_supported") and target.get("boost") is not None:
                if cur_boost != target["boost"]:
                    continue
            matched = preset_key
            break

        for key, btn in preset_buttons.items():
            if key == matched:
                btn.add_css_class("active-profile")
            else:
                btn.remove_css_class("active-profile")

    def on_refresh_clicked(self, _btn) -> None:
        if self._refreshing:
            return
        if self.btn_refresh:
            self.btn_refresh.set_sensitive(False)
        self._show_toast("Refreshing CPU readings…", is_error=False)
        self._do_refresh_async()

    # ── UI Actions & Settings management ───────────────────────────────────────

    def _load_pending_settings_to_ui(self) -> None:
        """Force load the UI sliders, switches, and combos to match pending_settings or fallback hardware caps"""
        caps = self.cpu_caps
        pending = self.pending_settings

        # Gov
        gov = pending.get("governor", caps.get("current_governor", ""))
        govs = caps.get("governors", [])
        if govs and gov in govs:
            self.settings_gov_row.set_selected(govs.index(gov))

        # EPP — only select if the saved value is actually available on this system.
        # Stale values from a previous session or different governor are silently
        # discarded so the UI always reflects a valid hardware state.
        if self.settings_epp_row and caps.get("epp_available"):
            epps = caps.get("epp_preferences", [])
            epp = pending.get("epp", caps.get("current_epp", ""))
            if not epps:
                pass  # nothing to select
            elif epp in epps:
                self.settings_epp_row.set_selected(epps.index(epp))
            else:
                # Fall back to current live EPP if pending value is invalid
                live_epp = caps.get("current_epp", "")
                if live_epp in epps:
                    self.settings_epp_row.set_selected(epps.index(live_epp))
                else:
                    self.settings_epp_row.set_selected(0)

        # EPB
        if self.settings_epb_scale and caps.get("epb_available"):
            epb = pending.get("epb", caps.get("current_epb", 6))
            if epb is not None:
                self.settings_epb_scale.set_value(float(epb))

        # Boost
        if self.settings_boost_row and caps.get("boost_supported"):
            boost = pending.get("boost", caps.get("boost_active", True))
            self.settings_boost_row.set_active(boost)

        # Min / Max frequency
        min_val = pending.get("min_freq", caps.get("scaling_min", caps.get("cpuinfo_min", 600.0)))
        max_val = pending.get("max_freq", caps.get("scaling_max", caps.get("cpuinfo_max", 3000.0)))

        if hasattr(self, "settings_min_row") and self.settings_min_row:
            self.settings_min_row._updating_programmatically = True
            self.settings_min_scale.set_value(float(min_val))
            self.settings_min_row._updating_programmatically = False
            self.settings_min_row._update_val_label(self.settings_min_scale, False)

        if hasattr(self, "settings_max_row") and self.settings_max_row:
            self.settings_max_row._updating_programmatically = True
            self.settings_max_scale.set_value(float(max_val))
            self.settings_max_row._updating_programmatically = False
            self.settings_max_row._update_val_label(self.settings_max_scale, False)

        # Fixed frequency
        if hasattr(self, "settings_fixed_row") and self.settings_fixed_row:
            fixed_val = pending.get("fixed_freq", caps.get("scaling_max", caps.get("cpuinfo_max", 3000.0)))
            self.settings_fixed_row._updating_programmatically = True
            self.settings_fixed_scale.set_value(float(fixed_val))
            self.settings_fixed_row._updating_programmatically = False
            self.settings_fixed_row._update_val_label(self.settings_fixed_scale, False)

        self._update_conflicts()

    def _update_conflicts(self) -> None:
        """Show non-blocking conflict hints when min/max range vs fixed frequency are active.

        Sliders stay interactive so moving a conflicting slider automatically clears
        the other mode without grayed-out inputs.
        """
        has_min_max = ("min_freq" in self.pending_settings) or ("max_freq" in self.pending_settings)
        has_fixed = "fixed_freq" in self.pending_settings

        for attr in ("settings_min_row", "settings_max_row"):
            row = getattr(self, attr, None)
            if not row:
                continue
            row._bottom_box.set_sensitive(True)
            row._btn_clear.set_sensitive(True)
            if has_fixed:
                row._desc_label.set_markup(
                    f"<span style='italic' size='small'>{row._default_desc} "
                    f"<span color='#e01b24' weight='bold' size='small'>(Inactive while Fixed Frequency is set - move slider to switch)</span></span>"
                )
            else:
                row._desc_label.set_markup(f"<span style='italic' size='small'>{row._default_desc}</span>")

        fixed_row = getattr(self, "settings_fixed_row", None)
        if fixed_row:
            fixed_row._bottom_box.set_sensitive(True)
            fixed_row._btn_clear.set_sensitive(True)
            if has_min_max:
                fixed_row._desc_label.set_markup(
                    f"<span style='italic' size='small'>{fixed_row._default_desc} "
                    f"<span color='#e01b24' weight='bold' size='small'>(Inactive while Min/Max range is set - move slider to switch)</span></span>"
                )
            else:
                fixed_row._desc_label.set_markup(f"<span style='italic' size='small'>{fixed_row._default_desc}</span>")

    def get_settings_from_ui(self) -> dict:
        """Gather configured values from the settings UI page elements"""
        caps = self.cpu_caps
        settings = {}

        # Gov
        govs = caps.get("governors", [])
        idx = self.settings_gov_row.get_selected()
        if govs and idx < len(govs):
            settings["governor"] = govs[idx]

        # EPP — only write if the selected value is in the real sysfs list
        if self.settings_epp_row:
            epps = caps.get("epp_preferences", [])
            epp_idx = self.settings_epp_row.get_selected()
            if epps and epp_idx < len(epps):
                selected_epp = epps[epp_idx]
                # Final guard: do not save a value that sysfs won't accept
                if selected_epp in epps:
                    settings["epp"] = selected_epp

        # EPB
        if self.settings_epb_scale:
            settings["epb"] = int(self.settings_epb_scale.get_value())

        # Boost
        if self.settings_boost_row:
            settings["boost"] = self.settings_boost_row.get_active()

        # Frequencies
        if "min_freq" in self.pending_settings:
            settings["min_freq"] = float(self.settings_min_scale.get_value())
        if "max_freq" in self.pending_settings:
            settings["max_freq"] = float(self.settings_max_scale.get_value())

        if "fixed_freq" in self.pending_settings:
            settings["fixed_freq"] = float(self.settings_fixed_scale.get_value())
            settings["use_fixed_freq"] = True
        else:
            settings["use_fixed_freq"] = False

        return settings

    def _matches_live_hardware(self, target: dict) -> bool:
        """Return True if the live CPU hardware state already matches target settings."""
        caps = self.cpu_caps
        if not caps or not target:
            return False

        cur_gov = caps.get("current_governor", "")
        if target.get("governor") and cur_gov != target["governor"]:
            return False

        if caps.get("epp_available") and target.get("epp") and cur_gov != "performance":
            if caps.get("current_epp", "") != target["epp"]:
                return False

        if caps.get("epb_available") and target.get("epb") is not None:
            if caps.get("current_epb") != int(target["epb"]):
                return False

        if caps.get("boost_supported") and target.get("boost") is not None:
            if bool(caps.get("boost_active")) != bool(target["boost"]):
                return False

        # Compare frequency bounds within a small tolerance (15 MHz) for kernel rounding
        tol = 15.0
        cur_min = caps.get("scaling_min", 0.0)
        cur_max = caps.get("scaling_max", 0.0)
        if target.get("use_fixed_freq") and target.get("fixed_freq") is not None:
            fx = float(target["fixed_freq"])
            if cur_max > 0 and abs(cur_max - fx) > tol:
                return False
            if "userspace" not in caps.get("governors", []) and cur_min > 0 and abs(cur_min - fx) > tol:
                return False
        else:
            expected_min = float(target["min_freq"]) if target.get("min_freq") is not None else caps.get("cpuinfo_min", 0.0)
            expected_max = float(target["max_freq"]) if target.get("max_freq") is not None else caps.get("cpuinfo_max", 0.0)
            if expected_min > 0 and cur_min > 0 and abs(cur_min - expected_min) > tol:
                return False
            if expected_max > 0 and cur_max > 0 and abs(cur_max - expected_max) > tol:
                return False

        return True

    def _run_pkexec_apply(self, payload: dict, save: bool, on_done) -> bool:
        """Stage payload in a temp file, run pkexec backend in a worker thread, and clean up."""
        temp_config_path = os.path.expanduser("~/.config/cpupower-gtk/temp_profile.json")
        if not settings_module.atomic_write_json(temp_config_path, payload):
            return False

        self._applying = True
        self._set_actions_sensitive(False)
        self.btn_apply.set_label("Applying…")

        backend_path = get_backend_path()
        cmd = ["pkexec", backend_path, "--apply-user-config", temp_config_path]
        if not save:
            cmd.append("--no-save")

        def worker():
            try:
                res = subprocess.run(cmd, capture_output=True, text=True)
                if res.returncode == 0:
                    GLib.idle_add(on_done, True, None)
                else:
                    GLib.idle_add(on_done, False, _format_pkexec_error(res))
            except Exception as e:
                GLib.idle_add(on_done, False, f"Execution failed: {e}")
            finally:
                try:
                    if os.path.exists(temp_config_path):
                        os.remove(temp_config_path)
                except OSError:
                    pass

        threading.Thread(target=worker, daemon=True).start()
        return True

    def on_settings_apply_clicked(self, _btn) -> None:
        """Write the UI configuration to hardware via Polkit (pkexec) elevation"""
        if self._applying or getattr(self, "_resetting", False) or not self.btn_apply or not self.btn_apply.get_sensitive():
            return
        settings = self.get_settings_from_ui()

        # Check diff against both saved state and live hardware so external drift can still be re-applied
        diff = {}
        all_keys = set(settings.keys()) | set(self.applied_settings.keys())
        for k in all_keys:
            if settings.get(k) != self.applied_settings.get(k):
                diff[k] = settings.get(k)

        if not diff and self._matches_live_hardware(settings) and _btn is not None:
            self._show_toast("No changes to apply.", is_error=False)
            return

        ok = self._run_pkexec_apply(
            settings,
            save=True,
            on_done=lambda success, err: self._on_apply_done(
                success, "Settings applied successfully." if success else err, settings
            ),
        )
        if not ok:
            self._show_toast("Failed to stage settings file.", is_error=True)

    def _on_apply_done(self, ok: bool, msg: str, settings: dict) -> bool:
        self._applying = False
        self._set_actions_sensitive(True)
        self.btn_apply.set_label("Apply Settings")
        self._show_toast(msg, is_error=not ok)

        if ok:
            settings_module.save_settings(settings)
            self.applied_settings = dict(settings)
            self.pending_settings = dict(settings)
            self._do_refresh_async()
        return False

    def _on_preset_applied_done(self, ok: bool, msg: str, settings: dict, save: bool = True) -> bool:
        self._applying = False
        self._set_actions_sensitive(True)
        self.btn_apply.set_label("Apply Settings")
        self._show_toast(msg, is_error=not ok)

        if ok:
            if save:
                settings_module.save_settings(settings)
            self.applied_settings = dict(settings)
            self.pending_settings = dict(settings)
            self._do_refresh_async()
        else:
            self.pending_settings = dict(self.applied_settings)
            self._load_pending_settings_to_ui()
        return False

    def _set_actions_sensitive(self, sensitive: bool) -> None:
        btns = [self.btn_refresh, self.btn_apply, self.btn_ps, self.btn_bal, self.btn_mp]
        for btn in btns:
            if btn:
                btn.set_sensitive(sensitive)
        action_reload = self.lookup_action("reload")
        if action_reload:
            action_reload.set_enabled(sensitive)
        action_apply = self.lookup_action("apply")
        if action_apply:
            action_apply.set_enabled(sensitive)

    # ── Presets ────────────────────────────────────────────────────────────────

    def on_power_saving_clicked(self, _btn) -> None:
        self.apply_preset_to_ui("power-saving", save=True)

    def on_balanced_clicked(self, _btn) -> None:
        self.apply_preset_to_ui("balanced", save=True)

    def on_max_performance_clicked(self, _btn) -> None:
        self.apply_preset_to_ui("max-performance", save=True)

    def apply_preset_to_ui(self, preset: str, save: bool = True):
        if self._applying or getattr(self, "_resetting", False) or not self.btn_apply:
            return
        preset_settings = backend.get_preset_settings(preset, self.cpu_caps)
        if not preset_settings:
            self._show_toast("No matching preset options available for this CPU.", is_error=True)
            return

        # Replace pending settings cleanly so previous manual frequency overrides are cleared
        self.pending_settings = dict(preset_settings)
        self._load_pending_settings_to_ui()

        applied_copy = self.get_settings_from_ui()
        ok = self._run_pkexec_apply(
            applied_copy,
            save=save,
            on_done=lambda success, err: self._on_preset_applied_done(
                success, "Preset applied successfully." if success else err, applied_copy if success else {}, save
            ),
        )
        if not ok:
            self._show_toast("Failed to write temporary profile.", is_error=True)
            self.pending_settings = dict(self.applied_settings)
            self._load_pending_settings_to_ui()

    # ── Power automation AC / battery profile triggers ─────────────────────────

    def _check_power_source(self) -> None:
        current_ac = system.is_on_ac_power()
        if self.last_ac_state is None:
            self.last_ac_state = current_ac
            return

        if current_ac != self.last_ac_state:
            self.last_ac_state = current_ac
            log.info("Power source changed to %s", "AC" if current_ac else "Battery")
            if self.ui_settings.get("auto_switch", False):
                self._apply_auto_power_profile(current_ac)

    def _apply_auto_power_profile(self, is_ac: bool, skip_if_matching: bool = False) -> None:
        profile_key = "ac_profile" if is_ac else "battery_profile"
        profile_name = self.ui_settings.get(profile_key, "")

        if not profile_name:
            return

        source_label = "AC power" if is_ac else "battery"
        preset_map = {
            "__power_saving__": ("power-saving", "Power Saving"),
            "__balanced__": ("balanced", "Balanced"),
            "__max_performance__": ("max-performance", "Max Performance"),
        }

        if profile_name in preset_map:
            preset_key, label = preset_map[profile_name]
            target = backend.get_preset_settings(preset_key, self.cpu_caps)
            if skip_if_matching and self._matches_live_hardware(target):
                return
            self._show_toast(f"Applying {label} preset (on {source_label})", is_error=False)
            self.apply_preset_to_ui(preset_key, save=False)
            return

        profiles = settings_module.load_profiles()
        if profile_name in profiles:
            if skip_if_matching and self._matches_live_hardware(profiles[profile_name]):
                return
            self._show_toast(f"Applying profile '{profile_name}' (on {source_label})", is_error=False)
            self.on_apply_custom_profile(profile_name, save=False)

    def on_apply_custom_profile(self, pname: str, save: bool = True) -> None:
        if self._applying or getattr(self, "_resetting", False) or not self.btn_apply:
            return
        profiles = settings_module.load_profiles()
        if pname not in profiles:
            return

        pdata = dict(profiles[pname])

        # Replace pending settings cleanly so conflicting frequency keys never linger
        self.pending_settings = dict(pdata)
        self._load_pending_settings_to_ui()

        ok = self._run_pkexec_apply(
            pdata,
            save=save,
            on_done=lambda success, err: self._on_custom_profile_applied(
                success, f"Profile '{pname}' applied successfully." if success else err, pname, pdata, save
            ),
        )
        if not ok:
            self._show_toast("Failed to write temporary profile.", is_error=True)
            self.pending_settings = dict(self.applied_settings)
            self._load_pending_settings_to_ui()

    def _on_custom_profile_applied(self, ok: bool, msg: str, pname: str, pdata: dict, save: bool = True) -> bool:
        self._applying = False
        self.btn_apply.set_label("Apply Settings")
        self._set_actions_sensitive(True)
        if ok:
            if save:
                settings_module.save_settings(pdata)
            self.applied_settings = dict(pdata)
            self.pending_settings = dict(pdata)
            self._show_toast(msg, is_error=False)
            self._do_refresh_async()
        else:
            self._show_toast(msg, is_error=True)
            self.pending_settings = dict(self.applied_settings)
            self._load_pending_settings_to_ui()
        return False

    # ── UI Toast & About dialog helpers ────────────────────────────────────────

    def _show_toast(self, text: str, is_error: bool = False) -> None:
        if self._current_toast is not None:
            try:
                self._current_toast.dismiss()
            except Exception:
                pass
        if not hasattr(self, "toast_overlay") or not self.toast_overlay:
            return
        toast = Adw.Toast.new(text)
        toast.set_use_markup(False)
        toast.set_timeout(3 if is_error else 2)
        self._current_toast = toast
        self.toast_overlay.add_toast(toast)

    def on_about_activated(self, _action, _param) -> None:
        about = Adw.AboutDialog()
        about.set_application_name(APP_NAME)
        about.set_application_icon(APP_ID)
        about.set_version(APP_VER)
        about.set_developer_name("Marley")
        about.set_website("https://github.com/marleylinux/cpupower-gtk")
        about.set_issue_url("https://github.com/marleylinux/cpupower-gtk/issues")
        about.set_license_type(Gtk.License.GPL_3_0)
        about.set_comments(
            "A modern GTK4 / Libadwaita graphical wrapper for cpupower.\n"
            "Manage CPU frequency scaling and governors with ease."
        )
        about.set_developers(["Marley"])
        about.present(self.win)

    def on_startup_switch_toggled(self, switch_row, _spec) -> None:
        """Enable or disable the startup systemd service via settings helper"""
        active = switch_row.get_active()
        if getattr(self, "_toggling_startup", False):
            return

        current_status = settings_module.is_service_enabled()
        if active == current_status:
            return

        self._toggling_startup = True
        switch_row.set_sensitive(False)

        def run_toggle():
            ok, msg = settings_module.set_service_enabled(active)
            GLib.idle_add(self._on_startup_toggle_done, ok, msg, active)

        threading.Thread(target=run_toggle, daemon=True).start()

    def _on_startup_toggle_done(self, ok: bool, msg: str, active: bool) -> bool:
        self._toggling_startup = False
        if hasattr(self, "switch_startup") and self.switch_startup:
            self.switch_startup.set_sensitive(True)
            if not ok:
                self._toggling_startup = True
                self.switch_startup.set_active(not active)
                self._toggling_startup = False
        self._show_toast(msg, is_error=not ok)
        return False

    def on_factory_reset_clicked(self, _btn) -> None:
        """Prompt confirmation and perform factory reset"""
        dialog = Adw.AlertDialog.new(
            "Factory Reset?",
            "This will delete all custom profiles, wipe saved startup configurations, disable the startup service, and reset the interface. This cannot be undone.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("reset", "Reset Everything")
        dialog.set_response_appearance("reset", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def on_response(_dlg, response):
            if response == "reset":
                self._do_factory_reset()

        dialog.connect("response", on_response)
        dialog.present(self.win)

    def _do_factory_reset(self) -> None:
        if self._applying or getattr(self, "_resetting", False):
            return
        self._resetting = True
        self._set_actions_sensitive(False)

        def run_reset():
            ok, msg = settings_module.factory_reset()
            svc_enabled = settings_module.is_service_enabled()
            GLib.idle_add(self._on_factory_reset_done, ok, msg, svc_enabled)

        threading.Thread(target=run_reset, daemon=True).start()

    def _on_factory_reset_done(self, ok: bool, msg: str, svc_enabled: bool) -> bool:
        self._resetting = False
        self._set_actions_sensitive(True)

        if ok:
            self.pending_settings.clear()
            self.applied_settings.clear()
            self.ui_settings = {
                "theme": "default",
                "color_scheme": "dark",
                "auto_switch": False,
                "ac_profile": "",
                "battery_profile": "",
                "sidebar_expanded": ["Tuning"],
            }
            self._save_ui_settings()

            if hasattr(self, "reset_sidebar_expanded"):
                self.reset_sidebar_expanded()
            if hasattr(self, "sidebar_search") and self.sidebar_search:
                self.sidebar_search.set_text("")

            action = self.lookup_action("theme-color")
            if action:
                action.change_state(GLib.Variant.new_string("default"))

            action_scheme = self.lookup_action("color-scheme")
            if action_scheme:
                action_scheme.change_state(GLib.Variant.new_string("dark"))

            if hasattr(self, "switch_startup") and self.switch_startup:
                self._toggling_startup = True
                self.switch_startup.set_active(svc_enabled)
                self._toggling_startup = False

            if hasattr(self, "switch_auto") and self.switch_auto:
                self.switch_auto.set_active(False)

            self._load_pending_settings_to_ui()

            if hasattr(self, "refresh_profiles"):
                self.refresh_profiles()
            if hasattr(self, "update_automation_dropdowns"):
                self.update_automation_dropdowns()

            self._do_refresh_async()
            self._show_toast("Factory reset complete. Settings reverted.", is_error=False)
        else:
            self._show_toast(f"Reset failed: {msg}", is_error=True)
        return False


