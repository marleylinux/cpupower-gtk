"""Unit tests for pure Python backend logic in cpupower-gtk."""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import backend  # noqa: E402


class TestParseFreq(unittest.TestCase):
    def test_units(self):
        self.assertAlmostEqual(backend.parse_freq_to_mhz("2000000000Hz"), 2000.0)
        self.assertAlmostEqual(backend.parse_freq_to_mhz("2400000kHz"), 2400.0)
        self.assertAlmostEqual(backend.parse_freq_to_mhz("2400MHz"), 2400.0)
        self.assertAlmostEqual(backend.parse_freq_to_mhz("3.5GHz"), 3500.0)
        self.assertAlmostEqual(backend.parse_freq_to_mhz("0.004THz"), 4000.0)
        self.assertAlmostEqual(backend.parse_freq_to_mhz("1800000"), 1800.0)
        self.assertAlmostEqual(backend.parse_freq_to_mhz(" 2.25 ghz "), 2250.0)

    def test_invalid(self):
        self.assertIsNone(backend.parse_freq_to_mhz(""))
        self.assertIsNone(backend.parse_freq_to_mhz("fast"))
        self.assertIsNone(backend.parse_freq_to_mhz("2400RPM"))


class TestSafeToken(unittest.TestCase):
    def test_valid_tokens(self):
        for tok in ("powersave", "balance_performance", "amd-pstate-epp", "0", "performance"):
            self.assertTrue(backend._is_safe_token(tok), tok)

    def test_invalid_tokens(self):
        for tok in ("", "power save", "perf;rm -rf /", "$(id)", "a/b", None, 123):
            self.assertFalse(backend._is_safe_token(tok), repr(tok))


class TestParseAndWriteConfig(unittest.TestCase):
    def test_parse_uppercase_and_lowercase(self):
        with tempfile.TemporaryDirectory() as tmp:
            upper_path = os.path.join(tmp, "cpupower-service.conf")
            with open(upper_path, "w") as f:
                f.write(
                    "# comment\n"
                    "GOVERNOR='powersave'\n"
                    "MIN_FREQ='800000kHz'\n"
                    "MAX_FREQ='3600MHz'\n"
                    "EPP='balance_power'\n"
                    "PERF_BIAS='6'\n"
                    "BOOST='1'\n"
                )
            parsed = backend.parse_cpupower_config(upper_path)
            self.assertEqual(parsed["governor"], "powersave")
            self.assertAlmostEqual(parsed["min_freq"], 800.0)
            self.assertAlmostEqual(parsed["max_freq"], 3600.0)
            self.assertEqual(parsed["epp"], "balance_power")
            self.assertEqual(parsed["epb"], 6)
            self.assertTrue(parsed["boost"])

            lower_path = os.path.join(tmp, "cpupower")
            with open(lower_path, "w") as f:
                f.write(
                    "governor='schedutil'\n"
                    "min_freq='1.2GHz'\n"
                    "max_freq='4.2GHz'\n"
                    "perf_bias='15'\n"
                    "boost='0'\n"
                )
            parsed_lower = backend.parse_cpupower_config(lower_path)
            self.assertEqual(parsed_lower["governor"], "schedutil")
            self.assertAlmostEqual(parsed_lower["min_freq"], 1200.0)
            self.assertAlmostEqual(parsed_lower["max_freq"], 4200.0)
            self.assertEqual(parsed_lower["epb"], 15)
            self.assertFalse(parsed_lower["boost"])

    def test_write_handles_stringified_numbers_and_epp_skip(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, "cpupower-service.conf")
            with mock.patch.object(backend, "SYSTEM_CONFIG_FILES", [out_path]):
                backend.write_cpupower_config({
                    "governor": "performance",
                    "min_freq": "1200",
                    "max_freq": "4200.5",
                    "epp": "balance_power",
                    "epb": "4",
                    "boost": True,
                })
            with open(out_path, "r") as f:
                text = f.read()
            self.assertIn("GOVERNOR='performance'", text)
            self.assertIn("MIN_FREQ='1200000kHz'", text)
            self.assertIn("MAX_FREQ='4200500kHz'", text)
            self.assertIn("PERF_BIAS='4'", text)
            self.assertIn("BOOST='1'", text)
            self.assertNotIn("EPP=", text)

    def test_write_emulated_fixed_freq_with_string_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, "cpupower-service.conf")
            fake_caps = {"governors": ["powersave", "performance"]}
            with (
                mock.patch.object(backend, "SYSTEM_CONFIG_FILES", [out_path]),
                mock.patch.object(backend, "get_cpu_capabilities", return_value=fake_caps),
            ):
                backend.write_cpupower_config({
                    "governor": "powersave",
                    "use_fixed_freq": True,
                    "fixed_freq": "2800",
                })
            with open(out_path, "r") as f:
                text = f.read()
            self.assertIn("MIN_FREQ='2800000kHz'", text)
            self.assertIn("MAX_FREQ='2800000kHz'", text)
            self.assertNotIn("\nFREQ=", text)


