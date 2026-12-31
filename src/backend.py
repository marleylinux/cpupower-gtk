#!/usr/bin/env python3
"""Backend CPU controller interface for cpupower-gtk"""
import os
import sys
if os.geteuid() == 0:
    sys.dont_write_bytecode = True
import re
import json
import logging
import shutil
import glob
import subprocess
import time
from settings import SYSTEM_CONFIG_FILES

log = logging.getLogger(__name__)

SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]+$")
GENERATED_CONFIG_MARKER = "# Generated automatically by cpupower-gtk"


def _is_safe_token(val: object) -> bool:
    """Return True if val is a non-empty safe identifier (no shell metacharacters)."""
    return isinstance(val, str) and bool(SAFE_TOKEN_RE.fullmatch(val))


def is_cpupower_installed() -> bool:
    """Check if cpupower command is installed on the system"""
    return shutil.which("cpupower") is not None


def get_cpu_capabilities() -> dict:
    """Read CPU scaling capabilities and limits from sysfs.

    EPP options are read from energy_performance_available_preferences and merged
    with the standard AMD/Intel list so non-performance choices stay available in
    the UI even when the current governor is 'performance' (which temporarily
    narrows sysfs to 'performance' only).
    """
    caps = {
        "scaling_driver": "Unknown",
        "governors": [],
        "current_governor": "",
        "epp_available": False,
        "epp_preferences": [],
        "current_epp": "",
        "epb_available": False,
        "current_epb": None,
        "cpuinfo_min": 0.0,
        "cpuinfo_max": 0.0,
        "scaling_min": 0.0,
        "scaling_max": 0.0,
        "policies": [],
        "boost_supported": False,
        "boost_active": False,
        # Detected vendor string ("amd" | "intel" | "")
        "cpu_vendor": "",
    }

    def read_sysfs(path: str) -> str:
        if os.path.exists(path):
            try:
                with open(path, "r") as f:
                    return f.read().strip()
            except Exception:
                pass
        return ""

    # ── Detect CPU vendor from /proc/cpuinfo ──────────────────────────────
    try:
        with open("/proc/cpuinfo", "r") as f:
            for line in f:
                if line.lower().startswith("vendor_id"):
                    vid = line.split(":", 1)[1].strip().lower()
                    if "amd" in vid:
                        caps["cpu_vendor"] = "amd"
                    elif "intel" in vid or "genuineintel" in vid:
                        caps["cpu_vendor"] = "intel"
                    break
    except Exception:
        pass

    # ── Fallback vendor detection from scaling driver name ─────────────────
    policy0 = "/sys/devices/system/cpu/cpufreq/policy0"
    if os.path.exists(policy0):
        driver = read_sysfs(f"{policy0}/scaling_driver")
        caps["scaling_driver"] = driver or "Unknown"
        if not caps["cpu_vendor"]:
            d = driver.lower()
            if "amd" in d:
                caps["cpu_vendor"] = "amd"
            elif "intel" in d:
                caps["cpu_vendor"] = "intel"

        govs = read_sysfs(f"{policy0}/scaling_available_governors")
        caps["governors"] = govs.split() if govs else []
        caps["current_governor"] = read_sysfs(f"{policy0}/scaling_governor")

        # ── EPP (Energy Performance Preference) ───────────────────────────
        # Only expose EPP when the kernel sysfs file exists.
        # We determine the available preferences depending on AMD/Intel vendor instructions
        # to ensure that if the current governor is 'performance' (which locks EPP to
        # 'performance'), the UI/backend still allows choosing other EPP options for
        # configuring profiles/presets that use other governors (like 'powersave').
        epp_path = f"{policy0}/energy_performance_preference"
        epp_avail_path = f"{policy0}/energy_performance_available_preferences"
        if os.path.exists(epp_path) and os.path.exists(epp_avail_path):
            raw = read_sysfs(epp_avail_path)
            epps_list = raw.split() if raw else []
            if epps_list or os.path.exists(epp_path):
                caps["epp_available"] = True
                
                # Determine standard preferences depending on AMD/Intel vendor instructions
                if caps["cpu_vendor"] == "amd":
                    standard_preferences = ["performance", "balance_performance", "balance_power", "power"]
                elif caps["cpu_vendor"] == "intel":
                    standard_preferences = ["default", "performance", "balance_performance", "balance_power", "power"]
                else:
                    standard_preferences = ["default", "performance", "balance_performance", "balance_power", "power"]
                
                # Merge lists, preserving the order of standard_preferences first, then appending any other options
                merged = []
                for p in standard_preferences:
                    if p not in merged:
                        merged.append(p)
                for p in epps_list:
                    if p not in merged:
                        merged.append(p)
                
                caps["epp_preferences"] = merged
                caps["current_epp"] = read_sysfs(epp_path)

        # ── Frequencies (convert kHz → MHz) ──────────────────────────────
        def read_freq(path_dir: str, name: str) -> float:
            val = read_sysfs(f"{path_dir}/{name}")
            try:
                return float(val) / 1000.0 if val else 0.0
            except ValueError:
                return 0.0

        # Scan all cpufreq policies so hybrid CPUs (e.g. Zen 5/5c or Intel P/E)
        # report the full hardware and scaling min/max range regardless of which core is policy0.
        policy_dirs = sorted(glob.glob("/sys/devices/system/cpu/cpufreq/policy*")) or [policy0]
        policies = []
        hw_mins = []
        hw_maxs = []
        sc_mins = []
        sc_maxs = []
        for d in policy_dirs:
            p_hw_min = read_freq(d, "cpuinfo_min_freq")
            p_hw_max = read_freq(d, "cpuinfo_max_freq")
            p_sc_min = read_freq(d, "scaling_min_freq")
            p_sc_max = read_freq(d, "scaling_max_freq")
            if p_hw_min > 0.0:
                hw_mins.append(p_hw_min)
            if p_hw_max > 0.0:
                hw_maxs.append(p_hw_max)
            if p_sc_min > 0.0:
                sc_mins.append(p_sc_min)
            if p_sc_max > 0.0:
                sc_maxs.append(p_sc_max)
            if any(v > 0.0 for v in (p_hw_min, p_hw_max, p_sc_min, p_sc_max)):
                policies.append({
                    "cpuinfo_min": p_hw_min,
                    "cpuinfo_max": p_hw_max,
                    "scaling_min": p_sc_min,
                    "scaling_max": p_sc_max,
                })

        caps["policies"] = policies
        caps["cpuinfo_min"] = min(hw_mins) if hw_mins else read_freq(policy0, "cpuinfo_min_freq")
        caps["cpuinfo_max"] = max(hw_maxs) if hw_maxs else read_freq(policy0, "cpuinfo_max_freq")
        caps["scaling_min"] = min(sc_mins) if sc_mins else read_freq(policy0, "scaling_min_freq")
        caps["scaling_max"] = max(sc_maxs) if sc_maxs else read_freq(policy0, "scaling_max_freq")

    # ── EPB (Intel Energy Performance Bias — Intel-only sysfs node) ────────
    epb_path = "/sys/devices/system/cpu/cpu0/power/energy_perf_bias"
    if os.path.exists(epb_path):
        caps["epb_available"] = True
        try:
            val = read_sysfs(epb_path)
            if val.isdigit():
                caps["current_epb"] = int(val)
        except Exception:
            pass

    # ── Boost (AMD cpufreq boost, per-policy boost, or Intel no_turbo) ─────
    boost_path = "/sys/devices/system/cpu/cpufreq/boost"
    policy_boost_path = "/sys/devices/system/cpu/cpufreq/policy0/boost"
    no_turbo_path = "/sys/devices/system/cpu/intel_pstate/no_turbo"
    if os.path.exists(boost_path):
        caps["boost_supported"] = True
        caps["boost_active"] = (read_sysfs(boost_path) == "1")
    elif os.path.exists(policy_boost_path):
        caps["boost_supported"] = True
        caps["boost_active"] = (read_sysfs(policy_boost_path) == "1")
    elif os.path.exists(no_turbo_path):
        caps["boost_supported"] = True
        caps["boost_active"] = (read_sysfs(no_turbo_path) == "0")

    return caps


