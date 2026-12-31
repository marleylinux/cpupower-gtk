"""Settings management and system service configuration for cpupower-gtk"""
import os
import json
import shutil
import logging
import tempfile
import subprocess

log = logging.getLogger(__name__)

CONFIG_FILE = os.path.expanduser("~/.config/cpupower-gtk/settings.json")
PROFILES_FILE = os.path.expanduser("~/.config/cpupower-gtk/profiles.json")

# System official cpupower configuration paths
SYSTEM_CONFIG_FILES = [
    "/etc/default/cpupower-service.conf",
    "/etc/default/cpupower"
]


def _backup_corrupt_file(path: str) -> None:
    """Keep a copy of an unreadable config file before a later save overwrites it."""
    backup_path = f"{path}.corrupt"
    if not os.path.exists(backup_path):
        try:
            shutil.copy2(path, backup_path)
            log.warning("Backed up corrupted file to %s", backup_path)
        except Exception as e:
            log.warning("Could not back up corrupted file %s: %s", path, e)


def atomic_write_json(path: str, data: dict) -> bool:
    """Write JSON to a temp file in the same directory and atomically replace path."""
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(
            dir=parent,
            prefix=f".{os.path.basename(path)}.",
            suffix=".tmp",
        )
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
        return True
    except Exception as e:
        log.error("Failed to write %s: %s", path, e)
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        return False


def load_settings() -> dict:
    """Load settings from settings.json"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
            log.error("Unexpected settings format in %s", CONFIG_FILE)
            _backup_corrupt_file(CONFIG_FILE)
        except Exception as e:
            log.error("Failed to load settings: %s", e)
            _backup_corrupt_file(CONFIG_FILE)
    return {}


def save_settings(settings: dict) -> None:
    """Save settings to settings.json"""
    atomic_write_json(CONFIG_FILE, settings)


def is_service_enabled() -> bool:
    """Check if the system's official cpupower.service is enabled"""
    try:
        res = subprocess.run(
            ["systemctl", "is-enabled", "cpupower.service"],
            capture_output=True, text=True
        )
        return res.stdout.strip() in ("enabled", "enabled-runtime")
    except Exception:
        return False


def set_service_enabled(enabled: bool) -> tuple[bool, str]:
    """Enable or disable the system's official cpupower.service"""
    action = "enable" if enabled else "disable"
    cmd = ["systemctl", action, "--now", "cpupower.service"]
    try:
        # systemctl natively invokes polkit if run as a standard user
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            status = "enabled and started" if enabled else "disabled and stopped"
            return True, f"Official cpupower.service {status} successfully."
        else:
            err = res.stderr or res.stdout or ""
            return False, f"Failed to modify systemd service: {err.strip()}"
    except Exception as e:
        return False, f"Error controlling systemd service: {e}"


def factory_reset() -> tuple[bool, str]:
    """Delete all user configurations, profiles and system boot config"""
    # Wipe system config files first (requires root via pkexec).
    # Do not delete user configs if Polkit authorization is cancelled or fails.
    try:
        backend_path = "/usr/share/cpupower-gtk/backend.py"
        if not os.path.exists(backend_path):
            # Fall back to local dev path
            backend_path = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "backend.py"
            )
        res = subprocess.run(
            ["pkexec", backend_path, "--wipe-system-config"],
            capture_output=True, text=True
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "").strip()
            if res.returncode in (126, 127) and not err:
                return False, "Authorization cancelled."
            return False, f"Could not wipe system config: {err or 'Authorization failed.'}"
    except Exception as e:
        return False, f"Could not wipe system config: {e}"

    errors = []
    temp_profile = os.path.expanduser("~/.config/cpupower-gtk/temp_profile.json")
    for path in [CONFIG_FILE, PROFILES_FILE, temp_profile]:
        if os.path.exists(path):
            try:
                os.remove(path)
            except Exception as e:
                errors.append(f"Failed to delete {os.path.basename(path)}: {e}")

    if errors:
        return False, "\n".join(errors)
    return True, "Factory reset completed successfully."


def load_profiles() -> dict:
    """Load user profiles"""
    if os.path.exists(PROFILES_FILE):
        try:
            with open(PROFILES_FILE, "r") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
            log.error("Unexpected profiles format in %s", PROFILES_FILE)
            _backup_corrupt_file(PROFILES_FILE)
        except Exception as e:
            log.error("Failed to load profiles: %s", e)
            _backup_corrupt_file(PROFILES_FILE)
    return {}


def save_profiles(profiles: dict) -> None:
    """Save user profiles"""
    atomic_write_json(PROFILES_FILE, profiles)
