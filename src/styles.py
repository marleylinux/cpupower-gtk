"""CSS styles for cpupower-gtk UI (GTK 4.16+ / Libadwaita 1.6+ custom properties)"""

CSS = """
:root {
    --semantic-green: #30d158;
    --semantic-yellow: #ffd60a;
    --semantic-red: #ff3b30;
    --warning-red: #e01b24;

    /* Contrast-safe foreground variants (auto-adapt in light and dark mode) */
    --semantic-green-fg: oklab(from var(--semantic-green) var(--standalone-color-oklab));
    --semantic-yellow-fg: oklab(from var(--semantic-yellow) var(--standalone-color-oklab));
    --semantic-red-fg: oklab(from var(--semantic-red) var(--standalone-color-oklab));
    --warning-red-fg: oklab(from var(--warning-red) var(--standalone-color-oklab));

    --cpupower-sidebar-bg: color-mix(in srgb, var(--window-bg-color) 98%, var(--window-fg-color));

    /* Default badge palette fallbacks */
    --cpu-badge-fg: oklab(from #4cc9f0 var(--standalone-color-oklab));
    --cpu-badge-bg: color-mix(in srgb, #4cc9f0 12%, transparent);
    --cpu-badge-border: color-mix(in srgb, #4cc9f0 40%, transparent);

    --amd-badge-fg: oklab(from #ff3b30 var(--standalone-color-oklab));
    --amd-badge-bg: color-mix(in srgb, #ff3b30 15%, transparent);
    --amd-badge-border: color-mix(in srgb, #ff3b30 30%, transparent);

    --intel-badge-fg: oklab(from #007aff var(--standalone-color-oklab));
    --intel-badge-bg: color-mix(in srgb, #007aff 15%, transparent);
    --intel-badge-border: color-mix(in srgb, #007aff 30%, transparent);

    --system-badge-fg: var(--accent-color);
    --system-badge-bg: color-mix(in srgb, var(--accent-bg-color) 15%, transparent);
    --system-badge-border: color-mix(in srgb, var(--accent-bg-color) 30%, transparent);

    --live-badge-fg: var(--semantic-green-fg);
    --live-badge-bg: color-mix(in srgb, var(--semantic-green) 15%, transparent);
    --live-badge-border: color-mix(in srgb, var(--semantic-green) 30%, transparent);

    --energy-badge-fg: var(--semantic-green-fg);
    --energy-badge-bg: color-mix(in srgb, var(--semantic-green) 15%, transparent);
    --energy-badge-border: color-mix(in srgb, var(--semantic-green) 30%, transparent);

    --perf-badge-fg: oklab(from #ff9500 var(--standalone-color-oklab));
    --perf-badge-bg: color-mix(in srgb, #ff9500 15%, transparent);
    --perf-badge-border: color-mix(in srgb, #ff9500 30%, transparent);
}

/* ─── Window & Background ─────────────────────────────────── */
window.cpupower-win {
    background-color: var(--window-bg-color);
}

/* ─── Header bar ──────────────────────────────────────────── */
.main-header,
.sidebar-header {
    background-color: transparent;
    box-shadow: none;
    border-bottom: none;
}

.net-action-btn {
    padding: 4px 14px;
    font-size: 12px;
    font-weight: 700;
    background-color: color-mix(in srgb, var(--window-fg-color) 7%, transparent);
    border: 1px solid color-mix(in srgb, var(--window-fg-color) 10%, transparent);
    transition: all 0.2s ease;
}

.net-action-btn:hover {
    background-color: color-mix(in srgb, var(--accent-bg-color) 16%, transparent);
    border-color: color-mix(in srgb, var(--accent-bg-color) 35%, transparent);
    color: var(--accent-color);
}

/* ─── Dashboard Flat Aesthetics ────────────────────────────── */
.dashboard-group list,
.dashboard-group listbox,
.dashboard-group .boxed-list {
    background-color: transparent;
    border: none;
    box-shadow: none;
}

.dashboard-group row,
.dashboard-group listboxrow {
    background-color: transparent;
    border: none;
    box-shadow: none;
    padding: 0;
}

/* ─── Dashboard Hero Banner ───────────────────────────────── */
.hero-box {
    padding: 24px;
    margin-bottom: 16px;
    background: radial-gradient(
        circle at top center,
        color-mix(in srgb, var(--accent-bg-color) 18%, transparent) 0%,
        color-mix(in srgb, var(--accent-bg-color) 5%, transparent) 40%,
        transparent 100%
    );
    border-radius: 24px;
    border: 1px solid color-mix(in srgb, var(--accent-bg-color) 18%, transparent);
}

.hero-icon {
    color: var(--accent-color);
    -gtk-icon-shadow: 0 0 20px color-mix(in srgb, var(--accent-bg-color) 50%, transparent);
}

.hero-title {
    font-size: 30px;
    font-weight: 1000;
    letter-spacing: -1.2px;
    color: var(--window-fg-color);
    text-shadow: 0 2px 4px rgba(0, 0, 0, 0.15);
}

.hero-subtitle {
    font-size: 13px;
    font-weight: 700;
    color: color-mix(in srgb, var(--window-fg-color) 62%, transparent);
}

.hero-cpu-badge {
    background-color: color-mix(in srgb, var(--accent-bg-color) 12%, transparent);
    color: var(--accent-color);
    border: 1px solid color-mix(in srgb, var(--accent-bg-color) 28%, transparent);
    border-radius: 8px;
    padding: 2px 10px;
    font-weight: 900;
    font-size: 11px;
    margin-left: 8px;
}

@keyframes status-pulse {
    0% {
        background-color: color-mix(in srgb, var(--semantic-green) 20%, transparent);
        border-color: color-mix(in srgb, var(--semantic-green) 40%, transparent);
    }
    50% {
        background-color: color-mix(in srgb, var(--semantic-green) 40%, transparent);
        border-color: color-mix(in srgb, var(--semantic-green) 80%, transparent);
    }
    100% {
        background-color: color-mix(in srgb, var(--semantic-green) 20%, transparent);
        border-color: color-mix(in srgb, var(--semantic-green) 40%, transparent);
    }
}

.live-status-pill {
    background-color: color-mix(in srgb, var(--semantic-green) 20%, transparent);
    color: var(--semantic-green-fg);
    border: 1px solid color-mix(in srgb, var(--semantic-green) 40%, transparent);
    border-radius: 14px;
    padding: 4px 12px;
    font-size: 11px;
    font-weight: bold;
    letter-spacing: 0.5px;
    text-transform: uppercase;
}

/* ─── Category Section Headers ────────────────────────────── */
.section-title-box {
    margin-top: 24px;
    margin-bottom: 12px;
    padding: 0 4px;
}

.section-title-label {
    font-size: 15px;
    font-weight: bold;
    color: var(--window-fg-color);
}

.category-icon {
    color: var(--accent-color);
    margin-right: 8px;
    -gtk-icon-size: 18px;
}

/* ─── Monitor Cards ───────────────────────────────────────── */
.monitor-card {
    background-color: color-mix(in srgb, var(--window-fg-color) 3%, transparent);
    background-image: linear-gradient(
        145deg,
        color-mix(in srgb, var(--window-fg-color) 2%, transparent),
        transparent
    );
    border: 1px solid color-mix(in srgb, var(--window-fg-color) 10%, transparent);
    border-radius: 20px;
    padding: 16px;
    transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1);
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.04);
}

.monitor-card:hover {
    background-color: color-mix(in srgb, var(--window-fg-color) 6%, transparent);
    border-color: color-mix(in srgb, var(--accent-bg-color) 35%, transparent);
    transform: translateY(-4px);
    box-shadow: 0 8px 16px rgba(0, 0, 0, 0.08);
}

.monitor-name-label {
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.5px;
    text-transform: uppercase;
    color: color-mix(in srgb, var(--window-fg-color) 62%, transparent);
}

.monitor-limit-badge {
    font-size: 9.5px;
    font-weight: bold;
    color: var(--accent-color);
    background-color: color-mix(in srgb, var(--accent-bg-color) 12%, transparent);
    border: 1px solid color-mix(in srgb, var(--accent-bg-color) 25%, transparent);
    border-radius: 8px;
    padding: 2px 6px;
}

.monitor-limit-badge.bottleneck {
    background-color: color-mix(in srgb, var(--semantic-red) 20%, transparent);
    color: var(--semantic-red-fg);
    border-color: color-mix(in srgb, var(--semantic-red) 50%, transparent);
    animation: status-pulse 2s infinite cubic-bezier(0.4, 0, 0.2, 1);
}

.monitor-value-label {
    font-size: 24px;
    font-weight: 900;
    color: var(--accent-color);
    font-variant-numeric: tabular-nums;
}

.monitor-unit-label {
    font-size: 12px;
    font-weight: bold;
    color: color-mix(in srgb, var(--window-fg-color) 55%, transparent);
    margin-bottom: 3px;
}

.monitor-icon {
    color: color-mix(in srgb, var(--window-fg-color) 55%, transparent);
    margin-right: 6px;
    -gtk-icon-size: 16px;
}

/* ─── Usage Level Bars ────────────────────────────────────── */
progressbar.usage-bar {
    min-height: 8px;
    margin-top: 8px;
    margin-bottom: 4px;
}

progressbar.usage-bar trough {
    border-radius: 4px;
    background-color: color-mix(in srgb, var(--window-fg-color) 8%, transparent);
    min-height: 8px;
    border: none;
}

progressbar.usage-bar progress {
    border-radius: 4px;
    min-height: 8px;
    border: none;
    transition: background-color 0.4s ease;
}

progressbar.usage-bar.low progress {
    background-color: var(--semantic-green);
    box-shadow: 0 0 12px color-mix(in srgb, var(--semantic-green) 30%, transparent);
}

progressbar.usage-bar.medium progress {
    background-color: var(--semantic-yellow);
    box-shadow: 0 0 12px color-mix(in srgb, var(--semantic-yellow) 30%, transparent);
}

progressbar.usage-bar.high progress {
    background-color: var(--semantic-red);
    box-shadow: 0 0 12px color-mix(in srgb, var(--semantic-red) 30%, transparent);
}

progressbar.usage-bar.bottleneck progress {
    background-color: var(--semantic-red);
    box-shadow: 0 0 20px color-mix(in srgb, var(--semantic-red) 70%, transparent);
}

/* ─── Slider Rows (Frequency Page) ────────────────────────── */
.slider-row-item {
    border-radius: 16px;
    margin: 4px 0;
    padding: 4px;
    transition: background-color 0.2s ease;
}

.slider-row-item:hover {
    background-color: color-mix(in srgb, var(--window-fg-color) 3%, transparent);
}

.live-badge {
    background-color: color-mix(in srgb, var(--semantic-green) 15%, transparent);
    color: var(--semantic-green-fg);
    border: 1px solid color-mix(in srgb, var(--semantic-green) 32%, transparent);
    border-radius: 16px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 900;
    font-variant-numeric: tabular-nums;
}

.target-badge {
    background-color: color-mix(in srgb, var(--accent-bg-color) 12%, transparent);
    color: var(--accent-color);
    border: 1px solid color-mix(in srgb, var(--accent-bg-color) 30%, transparent);
    border-radius: 16px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 900;
    font-variant-numeric: tabular-nums;
}

/* ─── Setting Tags ────────────────────────────────────────── */
.tag-energy {
    background-color: var(--energy-badge-bg);
    color: var(--energy-badge-fg);
    border: 1px solid var(--energy-badge-border);
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 900;
}

.tag-performance {
    background-color: var(--perf-badge-bg);
    color: var(--perf-badge-fg);
    border: 1px solid var(--perf-badge-border);
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 900;
}

.tag-system {
    background-color: var(--system-badge-bg);
    color: var(--system-badge-fg);
    border: 1px solid var(--system-badge-border);
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 900;
}

.monitor-tag-badge {
    font-size: 10px;
    font-weight: 900;
    border-radius: 6px;
    padding: 3px 8px;
    text-transform: uppercase;
}

.tag-amd {
    background-color: var(--amd-badge-bg);
    color: var(--amd-badge-fg);
    border: 1px solid var(--amd-badge-border);
}

.tag-intel {
    background-color: var(--intel-badge-bg);
    color: var(--intel-badge-fg);
    border: 1px solid var(--intel-badge-border);
}

.tag-live {
    background-color: var(--live-badge-bg);
    color: var(--live-badge-fg);
    border: 1px solid var(--live-badge-border);
}

/* ─── Preset Buttons (Bottom Action Bar) ──────────────────── */
.preset-row {
    padding: 16px 24px;
    background-color: transparent;
    border: none;
}

.preset-btn {
    border-radius: 28px;
    padding: 10px 28px;
    font-weight: 900;
    font-size: 15px;
    transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1);
    min-height: 48px;
    border: 1px solid transparent;
}

.preset-btn:hover {
    transform: translateY(-4px);
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
}

.btn-power-saving {
    background-color: color-mix(in srgb, var(--semantic-green) 18%, transparent);
    color: var(--semantic-green-fg);
    border-color: color-mix(in srgb, var(--semantic-green) 40%, transparent);
}

.preset-btn.btn-power-saving:hover {
    background-color: color-mix(in srgb, var(--semantic-green) 30%, transparent);
    border-color: var(--semantic-green);
}

.btn-balance {
    background-color: color-mix(in srgb, var(--semantic-yellow) 18%, transparent);
    color: var(--semantic-yellow-fg);
    border-color: color-mix(in srgb, var(--semantic-yellow) 40%, transparent);
}

.preset-btn.btn-balance:hover {
    background-color: color-mix(in srgb, var(--semantic-yellow) 30%, transparent);
    border-color: var(--semantic-yellow);
}

.btn-max-performance {
    background-color: color-mix(in srgb, var(--semantic-red) 18%, transparent);
    color: var(--semantic-red-fg);
    border-color: color-mix(in srgb, var(--semantic-red) 40%, transparent);
}

.preset-btn.btn-max-performance:hover {
    background-color: color-mix(in srgb, var(--semantic-red) 30%, transparent);
    border-color: var(--semantic-red);
}

.preset-btn.active-profile {
    border-width: 2px;
    box-shadow: 0 0 20px color-mix(in srgb, var(--accent-bg-color) 32%, transparent);
}

/* ─── Apply Button ────────────────────────────────────────── */
.apply-btn {
    background-color: var(--accent-bg-color);
    color: var(--accent-fg-color);
    border-radius: 28px;
    padding: 10px 40px;
    font-weight: 900;
    font-size: 15px;
    min-height: 48px;
    transition: all 0.3s cubic-bezier(0.16, 1, 0.3, 1);
    box-shadow: 0 6px 16px color-mix(in srgb, var(--accent-bg-color) 35%, transparent);
}

.apply-btn:hover {
    background-color: color-mix(in srgb, var(--accent-bg-color) 85%, white);
    transform: translateY(-4px);
    box-shadow: 0 12px 28px color-mix(in srgb, var(--accent-bg-color) 50%, transparent);
}

/* ─── Navigation & Sidebar ────────────────────────────────── */
.sidebar-pane {
    background-color: var(--cpupower-sidebar-bg);
    border-right: 1px solid color-mix(in srgb, var(--window-fg-color) 6%, transparent);
}

.sidebar-search-wrap {
    padding: 4px 10px 8px 10px;
}

.sidebar-search-wrap entry {
    min-height: 32px;
    border-radius: 10px;
    font-size: 13px;
}

.sidebar-nav-list {
    padding: 2px 8px 8px 8px;
}

.sidebar-section-sep {
    background-color: color-mix(in srgb, var(--window-fg-color) 7%, transparent);
    margin: 6px 6px;
}

.sidebar-nav-btn,
.sidebar-cat-btn {
    border-radius: 10px;
    padding: 8px 10px;
    font-size: 13.5px;
    font-weight: 700;
    transition: all 0.2s ease;
}

.sidebar-nav-btn:hover,
.sidebar-cat-btn:hover {
    background-color: color-mix(in srgb, var(--window-fg-color) 5%, transparent);
}

.sidebar-nav-btn.active {
    background-color: color-mix(in srgb, var(--accent-bg-color) 14%, transparent);
    color: var(--accent-color);
}

.sidebar-nav-btn.active .sidebar-row-icon {
    color: var(--accent-color);
    opacity: 1.0;
}

.sidebar-row-icon {
    -gtk-icon-size: 18px;
    opacity: 0.78;
}

.sidebar-cat-btn {
    margin-top: 2px;
    color: color-mix(in srgb, var(--window-fg-color) 88%, transparent);
}

.sidebar-cat-btn.has-active {
    color: var(--accent-color);
}

.sidebar-cat-icon {
    -gtk-icon-size: 18px;
    color: var(--accent-color);
    opacity: 0.85;
}

.sidebar-cat-label {
    font-size: 13.5px;
    font-weight: 800;
}

.sidebar-cat-dot {
    min-width: 6px;
    min-height: 6px;
    border-radius: 50%;
    background-color: var(--accent-bg-color);
}

.sidebar-chevron {
    -gtk-icon-size: 14px;
    opacity: 0.55;
}

.sidebar-children-box {
    margin-left: 14px;
    padding-left: 8px;
    margin-top: 2px;
    margin-bottom: 4px;
    border-left: 1px solid color-mix(in srgb, var(--window-fg-color) 9%, transparent);
}

.sidebar-child-btn {
    padding: 6px 10px;
    font-size: 13px;
    font-weight: 600;
}

.sidebar-footer-sep {
    background-color: color-mix(in srgb, var(--window-fg-color) 7%, transparent);
    margin: 4px 12px;
}

.sidebar-pinned-btn {
    border-radius: 10px;
    margin: 4px 8px 10px 8px;
    padding: 8px 10px;
    font-size: 13.5px;
    font-weight: 700;
    transition: all 0.2s ease;
}

.sidebar-pinned-btn:hover {
    background-color: color-mix(in srgb, var(--window-fg-color) 5%, transparent);
}

.sidebar-pinned-btn.active {
    background-color: color-mix(in srgb, var(--accent-bg-color) 14%, transparent);
    color: var(--accent-color);
}

.sidebar-pinned-btn.active .sidebar-row-icon {
    color: var(--accent-color);
    opacity: 1.0;
}

.sidebar-count-pill {
    border-radius: 10px;
    padding: 1px 7px;
    font-size: 11px;
    font-weight: 800;
    font-variant-numeric: tabular-nums;
}

.sidebar-count-pill.info {
    background-color: color-mix(in srgb, var(--accent-bg-color) 16%, transparent);
    color: var(--accent-color);
    border: 1px solid color-mix(in srgb, var(--accent-bg-color) 32%, transparent);
}

.sidebar-count-pill.warn {
    background-color: color-mix(in srgb, var(--semantic-yellow) 18%, transparent);
    color: var(--semantic-yellow-fg);
    border: 1px solid color-mix(in srgb, var(--semantic-yellow) 36%, transparent);
}

.sidebar-count-pill.failed {
    background-color: color-mix(in srgb, var(--semantic-red) 18%, transparent);
    color: var(--semantic-red-fg);
    border: 1px solid color-mix(in srgb, var(--semantic-red) 38%, transparent);
}

/* ─── Diagnostics Warning Banner ─────────────────────────── */
.diagnostic-warning-row {
    background-color: color-mix(in srgb, var(--warning-red) 12%, transparent);
    border: 1px solid color-mix(in srgb, var(--warning-red) 35%, transparent);
    border-radius: 12px;
    padding: 16px;
    margin: 8px 0;
    transition: all 0.3s ease;
}

.diagnostic-warning-row label.title {
    color: var(--warning-red-fg);
    font-weight: 800;
    font-size: 16px;
}

.diagnostic-warning-row label.subtitle {
    color: color-mix(in srgb, var(--window-fg-color) 80%, transparent);
    font-size: 13px;
    margin-top: 4px;
}

/* ─── Slider Rows Custom Styling ──────────────────────────── */
.slider-row-flag {
    padding-bottom: 2px;
}

.slider-row-desc {
    opacity: 0.7;
}

/* ─── Step Jump Buttons (±100, ±500) ──────────────────────── */
.step-btn {
    font-size: 10px;
    font-weight: 900;
    letter-spacing: 0.2px;
    min-width: 34px;
    min-height: 26px;
    padding: 0 6px;
    border-radius: 13px;
    background-color: color-mix(in srgb, var(--window-fg-color) 5%, transparent);
    color: color-mix(in srgb, var(--window-fg-color) 62%, transparent);
    border: 1px solid color-mix(in srgb, var(--window-fg-color) 10%, transparent);
    transition: all 0.2s ease;
}

.step-btn:hover {
    background-color: color-mix(in srgb, var(--accent-bg-color) 12%, transparent);
    color: var(--accent-color);
    border-color: color-mix(in srgb, var(--accent-bg-color) 30%, transparent);
    opacity: 1.0;
}

.step-btn:active {
    background-color: color-mix(in srgb, var(--accent-bg-color) 20%, transparent);
}

/* ─── Adjustment Buttons (+/-) ────────────────────────────── */
.adj-btn {
    min-width: 32px;
    min-height: 32px;
    padding: 0;
    transition: all 0.2s ease;
    opacity: 0.7;
}

.adj-btn:hover {
    opacity: 1.0;
    background-color: color-mix(in srgb, var(--window-fg-color) 8%, transparent);
}

.cpu-badge {
    background-color: var(--cpu-badge-bg);
    color: var(--cpu-badge-fg);
    border: 1px solid var(--cpu-badge-border);
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 900;
}
"""