def _is_cpu_offline(path: str) -> bool:
    """Return True if path belongs to a CPU core explicitly marked offline in sysfs."""
    m = re.match(r"^(/sys/devices/system/cpu/cpu\d+)/", path)
    if not m:
        return False
    online_path = f"{m.group(1)}/online"
    if os.path.exists(online_path):
        try:
            with open(online_path, "r") as f:
                return f.read().strip() == "0"
        except Exception:
            pass
    return False


def _direct_write(pattern: str, data: str) -> bool:
    """Directly write data to all online files matching pattern (requires root).
    Returns True only if at least one file was found and every online target succeeded.
    """
    try:
        paths = sorted(glob.glob(pattern))
        if not paths:
            return False

        wrote_any = False
        all_success = True
        for path in paths:
            if _is_cpu_offline(path):
                continue
            wrote_any = True
            if not _write_single(path, data):
                all_success = False
        return wrote_any and all_success
    except Exception:
        return False


def _write_single(path: str, data: str) -> bool:
    """Write data directly to a single known sysfs file (no glob, requires root).
    Use this instead of _direct_write when the path is a concrete file, not a pattern.
    """
    try:
        success = False
        for _ in range(5):
            try:
                with open(path, "w") as f:
                    f.write(data.strip() + "\n")
                success = True
                break
            except OSError as e:
                if getattr(e, 'errno', None) == 16:  # EBUSY
                    time.sleep(0.1)
                    continue
                break
            except Exception:
                break
        return success
    except Exception:
        return False


def parse_freq_to_mhz(v: str) -> float | None:
    """Parse custom frequency string (e.g. 2GHz, 2000MHz, 2000000kHz) to MHz float"""
    m = re.match(r"^([\d\.]+)\s*(Hz|kHz|MHz|GHz|THz)?$", v.strip(), re.IGNORECASE)
    if not m:
        return None
    val = float(m.group(1))
    unit = (m.group(2) or "kHz").lower()
    if unit == "hz":
        return val / 1000000.0
    elif unit == "khz":
        return val / 1000.0
    elif unit == "mhz":
        return val
    elif unit == "ghz":
        return val * 1000.0
    elif unit == "thz":
        return val * 1000000.0
    return val / 1000.0


