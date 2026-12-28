"""Offline port checks. Run from a Sunset Git checkout, with Python 3.11+ and Git."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile

import sunrise


class SunriseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = sunrise.read(sunrise.SOURCE / "horizon-mod.toml")
        cls.pin = tomllib.loads(sunrise.read(sunrise.PORT / "pin.toml"))

    def test_manifest_preserves_unrelated_hooks_and_late_modules(self):
        original = tomllib.loads(self.text)
        port = sunrise.manifest(self.text, self.pin)
        self.assertEqual(tomllib.loads(sunrise.encode(port)), port)
        self.assertEqual(port["version"], original["version"])
        self.assertEqual(port["id"], "sunset")
        src, dest = original["native"], port["native"]
        self.assertEqual(dest["sunrise"], self.pin["sunrise"])
        self.assertNotIn("horizon", dest)
        self.assertEqual(dest["mixins"], src["mixins"])
        self.assertEqual([row["id"] for row in dest["module"]],
                         [row["id"] for row in src["module"] if row["id"] not in self.pin["skip_modules"]])
        hooks = {row["id"]: row for row in dest["mixin"]}
        self.assertEqual(set(hooks), ({r["id"] for r in src["mixin"]} - set(self.pin["skip_mixins"]))
                         | {r["id"] for r in self.pin["extra"]})
        for row in src["mixin"]:
            key = row["id"]
            if key in self.pin["skip_mixins"] or key in self.pin["replace"]:
                continue
            expected = json.loads(sunrise.rename(json.dumps(row)))
            expected["target"] = self.pin["targets"].get(key, expected["target"])
            self.assertEqual(hooks[key], expected)
        self.assertNotIn("selector", hooks["screen_keys"])
        self.assertEqual(hooks["screen_keys"]["kind"], "RETURN")

    def test_rejects_stale_or_conflicting_pin(self):
        for change in ({"mixins": "0" * 40}, {"game": "0"},
                       {"targets": {"missing": "foo"}}, {"skip_mixins": ["screen_keys"]},
                       {"extra": [{"id": "screen_keys"}]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                sunrise.manifest(self.text, {**self.pin, **change})

    def test_wrong_sdk_or_missing_target_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build = {"commit": self.pin["sunrise"], "game": self.pin["game"]}
            mixins = {"rev": self.pin["mixins"], "patch": self.pin["mixins_patch_sha256"]}
            sunrise.write(root / "sdk.json", json.dumps({"build": build, "mixins": mixins}))
            sunrise.write(root / "build-data/functions.json", json.dumps({"build": build, "functions": {}}))
            native = {"mixin": [{"id": "sample", "target": "game::Game<'_>::tick"}]}
            with self.assertRaisesRegex(ValueError, "sample"):
                sunrise.check_sdk(root, self.pin, native)
            with self.assertRaisesRegex(ValueError, "wrong Sunrise SDK"):
                sunrise.check_sdk(root, {**self.pin, "mixins_patch_sha256": "0" * 64}, native)

    def test_plan_requires_this_revision_and_each_helper_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "plan.json"
            mod = {"id": "sunset", "version": "1", "native": {
                "sunrise": self.pin["sunrise"],
                "mixin": [{"id": "hook", "kind": "HEAD", "helper": "src/hook.rs"}],
            }}
            code = "fn hook() {}\n"
            sunrise.write(folder / "src/hook.rs", code)
            entry = {"mod_id": "sunset", "mod_version": "1", "injection_id": "hook",
                     "kind": "HEAD", "cancellable": False, "argument": None,
                     "bindings": [], "helper_source": code}
            inputs = {".horizon-revision": hashlib.sha256(self.pin["sunrise"].encode()).hexdigest()}

            def check(rows, hashes=inputs):
                sunrise.write(path, json.dumps({"inputs": hashes, "injections": rows}))
                sunrise.check_plan(path, mod, folder)

            check([entry, {**entry, "mod_id": "other"}])
            with self.assertRaisesRegex(ValueError, "another Sunrise revision"):
                check([entry], {})
            for rows in ([], [entry, entry], [{**entry, "helper_source": "different"}],
                         [{**entry, "kind": "RETURN"}], [{**entry, "bindings": [{"name": "old"}]}]):
                with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, "hook"):
                    check(rows)

    def test_archive_is_reproducible_and_only_contains_mod_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "Sunset port.smod"
            mod = sunrise.generate(archive)
            second = root / "second.smod"
            sunrise.generate(second)
            self.assertEqual(hashlib.sha256(archive.read_bytes()).digest(),
                             hashlib.sha256(second.read_bytes()).digest())
            with zipfile.ZipFile(archive) as z:
                files = set(z.namelist())
                self.assertIsNone(z.testzip())
                self.assertEqual(tomllib.loads(z.read("sunrise-mod.toml").decode()), mod)
                self.assertIn(self.pin["sunrise"][:12].encode(), z.read("src/game/debug.rs"))
                self.assertIn(b"aim::horizon_ticks(", z.read("src/game/aura.rs"))
                self.assertTrue({"Cargo.toml", "src/lib.rs", "LICENSE"} <= files)
                self.assertIn("sunrise-mod-api", tomllib.loads(z.read("Cargo.toml").decode())["dependencies"])
                self.assertTrue(any(f.endswith(".ttf") for f in files))
                self.assertFalse(any(b"\r\n" in z.read(f) for f in files
                                     if f.endswith((".rs", ".json", ".txt", ".toml"))))
                self.assertTrue(all(f.startswith(("src/", "assets/")) or
                                    f in ("Cargo.toml", "sunrise-mod.toml", "LICENSE") for f in files))
                self.assertNotIn("icon.png", files)
                self.assertFalse(any(f.endswith((".exe", ".dll", ".so", ".dylib", ".jar")) for f in files))
                for group, field in (("module", "source"), ("mixin", "helper")):
                    selected = {r[field] for r in mod["native"][group]}
                    directory = "src/game/" if group == "module" else "src/mixins/"
                    self.assertEqual({f for f in files if f.startswith(directory)}, selected)
                for path in ("src/client_brand.rs", "src/game/session.rs", "src/game/mod_rows.rs",
                             "src/game/client_spoofer.rs", "src/game/streamer_mode.rs",
                             "src/game/ore_sim_source.rs"):
                    self.assertNotIn(path, files)
                state = z.read("src/game/runtime_state.rs")
                self.assertNotIn(b"installed.remove", state)
                self.assertNotIn(b"sunset_session::hide", state)
            with self.assertRaisesRegex(ValueError, "already exists"):
                sunrise.generate(archive)
            self.assertEqual(sunrise.read(sunrise.SOURCE / "horizon-mod.toml"), self.text)

    def test_starling_and_android_targets_make_native_smods(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, label in (("starling", "Starling on Android"),
                                ("android", "compatible Android launchers")):
                with self.subTest(target=name):
                    archive = root / f"{name}.smod"
                    mod = sunrise.generate(archive, target=name)
                    self.assertIn(f"for {label}", mod["description"])
                    self.assertEqual(mod["id"], "sunset")
                    self.assertEqual(mod["native"]["game"], "26.3")
                    self.assertEqual(mod["native"]["sunrise"], self.pin["sunrise"])
                    self.assertNotIn("horizon", mod["native"])
                    target_data = tomllib.loads(sunrise.read(sunrise.PORT / "targets" / f"{name}.toml"))
                    self.assertEqual(target_data["platform"], "android")
                    self.assertEqual(target_data["format"], "smod")
                    with zipfile.ZipFile(archive) as z:
                        self.assertIsNone(z.testzip())
                        self.assertEqual(tomllib.loads(z.read("sunrise-mod.toml").decode()), mod)
                        names = set(z.namelist())
                        self.assertTrue({"sunrise-mod.toml", "Cargo.toml", "src/lib.rs", "LICENSE"} <= names)
                        self.assertIn("sunrise-mod-api", tomllib.loads(z.read("Cargo.toml").decode())["dependencies"])
                        self.assertTrue({"src/game/runtime.rs", "src/mixins/tick.rs"} <= names)
                        self.assertTrue(any(f.endswith(".ttf") for f in names))
                        self.assertFalse(any(f in names for f in ("horizon-mod.toml", "icon.png")))
                        self.assertNotIn(b"\r\n", z.read("sunrise-mod.toml"))
                    self.assertEqual(z.namelist(), sorted(z.namelist()))
            with self.assertRaisesRegex(ValueError, "writes a .smod"):
                sunrise.generate(root / "wrong.hmod", target="starling")

    def test_custom_hmod_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "android-hmod.toml"
            sunrise.write(path, "\n".join([
                'name = "Android .hmod"', 'applies_to = "Horizon Android"',
                'platform = "android"', 'format = "hmod"', "icon = false",
            ]) + "\n")
            archive = Path(tmp) / "custom.hmod"
            mod = sunrise.generate(archive, target=path)
            self.assertIn("for Horizon Android", mod["description"])
            with zipfile.ZipFile(archive) as z:
                self.assertIn("horizon-mod.toml", z.namelist())
                self.assertNotIn("sunrise-mod.toml", z.namelist())
            with self.assertRaisesRegex(ValueError, "only to .smod"):
                bad = Path(tmp) / "bad-hmod.toml"
                sunrise.write(bad, "\n".join([
                    'name = "Bad"', 'applies_to = "Bad"', 'platform = "android"', 'format = "hmod"',
                    'skip_modules = ["hud_list"]',
                ]) + "\n")
                sunrise.generate(Path(tmp) / "bad.hmod", target=bad)
            cli_archive = Path(tmp) / "cli.hmod"
            result = subprocess.run([sys.executable, str(Path(sunrise.__file__)), str(cli_archive), "--target", str(path)],
                                    capture_output=True, text=True, check=True)
            self.assertIn("for Android .hmod (Horizon .hmod)", result.stdout)
            self.assertTrue(cli_archive.is_file())
            with self.assertRaisesRegex(ValueError, "icon applies only to .smod"):
                bad_icon = Path(tmp) / "bad-icon.toml"
                sunrise.write(bad_icon, "\n".join([
                    'name = "Bad"', 'applies_to = "Bad"', 'platform = "android"', 'format = "hmod"', "icon = true",
                ]) + "\n")
                sunrise.load_target(bad_icon)

    def test_custom_target_file_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "my-launcher.toml"
            sunrise.write(path, "\n".join([
                'name = "My launcher"',
                'applies_to = "My Android launcher"',
                'platform = "android"',
                "icon = true",
                'skip_modules = ["hud_list"]',
                'skip_mixins = ["sort"]',
                'skip_sources = []',
            ]) + "\n")
            target = sunrise.load_target(path)
            mod = sunrise.manifest(self.text, self.pin, target)
            self.assertIn("for My Android launcher", mod["description"])
            self.assertNotIn("hud_list", {row["id"] for row in mod["native"]["module"]})
            self.assertNotIn("sort", {row["id"] for row in mod["native"]["mixin"]})
            archive = Path(tmp) / "custom.smod"
            sunrise.generate(archive, target=path)
            with zipfile.ZipFile(archive) as z:
                self.assertIn("icon.png", z.namelist())
                self.assertNotIn("src/game/hud_list.rs", z.namelist())
                self.assertNotIn("src/mixins/sort_hook.rs", z.namelist())
            for fields in ({"platform": "ios"}, {"format": "zip"}, {"name": ""}, {"unknown": 1},
                           {"skip_modules": ["hud_list", "hud_list"]},
                           {"skip_modules": ["no_such_module"]},
                           {"skip_mixins": ["screen_keys"]}):
                with self.subTest(fields=fields), self.assertRaises(ValueError):
                    bad = Path(tmp) / "bad.toml"
                    row = {"name": "Bad", "applies_to": "Bad", "platform": "android", **fields}
                    sunrise.write(bad, "\n".join(f"{key} = {sunrise.value(val)}" for key, val in row.items()) + "\n")
                    sunrise.manifest(self.text, self.pin, sunrise.load_target(bad))
            with self.assertRaisesRegex(ValueError, "unknown target"):
                sunrise.load_target("no-such-target")

    def test_never_generates_inside_source_trees(self):
        for root in (sunrise.PORT, sunrise.SOURCE):
            with self.subTest(root=root), self.assertRaisesRegex(ValueError, "outside"):
                sunrise.generate(root / "forbidden-output")


if __name__ == "__main__":
    unittest.main()