class TestValidateUserConfigPath(unittest.TestCase):
    def test_allows_inside_config_dir_and_blocks_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_dir = os.path.join(tmp, ".config", "cpupower-gtk")
            os.makedirs(cfg_dir)
            good_file = os.path.join(cfg_dir, "temp_profile.json")
            outside_file = os.path.join(tmp, "outside.json")
            escape_link = os.path.join(cfg_dir, "link.json")
            for p in (good_file, outside_file):
                with open(p, "w") as f:
                    f.write("{}")
            os.symlink(outside_file, escape_link)

            fake_pw = SimpleNamespace(pw_dir=tmp)
            with (
                mock.patch.dict(os.environ, {"PKEXEC_UID": "1000"}, clear=True),
                mock.patch("pwd.getpwuid", return_value=fake_pw),
            ):
                ok, resolved = backend._validate_user_config_path(good_file)
                self.assertTrue(ok)
                self.assertEqual(resolved, os.path.realpath(good_file))

                ok_out, _ = backend._validate_user_config_path(outside_file)
                self.assertFalse(ok_out)

                ok_link, _ = backend._validate_user_config_path(escape_link)
                self.assertFalse(ok_link)

                ok_missing, _ = backend._validate_user_config_path(os.path.join(cfg_dir, "missing.json"))
                self.assertFalse(ok_missing)


class TestPresets(unittest.TestCase):
    def test_amd_epp_presets(self):
        caps = {
            "governors": ["powersave", "performance"],
            "epp_available": True,
            "epp_preferences": ["performance", "balance_performance", "balance_power", "power"],
            "epb_available": False,
            "boost_supported": True,
        }
        self.assertEqual(
            backend.get_preset_settings("power-saving", caps),
            {"governor": "powersave", "epp": "power", "boost": False},
        )
        self.assertEqual(
            backend.get_preset_settings("balanced", caps),
            {"governor": "powersave", "epp": "balance_performance", "boost": True},
        )
        self.assertEqual(
            backend.get_preset_settings("max-performance", caps),
            {"governor": "performance", "epp": "performance", "boost": True},
        )


class TestMatchesLiveHardware(unittest.TestCase):
    def _hybrid_caps(self, p_sc_min, p_sc_max, e_sc_min, e_sc_max, gov="powersave", epp="balance_performance"):
        return {
            "governors": ["powersave", "performance"],
            "current_governor": gov,
            "epp_available": True,
            "current_epp": epp,
            "epb_available": False,
            "boost_supported": True,
            "boost_active": True,
            "cpuinfo_min": 400.0,
            "cpuinfo_max": 5100.0,
            "scaling_min": min(p_sc_min, e_sc_min),
            "scaling_max": max(p_sc_max, e_sc_max),
            "policies": [
                {"cpuinfo_min": 400.0, "cpuinfo_max": 5100.0, "scaling_min": p_sc_min, "scaling_max": p_sc_max},
                {"cpuinfo_min": 400.0, "cpuinfo_max": 3300.0, "scaling_min": e_sc_min, "scaling_max": e_sc_max},
            ],
        }

    def test_hybrid_fixed_freq_above_ecore_ceiling_matches(self):
        caps = self._hybrid_caps(4000.0, 4000.0, 3300.0, 3300.0)
        target = {
            "governor": "powersave",
            "epp": "balance_performance",
            "boost": True,
            "use_fixed_freq": True,
            "fixed_freq": 4000.0,
        }
        self.assertTrue(backend.matches_live_hardware(caps, target))

    def test_hybrid_high_min_freq_above_ecore_ceiling_matches(self):
        caps = self._hybrid_caps(4000.0, 5100.0, 3300.0, 3300.0)
        target = {
            "governor": "powersave",
            "epp": "balance_performance",
            "boost": True,
            "min_freq": 4000.0,
            "use_fixed_freq": False,
        }
        self.assertTrue(backend.matches_live_hardware(caps, target))

    def test_hybrid_detects_real_drift_on_pcore_or_ecore(self):
        target = {
            "governor": "powersave",
            "epp": "balance_performance",
            "boost": True,
            "min_freq": 4000.0,
            "use_fixed_freq": False,
        }
        p_drifted = self._hybrid_caps(3500.0, 5100.0, 3300.0, 3300.0)
        self.assertFalse(backend.matches_live_hardware(p_drifted, target))

        e_drifted = self._hybrid_caps(4000.0, 5100.0, 2000.0, 3300.0)
        self.assertFalse(backend.matches_live_hardware(e_drifted, target))

    def test_performance_governor_ignores_non_performance_epp(self):
        caps = self._hybrid_caps(400.0, 5100.0, 400.0, 3300.0, gov="performance", epp="performance")
        target = {"governor": "performance", "epp": "balance_power", "boost": True}
        self.assertTrue(backend.matches_live_hardware(caps, target))

    def test_invalid_numbers_return_false(self):
        caps = self._hybrid_caps(400.0, 5100.0, 400.0, 3300.0)
        self.assertFalse(backend.matches_live_hardware(caps, {"min_freq": "not-a-number"}))


class TestApplySettingsValidation(unittest.TestCase):
    def test_rejects_bad_numeric_values_before_hardware_writes(self):
        fake_caps = {
            "governors": ["powersave", "performance"],
            "epp_available": True,
            "epp_preferences": ["performance", "balance_performance"],
            "epb_available": True,
            "boost_supported": True,
            "cpuinfo_min": 400.0,
            "cpuinfo_max": 5000.0,
        }
        with (
            mock.patch("os.geteuid", return_value=0),
            mock.patch.object(backend, "get_cpu_capabilities", return_value=fake_caps),
        ):
            ok, _ = backend.apply_settings({"min_freq": "abc"}, save=False)
            self.assertFalse(ok)
            ok, _ = backend.apply_settings({"max_freq": -100}, save=False)
            self.assertFalse(ok)
            ok, _ = backend.apply_settings({"epb": 20}, save=False)
            self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