def parse_cpupower_config(path: str) -> dict:
    """Parse bash-style cpupower configuration variables into settings dict"""
    settings = {}
    if not os.path.exists(path):
        return settings
    try:
        with open(path, "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    k = k.strip().upper()
                    v = v.strip().strip("'\"")
                    if k == "GOVERNOR":
                        settings["governor"] = v
                    elif k == "MIN_FREQ":
                        val = parse_freq_to_mhz(v)
                        if val is not None:
                            settings["min_freq"] = val
                    elif k == "MAX_FREQ":
                        val = parse_freq_to_mhz(v)
                        if val is not None:
                            settings["max_freq"] = val
                    elif k == "FREQ":
                        val = parse_freq_to_mhz(v)
                        if val is not None:
                            settings["fixed_freq"] = val
                            settings["use_fixed_freq"] = True
                    elif k == "EPP":
                        settings["epp"] = v
                    elif k == "PERF_BIAS":
                        try:
                            settings["epb"] = int(v)
                        except ValueError:
                            pass
                    elif k == "BOOST":
                        settings["boost"] = (v == "1" or v.lower() == "true")
    except Exception as e:
        log.error("Failed to parse config %s: %s", path, e)
    return settings


def write_cpupower_config(settings: dict) -> None:
    """Write configuration settings to the official cpupower.service config files.

    The generated file follows the same bash variable format as the upstream
    cpupower-service.conf / /etc/default/cpupower so the official
    cpupower.service systemd unit can read it directly at boot.
    """
    lines = [
        "# Configuration file for cpupower.service",
        GENERATED_CONFIG_MARKER,
        "# Do not edit by hand — use cpupower-gtk to make changes.",
        "",
    ]

    gov = settings.get("governor")
    if gov and _is_safe_token(gov):
        lines.append(f"GOVERNOR='{gov}'")

    use_fixed = settings.get("use_fixed_freq", False)
    fixed_freq = settings.get("fixed_freq")

    # Check if we should emulate fixed frequency using min/max bounds
    # (required for active EPP drivers like amd-pstate-epp/intel_pstate that don't support the userspace governor)
    emulate_fixed = False
    if use_fixed and fixed_freq is not None:
        caps = get_cpu_capabilities()
        if "userspace" not in caps.get("governors", []):
            emulate_fixed = True

    if use_fixed and fixed_freq is not None and not emulate_fixed:
        lines.append(f"FREQ='{int(float(fixed_freq) * 1000)}kHz'")
    else:
        if emulate_fixed:
            fixed_khz = int(float(fixed_freq) * 1000)
            lines.append(f"MIN_FREQ='{fixed_khz}kHz'")
            lines.append(f"MAX_FREQ='{fixed_khz}kHz'")
        else:
            min_freq = settings.get("min_freq")
            if min_freq is not None:
                lines.append(f"MIN_FREQ='{int(float(min_freq) * 1000)}kHz'")

            max_freq = settings.get("max_freq")
            if max_freq is not None:
                lines.append(f"MAX_FREQ='{int(float(max_freq) * 1000)}kHz'")

    # EPP — Energy Performance Preference (AMD amd-pstate-epp / Intel HWP).
    # Skip writing non-performance EPP when governor is 'performance' so the
    # upstream cpupower.service script doesn't fail with EINVAL on boot.
    epp = settings.get("epp")
    if epp and _is_safe_token(epp) and not (gov == "performance" and epp != "performance"):
        lines.append(f"EPP='{epp}'")

    # PERF_BIAS — Intel-only energy/performance bias register (0-15)
    epb = settings.get("epb")
    if epb is not None:
        lines.append(f"PERF_BIAS='{int(epb)}'")

    boost = settings.get("boost")
    if boost is not None:
        lines.append(f"BOOST='{1 if boost else 0}'")

    content = "\n".join(lines) + "\n"

    for path in SYSTEM_CONFIG_FILES:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp_path = f"{path}.tmp"
            with open(tmp_path, "w") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, path)
            log.info("Wrote system settings to %s", path)
        except Exception as e:
            log.error("Failed to write system settings to %s: %s", path, e)


OWNER_FILE = "/etc/cpupower-gtk/owner"


def _record_authorized_owner() -> None:
    """Record the Polkit/sudo admin UID so boot/wake only trusts that user's config."""
    uid_str = os.environ.get("PKEXEC_UID")
    if not uid_str:
        sudo_user = os.environ.get("SUDO_USER")
        if sudo_user:
            try:
                import pwd
                uid_str = str(pwd.getpwnam(sudo_user).pw_uid)
            except Exception:
                return
    if not uid_str or not uid_str.isdigit():
        return
    try:
        os.makedirs(os.path.dirname(OWNER_FILE), exist_ok=True)
        tmp_path = f"{OWNER_FILE}.tmp"
        with open(tmp_path, "w") as f:
            f.write(uid_str + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, OWNER_FILE)
    except Exception as e:
        log.warning("Failed to record authorized owner UID: %s", e)


def _get_trusted_user_homes() -> list[str]:
    """Return home directories trusted for boot/wake settings restoration.

    Prefers the UID recorded during a Polkit-authorized save (/etc/cpupower-gtk/owner),
    falling back to admin-group accounts (wheel/sudo/adm) so unprivileged users on a
    multi-user machine cannot inject root boot/wake settings.
    """
    import grp
    import pwd

    candidates: list[str] = []

    # 1. Interactive sudo/pkexec caller if present
    for env_key in ("PKEXEC_UID", "SUDO_USER"):
        val = os.environ.get(env_key)
        if val:
            try:
                entry = pwd.getpwuid(int(val)) if val.isdigit() else pwd.getpwnam(val)
                if entry.pw_dir not in candidates:
                    candidates.append(entry.pw_dir)
            except Exception:
                pass

    # 2. Root-owned recorded owner UID from the last Polkit-authorized save
    if os.path.exists(OWNER_FILE):
        try:
            st = os.stat(OWNER_FILE)
            if st.st_uid == 0:
                with open(OWNER_FILE, "r") as f:
                    uid_txt = f.read().strip()
                if uid_txt.isdigit():
                    entry = pwd.getpwuid(int(uid_txt))
                    if entry.pw_dir not in candidates:
                        candidates.append(entry.pw_dir)
                    return candidates
        except Exception as e:
            log.warning("Failed to read %s: %s", OWNER_FILE, e)

    # 3. Fallback (before first save): only human accounts in admin groups
    admin_users: set[str] = set()
    for grp_name in ("wheel", "sudo", "adm"):
        try:
            admin_users.update(grp.getgrnam(grp_name).gr_mem)
        except KeyError:
            pass

    for entry in pwd.getpwall():
        if 1000 <= entry.pw_uid < 60000 and entry.pw_name in admin_users:
            if entry.pw_dir not in candidates:
                candidates.append(entry.pw_dir)

    return candidates


def apply_settings(settings: dict, save: bool = True) -> tuple[bool, str]:
    """Apply power configuration. Must be run as root (normally via pkexec)"""
    if os.geteuid() != 0:
        return False, "Permission denied: must be run as root."

    if not settings:
        return False, "No settings to apply."

    caps = get_cpu_capabilities()

    # Validate governor and EPP tokens before touching hardware or writing system configs
    raw_gov = settings.get("governor")
    if raw_gov is not None and raw_gov != "":
        if not _is_safe_token(raw_gov):
            return False, f"Invalid governor value: '{raw_gov}'."
        if caps["governors"] and raw_gov not in caps["governors"]:
            return False, (
                f"Governor '{raw_gov}' is not supported on this system. "
                f"Available: {', '.join(caps['governors'])}"
            )

    raw_epp = settings.get("epp")
    if raw_epp is not None and raw_epp != "":
        if not _is_safe_token(raw_epp):
            return False, f"Invalid EPP value: '{raw_epp}'."

    # Validate numeric fields before touching hardware or writing system configs
    for freq_key in ("fixed_freq", "min_freq", "max_freq"):
        raw_val = settings.get(freq_key)
        if raw_val is not None:
            try:
                parsed_freq = float(raw_val)
                if parsed_freq <= 0.0:
                    return False, f"Invalid {freq_key} value: '{raw_val}'."
            except (TypeError, ValueError):
                return False, f"Invalid {freq_key} value: '{raw_val}'."

    raw_epb = settings.get("epb")
    if raw_epb is not None:
        try:
            parsed_epb = int(raw_epb)
            if not (0 <= parsed_epb <= 15):
                return False, f"Invalid EPB value: '{raw_epb}' (must be 0 to 15)."
        except (TypeError, ValueError):
            return False, f"Invalid EPB value: '{raw_epb}'."

    # 1. Apply Governor, min frequency, max frequency, or fixed frequency
    cpupower_args = []
    
    use_fixed = settings.get("use_fixed_freq", False)
    fixed_freq = settings.get("fixed_freq")
    
    # Check if we should emulate fixed frequency using min/max bounds
    # (required for active EPP drivers like amd-pstate-epp/intel_pstate that don't support the userspace governor)
    emulate_fixed = False
    if use_fixed and fixed_freq is not None:
        if "userspace" not in caps.get("governors", []):
            emulate_fixed = True
    
    if use_fixed and fixed_freq is not None and not emulate_fixed:
        fixed_freq_val = float(fixed_freq)
        if caps["cpuinfo_max"] > 0:
            fixed_freq_val = max(caps["cpuinfo_min"], min(caps["cpuinfo_max"], fixed_freq_val))
        cpupower_args = ["-f", f"{int(fixed_freq_val * 1000)}kHz"]
    else:
        if emulate_fixed:
            fixed_freq_val = float(fixed_freq)
            if caps["cpuinfo_max"] > 0:
                fixed_freq_val = max(caps["cpuinfo_min"], min(caps["cpuinfo_max"], fixed_freq_val))
            min_freq_val = fixed_freq_val
            max_freq_val = fixed_freq_val
            
            cpupower_args = [
                "-d", f"{int(min_freq_val * 1000)}kHz",
                "-u", f"{int(max_freq_val * 1000)}kHz"
            ]
            governor = settings.get("governor")
            if governor and governor in caps["governors"]:
                cpupower_args += ["-g", governor]
        else:
            governor = settings.get("governor")
            if governor and governor in caps["governors"]:
                cpupower_args += ["-g", governor]

            # Min freq: if specified, use it. If not, reset to cpuinfo_min (hardware default)
            min_freq = settings.get("min_freq")
            if min_freq is not None:
                min_freq_val = float(min_freq)
            else:
                min_freq_val = caps["cpuinfo_min"]
            if min_freq_val > 0.0:
                cpupower_args += ["-d", f"{int(min_freq_val * 1000)}kHz"]

            # Max freq: if specified, use it. If not, reset to cpuinfo_max (hardware default)
            max_freq = settings.get("max_freq")
            if max_freq is not None:
                max_freq_val = float(max_freq)
            else:
                max_freq_val = caps["cpuinfo_max"]
            if max_freq_val > 0.0:
                cpupower_args += ["-u", f"{int(max_freq_val * 1000)}kHz"]

    cpupower_ok = True
    cpupower_msg = ""
    if cpupower_args:
        cmd = ["cpupower", "frequency-set"] + cpupower_args
        print(f"[cpupower-gtk] Executing: {' '.join(cmd)}")
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if res.returncode != 0:
                cpupower_ok = False
                cpupower_msg = (res.stderr or res.stdout or "cpupower frequency-set failed").strip()
                
                # Fallback to direct per-policy sysfs writes (handles EBUSY races and
                # clamps each policy to its own hardware min/max on hybrid CPUs)
                log.info("cpupower frequency-set failed. Falling back to direct sysfs writes.")
                policy_dirs = sorted(glob.glob("/sys/devices/system/cpu/cpufreq/policy*"))
                fallback_ok = bool(policy_dirs)

                for pdir in policy_dirs:
                    def _read_khz(fname: str) -> int:
                        try:
                            with open(f"{pdir}/{fname}", "r") as f:
                                return int(f.read().strip())
                        except Exception:
                            return 0

                    p_min = _read_khz("cpuinfo_min_freq")
                    p_max = _read_khz("cpuinfo_max_freq")

                    if use_fixed and fixed_freq is not None and not emulate_fixed:
                        target_khz = int(fixed_freq_val * 1000)
                        if p_min > 0 and p_max > 0:
                            target_khz = max(p_min, min(p_max, target_khz))
                        if not _write_single(f"{pdir}/scaling_governor", "userspace"):
                            fallback_ok = False
                        elif not _write_single(f"{pdir}/scaling_setspeed", str(target_khz)):
                            fallback_ok = False
                    else:
                        if emulate_fixed:
                            target_min = int(fixed_freq_val * 1000)
                            target_max = int(fixed_freq_val * 1000)
                        else:
                            target_min = int(min_freq_val * 1000) if settings.get("min_freq") is not None else p_min
                            target_max = int(max_freq_val * 1000) if settings.get("max_freq") is not None else p_max

                        if p_min > 0 and p_max > 0:
                            if target_min > 0:
                                target_min = max(p_min, min(p_max, target_min))
                            if target_max > 0:
                                target_max = max(p_min, min(p_max, target_max))
                        if target_min > 0 and target_max > 0 and target_min > target_max:
                            target_min = target_max

                        # Write max first to raise ceiling if needed, then min, then max to lower ceiling
                        if target_max > 0:
                            _write_single(f"{pdir}/scaling_max_freq", str(target_max))
                        if target_min > 0:
                            if not _write_single(f"{pdir}/scaling_min_freq", str(target_min)):
                                fallback_ok = False
                        if target_max > 0:
                            if not _write_single(f"{pdir}/scaling_max_freq", str(target_max)):
                                fallback_ok = False

                        governor = settings.get("governor")
                        if governor and governor in caps["governors"]:
                            if not _write_single(f"{pdir}/scaling_governor", governor):
                                fallback_ok = False

                if fallback_ok:
                    cpupower_ok = True
                    cpupower_msg = ""
        except Exception as e:
            cpupower_ok = False
            cpupower_msg = str(e)

    # 2. Apply Boost
    boost_ok = True
    boost_msg = ""
    boost = settings.get("boost")
    if boost is not None and caps["boost_supported"]:
        boost_val = "1" if boost else "0"
        cmd = ["cpupower", "set", "--turbo-boost", boost_val]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            if res.returncode != 0:
                # Direct write fallback (global boost, per-policy boost, or Intel no_turbo)
                boost_path = "/sys/devices/system/cpu/cpufreq/boost"
                no_turbo_path = "/sys/devices/system/cpu/intel_pstate/no_turbo"
                if os.path.exists(boost_path):
                    if not _write_single(boost_path, boost_val):
                        boost_ok = False
                        boost_msg = "Failed to toggle AMD boost in sysfs."
                elif glob.glob("/sys/devices/system/cpu/cpufreq/policy*/boost"):
                    if not _direct_write("/sys/devices/system/cpu/cpufreq/policy*/boost", boost_val):
                        boost_ok = False
                        boost_msg = "Failed to toggle per-policy boost in sysfs."
                elif os.path.exists(no_turbo_path):
                    intel_boost_val = "0" if boost else "1"
                    if not _write_single(no_turbo_path, intel_boost_val):
                        boost_ok = False
                        boost_msg = "Failed to toggle Intel no_turbo in sysfs."
                else:
                    boost_ok = False
                    boost_msg = (res.stderr or res.stdout or "Failed to toggle CPU boost.").strip()
        except Exception as e:
            boost_ok = False
            boost_msg = str(e)

    # 3. Apply EPP (Energy Performance Preference)
    # Strategy:
    #   a. Write directly to all policy sysfs nodes (fastest and most reliable).
    #   b. If sysfs write fails, try cpupower set -e as a fallback.
    # The value MUST be present in epp_preferences (from sysfs) — the kernel
    # rejects unknown strings with EINVAL. We validate before touching hardware.
    epp_ok = True
    epp_msg = ""
    epp = settings.get("epp")
    if epp and caps["epp_available"]:
        # If the governor is performance (which locks EPP to performance),
        # skip applying any non-performance EPP values to prevent kernel EINVAL/EBUSY errors.
        gov_to_apply = settings.get("governor") or caps.get("current_governor", "")
        if gov_to_apply == "performance" and epp != "performance":
            log.info("EPP '%s' write skipped because governor is set to performance (which locks EPP to performance)", epp)
        else:
            # Validate against available values (guards against stale settings)
            available = caps.get("epp_preferences", [])
            if available and epp not in available:
                epp_ok = False
                epp_msg = (
                    f"EPP value '{epp}' is not supported on this system. "
                    f"Available: {', '.join(available)}"
                )
                log.warning("EPP write skipped: %s", epp_msg)
            else:
                # Primary: direct sysfs write (works on all kernels including those
                # where cpupower set -e is not implemented for amd-pstate-epp)
                epp_policy_pattern = "/sys/devices/system/cpu/cpufreq/policy*/energy_performance_preference"
                wrote_sysfs = _direct_write(epp_policy_pattern, epp)
                if not wrote_sysfs:
                    # Secondary fallback: per-cpu path
                    epp_cpu_pattern = "/sys/devices/system/cpu/cpu*/cpufreq/energy_performance_preference"
                    wrote_sysfs = _direct_write(epp_cpu_pattern, epp)

                if not wrote_sysfs:
                    # Last resort: cpupower set -e
                    try:
                        res = subprocess.run(
                            ["cpupower", "set", "-e", epp],
                            capture_output=True, text=True, timeout=5,
                        )
                        if res.returncode != 0:
                            epp_ok = False
                            epp_msg = (
                                f"Failed to set EPP '{epp}' via sysfs or cpupower. "
                                + (res.stderr or res.stdout or "").strip()
                            )
                    except Exception as e:
                        epp_ok = False
                        epp_msg = str(e)

    # 4. Apply EPB
    epb_ok = True
    epb_msg = ""
    epb = settings.get("epb")
    if epb is not None and caps["epb_available"]:
        epb_val = str(int(epb))
        cmd = ["cpupower", "set", "-b", epb_val]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            if res.returncode != 0:
                epb_pattern = "/sys/devices/system/cpu/cpu*/power/energy_perf_bias"
                if not _direct_write(epb_pattern, epb_val):
                    epb_ok = False
                    epb_msg = "Failed to write energy_perf_bias via sysfs."
        except Exception as e:
            epb_ok = False
            epb_msg = str(e)

    # Check overall status (all requested hardware controls must succeed)
    overall_ok = cpupower_ok and boost_ok and epp_ok and epb_ok
    if overall_ok:
        if save:
            write_cpupower_config(settings)
            _record_authorized_owner()
        return True, "Settings applied successfully."
    else:
        msgs = [m for m in (cpupower_msg, boost_msg, epp_msg, epb_msg) if m]
        return False, " | ".join(msgs) if msgs else "Failed to apply settings."


def get_preset_settings(preset: str, caps: dict) -> dict:
    """Generate settings dict for a given preset based on CPU capabilities"""
    settings = {}

    if preset == "power-saving":
        govs = caps.get("governors", [])
        if "powersave" in govs:
            settings["governor"] = "powersave"
        elif "conservative" in govs:
            settings["governor"] = "conservative"

        if caps.get("epp_available"):
            epps = caps.get("epp_preferences", [])
            if "power" in epps:
                settings["epp"] = "power"
            elif "balance_power" in epps:
                settings["epp"] = "balance_power"

        if caps.get("epb_available"):
            settings["epb"] = 15

        if caps.get("boost_supported"):
            settings["boost"] = False

    elif preset == "balanced":
        govs = caps.get("governors", [])
        if "schedutil" in govs:
            settings["governor"] = "schedutil"
        elif "ondemand" in govs:
            settings["governor"] = "ondemand"
        elif "powersave" in govs:
            settings["governor"] = "powersave"

        if caps.get("epp_available"):
            epps = caps.get("epp_preferences", [])
            if "balance_performance" in epps:
                settings["epp"] = "balance_performance"
            elif "default" in epps:
                settings["epp"] = "default"

        if caps.get("epb_available"):
            settings["epb"] = 6

        if caps.get("boost_supported"):
            settings["boost"] = True

    elif preset == "max-performance":
        govs = caps.get("governors", [])
        if "performance" in govs:
            settings["governor"] = "performance"

        if caps.get("epp_available"):
            epps = caps.get("epp_preferences", [])
            if "performance" in epps:
                settings["epp"] = "performance"

        if caps.get("epb_available"):
            settings["epb"] = 0

        if caps.get("boost_supported"):
            settings["boost"] = True

    return settings


def matches_live_hardware(caps: dict, target: dict, tol: float = 15.0) -> bool:
    """Return True if live CPU hardware state already matches target settings.

    When per policy limits are present in caps, each policy is compared against
    its own hardware clamped min/max bounds so hybrid CPUs do not false negative.
    """
    if not caps or not target:
        return False

    cur_gov = caps.get("current_governor", "")
    if target.get("governor") and cur_gov != target["governor"]:
        return False

    if caps.get("epp_available") and target.get("epp") and cur_gov != "performance":
        if caps.get("current_epp", "") != target["epp"]:
            return False

    if caps.get("epb_available") and target.get("epb") is not None:
        try:
            if caps.get("current_epb") != int(target["epb"]):
                return False
        except (TypeError, ValueError):
            return False

    if caps.get("boost_supported") and target.get("boost") is not None:
        if bool(caps.get("boost_active")) != bool(target["boost"]):
            return False

    use_fixed = bool(target.get("use_fixed_freq")) and target.get("fixed_freq") is not None
    emulate_fixed = use_fixed and ("userspace" not in caps.get("governors", []))

    try:
        fixed_val = float(target["fixed_freq"]) if use_fixed else None
        req_min = float(target["min_freq"]) if target.get("min_freq") is not None else None
        req_max = float(target["max_freq"]) if target.get("max_freq") is not None else None
    except (TypeError, ValueError):
        return False

    policies = caps.get("policies") or []
    if policies:
        for pol in policies:
            p_hw_min = float(pol.get("cpuinfo_min", 0.0))
            p_hw_max = float(pol.get("cpuinfo_max", 0.0))
            p_sc_min = float(pol.get("scaling_min", 0.0))
            p_sc_max = float(pol.get("scaling_max", 0.0))

            if use_fixed and fixed_val is not None:
                expected = fixed_val
                if p_hw_min > 0.0 and p_hw_max > 0.0:
                    expected = max(p_hw_min, min(p_hw_max, expected))
                if p_sc_max > 0.0 and abs(p_sc_max - expected) > tol:
                    return False
                if emulate_fixed and p_sc_min > 0.0 and abs(p_sc_min - expected) > tol:
                    return False
            else:
                expected_min = req_min if req_min is not None else p_hw_min
                expected_max = req_max if req_max is not None else p_hw_max
                if p_hw_min > 0.0 and p_hw_max > 0.0:
                    if expected_min > 0.0:
                        expected_min = max(p_hw_min, min(p_hw_max, expected_min))
                    if expected_max > 0.0:
                        expected_max = max(p_hw_min, min(p_hw_max, expected_max))
                if expected_min > 0.0 and expected_max > 0.0 and expected_min > expected_max:
                    expected_min = expected_max

                if expected_min > 0.0 and p_sc_min > 0.0 and abs(p_sc_min - expected_min) > tol:
                    return False
                skip_boost_max = (target.get("boost") is False) and (req_max is None)
                if not skip_boost_max and expected_max > 0.0 and p_sc_max > 0.0 and abs(p_sc_max - expected_max) > tol:
                    return False
        return True

    # Fallback when per policy bounds are not present
    cur_min = float(caps.get("scaling_min", 0.0))
    cur_max = float(caps.get("scaling_max", 0.0))
    if use_fixed and fixed_val is not None:
        if cur_max > 0.0 and abs(cur_max - fixed_val) > tol:
            return False
        if emulate_fixed and cur_min > 0.0 and abs(cur_min - fixed_val) > tol:
            return False
    else:
        expected_min = req_min if req_min is not None else float(caps.get("cpuinfo_min", 0.0))
        expected_max = req_max if req_max is not None else float(caps.get("cpuinfo_max", 0.0))
        if expected_min > 0.0 and cur_min > 0.0 and abs(cur_min - expected_min) > tol:
            return False
        skip_boost_max = (target.get("boost") is False) and (req_max is None)
        if not skip_boost_max and expected_max > 0.0 and cur_max > 0.0 and abs(cur_max - expected_max) > tol:
            return False

    return True


def _validate_user_config_path(config_path: str) -> tuple[bool, str]:
    """Ensure --apply-user-config only reads inside the invoking user's ~/.config/cpupower-gtk."""
    import pwd

    real_cfg = os.path.realpath(config_path)
    if not os.path.isfile(real_cfg):
        return False, f"Config path {config_path} does not exist."

    caller_home = None
    pkexec_uid = os.environ.get("PKEXEC_UID")
    sudo_user = os.environ.get("SUDO_USER")
    if pkexec_uid and pkexec_uid.isdigit():
        try:
            caller_home = pwd.getpwuid(int(pkexec_uid)).pw_dir
        except KeyError:
            return False, "Unable to resolve invoking user."
    elif sudo_user:
        try:
            caller_home = pwd.getpwnam(sudo_user).pw_dir
        except KeyError:
            return False, "Unable to resolve invoking user."

    if caller_home:
        allowed_dir = os.path.realpath(os.path.join(caller_home, ".config/cpupower-gtk"))
        try:
            if os.path.commonpath([real_cfg, allowed_dir]) != allowed_dir:
                return False, "Config path must be inside ~/.config/cpupower-gtk/."
        except ValueError:
            return False, "Config path must be inside ~/.config/cpupower-gtk/."

    return True, real_cfg


def _is_cpupower_gtk_generated(path: str) -> bool:
    """Return True if path contains the cpupower-gtk generated config marker."""
    try:
        with open(path, "r") as f:
            header = f.read(512)
        return GENERATED_CONFIG_MARKER in header
    except Exception:
        return False


if __name__ == "__main__":
    # Handle Boot / Sleep Apply — prefer user JSON/auto-switch (authoritative), fallback to bash config
    if len(sys.argv) > 1 and sys.argv[1] == "--apply-saved":
        logging.basicConfig(level=logging.INFO, format="[cpupower-gtk] %(levelname)s: %(message)s")
        settings = {}

        # 1. Try trusted user configurations first (recorded Polkit owner or admin group).
        candidates = _get_trusted_user_homes()

        caps = get_cpu_capabilities()
        for home in candidates:
            # Check for auto_switch configuration
            ui_config = os.path.join(home, ".config/cpupower-gtk/ui.json")
            if os.path.exists(ui_config):
                try:
                    with open(ui_config, "r") as f:
                        ui_settings = json.load(f)
                    if ui_settings.get("auto_switch", False):
                        import system
                        is_ac = system.is_on_ac_power()
                        profile_key = "ac_profile" if is_ac else "battery_profile"
                        profile_name = ui_settings.get(profile_key, "")
                        if profile_name:
                            if profile_name == "__power_saving__":
                                settings = get_preset_settings("power-saving", caps)
                                log.info("Auto-switch enabled: resolved to Power Saving preset (is_ac=%s)", is_ac)
                                break
                            elif profile_name == "__balanced__":
                                settings = get_preset_settings("balanced", caps)
                                log.info("Auto-switch enabled: resolved to Balanced preset (is_ac=%s)", is_ac)
                                break
                            elif profile_name == "__max_performance__":
                                settings = get_preset_settings("max-performance", caps)
                                log.info("Auto-switch enabled: resolved to Max Performance preset (is_ac=%s)", is_ac)
                                break
                            else:
                                profiles_path = os.path.join(home, ".config/cpupower-gtk/profiles.json")
                                if os.path.exists(profiles_path):
                                    with open(profiles_path, "r") as pf:
                                        profiles = json.load(pf)
                                    if profile_name in profiles:
                                        settings = profiles[profile_name]
                                        log.info("Auto-switch enabled: resolved to profile '%s' (is_ac=%s)", profile_name, is_ac)
                                        break
                except Exception as e:
                    log.warning("Failed to resolve auto-switch profile in %s: %s", home, e)

            # Fallback to standard settings.json
            path = os.path.join(home, ".config/cpupower-gtk/settings.json")
            if os.path.exists(path):
                try:
                    with open(path, "r") as f:
                        settings = json.load(f)
                    log.info("Loaded user settings from %s", path)
                    break
                except Exception as e:
                    log.warning("Failed to read user JSON settings in %s: %s", home, e)

        # 2. If no user config resolved, fall back to system bash config files
        if not settings:
            for path in SYSTEM_CONFIG_FILES:
                if os.path.exists(path):
                    settings = parse_cpupower_config(path)
                    if settings:
                        log.info("Loaded settings from bash config %s", path)
                        break

        if settings:
            ok, msg = apply_settings(settings, save=False)
            if ok:
                print("Successfully applied saved CPU power settings.")
                sys.exit(0)
            else:
                print(f"Failed to apply settings: {msg}", file=sys.stderr)
                sys.exit(1)
        else:
            print("No active cpupower config file variables resolved.", file=sys.stderr)
            sys.exit(0)

    # Handle Elevated Apply from User config path
    elif len(sys.argv) > 2 and sys.argv[1] == "--apply-user-config":
        user_config_path = sys.argv[2]
        save_to_system = "--no-save" not in sys.argv[3:]
        path_ok, resolved_or_err = _validate_user_config_path(user_config_path)
        if not path_ok:
            print(f"ERROR: {resolved_or_err}", file=sys.stderr)
            sys.exit(1)
        try:
            with open(resolved_or_err, "r") as f:
                settings = json.load(f)
            if not isinstance(settings, dict) or not settings:
                print("ERROR: Settings file is empty or invalid.", file=sys.stderr)
                sys.exit(1)
            ok, msg = apply_settings(settings, save=save_to_system)
            if ok:
                print(f"SUCCESS: {msg}")
                sys.exit(0)
            else:
                print(f"ERROR: {msg}", file=sys.stderr)
                sys.exit(1)
        except Exception as e:
            print(f"ERROR: Failed to apply user config: {e}", file=sys.stderr)
            sys.exit(1)
            
    # Handle system config wipe (called by factory reset via pkexec)
    elif len(sys.argv) > 1 and sys.argv[1] == "--wipe-system-config":
        # 1. Disable the cpupower systemd service first if enabled
        try:
            res_chk = subprocess.run(
                ["systemctl", "is-enabled", "cpupower.service"],
                capture_output=True, text=True
            )
            if res_chk.stdout.strip() in ("enabled", "enabled-runtime"):
                subprocess.run(["systemctl", "disable", "--now", "cpupower.service"], capture_output=True)
                print("[cpupower-gtk] Disabled cpupower.service successfully.")
        except Exception as e:
            print(f"WARNING: Failed to disable cpupower.service: {e}", file=sys.stderr)

        # 2. Wipe cpupower-gtk generated system config files and recorded owner file
        wiped = []
        for path in SYSTEM_CONFIG_FILES:
            if os.path.exists(path) and _is_cpupower_gtk_generated(path):
                try:
                    os.remove(path)
                    wiped.append(path)
                except Exception as e:
                    print(f"ERROR: Could not remove {path}: {e}", file=sys.stderr)
                    sys.exit(1)
        if os.path.exists(OWNER_FILE):
            try:
                os.remove(OWNER_FILE)
                wiped.append(OWNER_FILE)
            except Exception as e:
                print(f"ERROR: Could not remove {OWNER_FILE}: {e}", file=sys.stderr)
                sys.exit(1)
        try:
            owner_dir = os.path.dirname(OWNER_FILE)
            if os.path.isdir(owner_dir) and not os.listdir(owner_dir):
                os.rmdir(owner_dir)
        except Exception:
            pass
        if wiped:
            print(f"SUCCESS: Wiped system config files: {', '.join(wiped)}")
        else:
            print("SUCCESS: No system config files found to wipe.")
        sys.exit(0)

    else:
        print(
            "Usage: backend.py [--apply-saved "
            "| --apply-user-config <path> [--no-save] "
            "| --wipe-system-config]",
            file=sys.stderr
        )
        sys.exit(1)
