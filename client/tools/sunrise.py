#!/usr/bin/env python3
"""Generate a separate, source-only Sunset mod for the pinned Sunrise SDK and a target launcher."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib
import zipfile

CLIENT = Path(__file__).resolve().parents[1]
SOURCE = CLIENT / "sunset"
PORT = CLIENT / "sunrise"
TARGETS = PORT / "targets"
TARGET_KEYS = {"name", "applies_to", "platform", "format", "icon", "skip_modules", "skip_mixins", "skip_sources"}
PLATFORMS = {"desktop", "android"}
FORMATS = {"smod", "hmod"}

# Mixins whose targets are not marked replaceable in stock Sunrise/Starling, so they
# cannot be applied to a Horizon .hmod adopted by those launchers.  They rely on
# Horizon fork patches and are skipped for every .hmod target.
HMOD_SKIP_MIXINS = {'sent_look', 'portal_after', 'radial_fills', 'radial_turn', 'radial_draw', 'seedcracker_incoming_boundary', 'streamer_name_tag', 'mouse_key', 'pad_menu_frame', 'debug_chat_signed', 'liquid_pick', 'press', 'pad_pointer_screen', 'radial_available', 'radial_commit', 'pad_targets', 'click', 'pad_back', 'pad_typing_screen', 'wall_hit', 'sky_shown', 'streamer_boss_bars', 'pad_menu_button', 'mount_hearts', 'sort', 'client_brand', 'sort_draw', 'tab_marks_local', 'portal_before', 'swing-hand', 'pad_pointer_step', 'fake_pack', 'sort_press', 'vanish_connect', 'multitask_click', 'screen_keys', 'gui_move_incoming_boundary', 'mob_hit', 'pad_button', 'pad_osk', 'radial_narrate', 'chunk_packet', 'zoom-fov', 'settings', 'streamer_action_bar', 'reach', 'zoom-turn', 'screen_keys_after', 'screen_move', 'antibot_despawn', 'arm-pose', 'atmosphere_finish', 'block_outline_draw', 'chat_suggest_scroll', 'explode', 'gui_top', 'hand-item', 'hud', 'input_screen', 'menu_dark', 'mouse_after', 'mouse_before', 'place_recipe', 'profile_drop', 'rf_click', 'scoreboard', 'scoreboard_offset', 'sky_real', 'streamer_title', 'text', 'text_width', 'title', 'vanish_completions', 'water-tint', 'wheel', 'window_event', 'debug_chat', 'fog', 'menu_blur', 'overlay', 'particle-add', 'particle-push', 'patches', 'pause_dark', 'position_reminder', 'server_scan_config_channel', 'streamer_chat', 'sway', 'totem-pose', 'totem-tick'}

# Retarget fork-only mixins to the Starling modules where the same function is replaceable.
HMOD_MIXIN_RETARGET = {
    "horizon_client_input::input::modify_input": "sunrise_game_data::move_input::modify_input",
    "horizon_client_lib::clock::FixedStep::advance": "sunrise_sim::clock::FixedStep::advance",
    "horizon_client_lib::motion::MotionWorld<'_,'_,'_>::move_self": "sunrise_sim::motion::MotionWorld<'_,'_,'_>::move_self",
}


def read(path):
    return path.read_text(encoding="utf-8")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def rename(text):
    # Keep Sunset identifiers such as horizon_ticks and horizon_all intact.
    text = re.sub(r"\bhorizon_(?=\w+::|mod\b)", "sunrise_", text)
    return text.replace("crates/horizon-", "crates/sunrise-")


def rust(text):
    """Crate names and the nightly's explicit side and collision provider (Sunrise .smod target)."""
    text = rename(text).replace("horizon-lan", "sunrise-lan").replace("horizon-local", "sunrise-local")
    text = text.replace("horizon-mods/", "sunrise-mods/").replace(".horizon-mod-data/", ".sunrise-mod-data/")
    text = text.replace("game.player_entity_collisions()",
                        "game.entity_collisions(crate::game::collision_source::Mover::Player)")
    return text.replace("sunrise_client::motion::MotionWorld {\n",
                        "sunrise_client::motion::MotionWorld {\n            side: &game_side!(game),\n")


def rust_starling(text):
    """Starling-specific transformations on top of the base rust() pass."""
    text = rust(text)
    # Starling 0.9.x renamed the client game type to ClientGame and moved game modules into
    # the gameplay crate, so support modules now live under game_client.
    text = text.replace("use super::Game;", "use crate::game::ClientGame as Game;")
    text = text.replace("use super::{Game, Screen};",
                        "use crate::game::ClientGame as Game;\nuse sunrise_gameplay_common::game::Screen;")
    text = text.replace("super::Game", "crate::game::ClientGame")
    text = text.replace("super::Screen", "sunrise_gameplay_common::game::Screen")
    text = text.replace("super::State", "sunrise_gameplay_common::game::fishing_common::State")
    text = text.replace("super::Hit", "sunrise_gameplay_common::hit::Hit")
    text = text.replace("super::Dim", "sunrise_gameplay_common::game::Dim")
    text = text.replace("super::BlockEntity", "sunrise_level::containers::BlockEntity")
    text = text.replace("super::remote", "crate::game::client_side::remote_client")
    text = text.replace("super::agent", "crate::game::agent")
    text = text.replace("super::fishing::", "super::")
    text = text.replace("super::spear::", "super::")
    text = text.replace("crate::game::Game", "crate::game::ClientGame")
    text = text.replace("Game<'_>", "ClientGame<'_>")
    text = text.replace("crate::game::sunset_", "crate::game::game_client::sunset_")
    text = text.replace("crate::game::remote", "crate::game::client_side::remote_client")
    return text


def unique(rows, kind):
    ids = {r["id"] for r in rows}
    if len(ids) != len(rows):
        raise ValueError(f"duplicate {kind} id")
    return ids


def load_target(target="sunrise"):
    """Read a built-in target name or a TOML file describing another launcher."""
    given = Path(target)
    if given.is_file():
        path = given
    elif given.name == target and given.suffix == ".toml" and given.parent == Path("."):
        path = TARGETS / given
    else:
        path = TARGETS / f"{target}.toml"
    if not path.is_file():
        names = ", ".join(sorted(p.stem for p in TARGETS.glob("*.toml")))
        raise ValueError(f"unknown target {target!r}; use one of {names} or a target TOML file")
    row = tomllib.loads(read(path))
    unknown = set(row) - TARGET_KEYS
    if unknown:
        raise ValueError(f"unknown target fields in {path}: {sorted(unknown)}")
    for key in ("name", "applies_to"):
        if not isinstance(row.get(key), str) or not row[key].strip():
            raise ValueError(f"target {path} needs a nonempty {key}")
    if row.get("platform") not in PLATFORMS:
        raise ValueError(f"target {path} platform must be one of {sorted(PLATFORMS)}")
    if row.get("format", "smod") not in FORMATS:
        raise ValueError(f"target {path} format must be one of {sorted(FORMATS)}")
    if not isinstance(row.get("icon", False), bool):
        raise ValueError(f"target {path} icon must be true or false")
    for key in ("skip_modules", "skip_mixins", "skip_sources"):
        values = row.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
            raise ValueError(f"target {path} {key} must be a list of names")
        if len(values) != len(set(values)):
            raise ValueError(f"target {path} repeats a name in {key}")
        row[key] = values
    row["icon"] = row.get("icon", False)
    row["format"] = row.get("format", "smod")
    if row["format"] == "hmod" and row["icon"]:
        raise ValueError(f"target {path} icon applies only to .smod targets")
    return row


def manifest(text, pin, target=None):
    target = target or load_target("sunrise")
    mod = tomllib.loads(rename(text))
    mod["description"] = mod["description"].replace("for Horizon", f"for {target['applies_to']}")
    native = mod["native"]
    if native["game"] != pin["game"] or native["mixins"] != pin["mixins"]:
        raise ValueError("game or mixins pin changed, review the Sunrise port")
    del native["horizon"]
    native["sunrise"] = pin["sunrise"]

    modules = unique(native["module"], "module")
    hooks = unique(native["mixin"], "mixin")
    skipped = set(pin["skip_modules"]) | set(target["skip_modules"])
    edits = [*pin["skip_mixins"], *pin["targets"], *pin["replace"]]
    if len(edits) != len(set(edits)):
        raise ValueError("conflicting Sunrise mixin rules")
    skipped_hooks = set(pin["skip_mixins"]) | set(target["skip_mixins"])
    if set(target["skip_mixins"]) & (set(pin["targets"]) | set(pin["replace"])):
        raise ValueError("target skips a mixin that the Sunrise pin retargets")
    stale = (skipped - modules) | ((set(edits) | skipped_hooks) - hooks)
    if stale:
        raise ValueError(f"stale Sunrise rules: {sorted(stale)}")

    native["module"] = [row for row in native["module"] if row["id"] not in skipped]
    result = []
    for row in native["mixin"]:
        name = row["id"]
        if name in skipped_hooks:
            continue
        if name in pin["targets"]:
            row["target"] = pin["targets"][name]
        if name in pin["replace"]:
            row = {"id": name, "helper": row["helper"], **pin["replace"][name]}
        result.append(row)
    native["mixin"] = result + pin["extra"]
    unique(native["mixin"], "mixin")
    return mod


def value(item):
    # The native manifest uses strings, bools, integers, arrays and inline tables.
    if isinstance(item, dict):
        return "{ " + ", ".join(f"{key} = {value(v)}" for key, v in item.items()) + " }"
    if isinstance(item, list):
        return "[" + ", ".join(map(value, item)) + "]"
    if isinstance(item, (str, int)):
        return json.dumps(item, ensure_ascii=False)
    raise ValueError(f"unsupported manifest value {item!r}")


def encode(mod):
    def fields(table, exclude):
        return [f"{k} = {value(v)}" for k, v in table.items() if k not in exclude]

    native = mod["native"]
    lines = fields(mod, ("native",)) + ["", "[native]"] + fields(native, ("module", "mixin"))
    for kind in ("module", "mixin"):
        for row in native[kind]:
            lines.extend(["", f"[[native.{kind}]]", *fields(row, ())])
    text = "\n".join(lines) + "\n"
    if tomllib.loads(text) != mod:
        raise ValueError("manifest did not survive TOML round trip")
    return text


def check_sdk(sdk, pin, native):
    meta = json.loads(read(sdk / "sdk.json"))
    if (meta["build"]["commit"] != pin["sunrise"] or meta["build"]["game"] != pin["game"]
            or meta["mixins"]["rev"] != pin["mixins"] or meta["mixins"]["patch"] != pin["mixins_patch_sha256"]):
        raise ValueError("wrong Sunrise SDK, game or patched mixins tool")
    index = json.loads(read(sdk / "build-data/functions.json"))
    if index["build"]["commit"] != pin["sunrise"]:
        raise ValueError("function index belongs to another Sunrise build")
    missing = [row["id"] for row in native["mixin"]
               if re.sub(r"<[^>]+>", "", row["target"]) not in index["functions"]]
    if missing:
        raise ValueError(f"unresolved Sunrise mixins: {missing}")


def check_checkout(tree, pin, native):
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tree, text=True).strip()
    patch = tree / "tools/mixins/narrow-reference-rule.patch"
    if rev != pin["sunrise"] or hashlib.sha256(patch.read_bytes()).hexdigest() != pin["mixins_patch_sha256"]:
        raise ValueError("wrong Sunrise source revision or mixins patch")
    for file in {row["file"] for row in native["module"]}:
        if not (tree / file).is_file():
            raise ValueError(f"missing Sunrise module target: {file}")


def check_plan(path, mod, folder):
    """Match the transformer's function replacement plan to the generated helpers."""
    plan = json.loads(read(path))
    native = mod["native"]
    revision = hashlib.sha256(native["sunrise"].encode()).hexdigest()
    if plan["inputs"].get(".horizon-revision") != revision:
        raise ValueError("plan belongs to another Sunrise revision")
    expected = {row["id"]: row for row in native["mixin"]}
    # The SDK rewrites the targets to generated traits in sunrise_patched.
    # The mod ID, injection ID, helper and call contract survive that rewrite.
    for entry in plan["injections"]:
        if entry["mod_id"] != mod["id"]:
            continue
        name = entry["injection_id"]
        row = expected.pop(name, None)
        if row is None:
            raise ValueError(f"unexpected or duplicate planned injection: {name}")
        if (entry["mod_version"] != mod["version"] or entry["kind"] != row["kind"]
                or entry["bindings"] != row.get("bindings", [])
                or entry["cancellable"] != row.get("cancellable", False)
                or entry["argument"] != row.get("argument")
                or entry["helper_source"].replace("\r\n", "\n") != read(folder / row["helper"])):
            raise ValueError(f"stale planned injection: {name}")
    if expected:
        raise ValueError(f"missing planned injections: {sorted(expected)}")


def hmod_manifest(target):
    """The Horizon .hmod manifest, with the target launcher named in its description."""
    text = read(SOURCE / "horizon-mod.toml")
    if "for Horizon" in text:
        text = text.replace("for Horizon", f"for {target['applies_to']}")
    # Starling builds against Sunrise's crate layout and API names.  Rewrite those in the
    # manifest text (paths and mixin targets/bindings) while keeping the Horizon pin line, which
    # Starling's adoption step rewrites.
    text = text.replace("crates/horizon-", "crates/sunrise-")
    text = text.replace("horizon_client::", "sunrise_client::")
    for old, new in HMOD_MIXIN_RETARGET.items():
        text = text.replace(old, new)
    mod = tomllib.loads(text)
    if mod.get("id") != "sunset" or not isinstance(mod.get("native"), dict):
        raise ValueError("client/sunset is not Sunset's native .hmod package")
    # Apply the Sunrise pin's target/replace remapping so mixin targets point at replaceable
    # functions on Starling (mirrors the .smod manifest() path).  Extras are .smod-only.
    pin = tomllib.loads(read(PORT / "pin.toml"))
    native = mod["native"]
    result = []
    for row in native["mixin"]:
        name = row["id"]
        if name in HMOD_SKIP_MIXINS:
            continue
        if name in pin["targets"]:
            row["target"] = pin["targets"][name]
        if name in pin["replace"]:
            row = {"id": name, "helper": row["helper"], **pin["replace"][name]}
        result.append(row)
    native["mixin"] = result
    return mod


def stage_hmod(out, target):
    """Stage client/sunset as the flat Horizon .hmod package that Starling and Android ports load.

    The package is a Horizon mod on disk, but Starling 0.9.3 is built on Sunrise and its build
    service only accepts bundles that use Sunrise's crate names and API.  The adoption step that
    Starling runs on import rewrites crate names in source files and the Horizon pin, but not the
    module file paths or mixin targets in the manifest, and it does not fix APIs that changed
    between Horizon and Sunrise.  Apply those fixes here so the adopted mod compiles; the manifest
    keeps the Horizon pin line so adoption can rewrite it, and keeps the Horizon file name so
    adoption detects the package as a Horizon mod.
    """
    tracked = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "Cargo.toml", "horizon-mod.toml", "src", "assets"], cwd=SOURCE)
    files = sorted(name for name in tracked.decode("utf-8").split("\0") if name)
    if "horizon-mod.toml" not in files or "Cargo.toml" not in files or "src/lib.rs" not in files:
        raise ValueError("client/sunset is missing its .hmod manifest, Cargo.toml or src/lib.rs")
    for name in files:
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if name == "horizon-mod.toml":
            text = read(SOURCE / name).replace("\r\n", "\n")
            text = text.replace("for Horizon", f"for {target['applies_to']}")
            # Starling builds against Sunrise's crate layout, so point modules and mixins there.
            text = text.replace("crates/horizon-", "crates/sunrise-")
            text = text.replace("horizon_client::", "sunrise_client::")
            for old, new in HMOD_MIXIN_RETARGET.items():
                text = text.replace(old, new)
            # Apply the Sunrise pin's target/replace remapping and drop non-replaceable mixins.
            mod = tomllib.loads(text)
            pin = tomllib.loads(read(PORT / "pin.toml"))
            result = []
            for row in mod["native"]["mixin"]:
                name = row["id"]
                if name in HMOD_SKIP_MIXINS:
                    continue
                if name in pin["targets"]:
                    row["target"] = pin["targets"][name]
                if name in pin["replace"]:
                    row = {"id": name, "helper": row["helper"], **pin["replace"][name]}
                result.append(row)
            mod["native"]["mixin"] = result
            text = encode(mod)
            dest.write_text(text, encoding="utf-8", newline="\n")
            continue
        data = (SOURCE / name).read_bytes()
        if dest.suffix in (".rs", ".toml", ".json", ".txt", ".md"):
            data = data.replace(b"\r\n", b"\n")
        if name.endswith(".rs"):
            text = data.decode("utf-8")
            text = rust_starling(text)
            data = text.encode("utf-8")
        dest.write_bytes(data)
    write(out / "LICENSE", read(CLIENT.parent / "LICENSE"))


def stage(out, mod, pin, target=None):
    target = target or load_target("sunrise")
    # Limit the package to tracked assets, the core crate and the sources the
    # generated manifest actually selects. Never pick up local SDKs or builds.
    native = mod["native"]
    selected = {row["source"] for row in native["module"]} | {row["helper"] for row in native["mixin"]}
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "src", "assets"], cwd=SOURCE)
    files = {name for name in tracked.decode("utf-8").split("\0") if name}
    core = {name for name in files if re.fullmatch(r"src/[^/]+\.rs", name)}
    skipped = set(pin["skip_sources"]) | set(target["skip_sources"])
    if not skipped <= core or skipped & selected:
        raise ValueError("inconsistent Sunrise source exclusions")
    selected |= core - skipped
    overrides = {f.relative_to(PORT).as_posix() for f in (PORT / "src").rglob("*.rs")}
    if overrides - selected:
        raise ValueError(f"unused Sunrise helpers: {sorted(overrides - selected)}")
    available = files | overrides
    for name in sorted(selected):
        if name not in available or not name.startswith("src/") or not name.endswith(".rs"):
            raise ValueError(f"unknown source: {name}")
        text = read(PORT / name) if name in overrides else rust(read(SOURCE / name))
        write(out / name, text)
    for name in sorted(files):
        if name.startswith("assets/"):
            dest = out / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            data = (SOURCE / name).read_bytes()
            # Windows Git can also check out the font metadata with CRLF.
            if dest.suffix in (".json", ".txt"):
                data = data.replace(b"\r\n", b"\n")
            dest.write_bytes(data)
    if target["icon"]:
        (out / "icon.png").write_bytes((PORT / "icon.png").read_bytes())
    write(out / "sunrise-mod.toml", encode(mod))
    cargo = read(SOURCE / "Cargo.toml").replace("horizon-mod-api", "sunrise-mod-api").replace(".horizon/sdk/", ".sunrise/sdk/")
    if "sunrise-mod-api" not in tomllib.loads(cargo)["dependencies"]:
        raise ValueError("unexpected Sunset Cargo dependencies")
    write(out / "Cargo.toml", cargo)
    write(out / "LICENSE", read(CLIENT.parent / "LICENSE"))

    # A context mismatch stops generation. Apply to the temporary source tree
    # only, including when the requested output directory is inside a checkout.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_CEILING_DIRECTORIES"] = str(out.parent)
    # Require every group so an incomplete port cannot produce a partial package.
    groups = ("world", "session", "render", "runtime")
    patch = "".join(read(PORT / "patches" / f"{name}.patch") for name in groups)
    patch = patch.replace("@SUNRISE_REVISION@", pin["sunrise"][:12])
    subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--no-index", "--whitespace=error", "-"],
                   input=patch.encode(), cwd=out, env=env, check=True)
    for name in selected:
        if not (out / name).is_file():
            raise ValueError(f"missing staged source: {name}")


def archive(folder, path):
    with zipfile.ZipFile(path, "x") as package:
        for file in sorted(f for f in folder.rglob("*") if f.is_file()):
            info = zipfile.ZipInfo(file.relative_to(folder).as_posix())
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            package.writestr(info, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def generate(output, sdk=None, checkout=None, plan=None, target="sunrise"):
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError(f"output already exists: {output}")
    if any(output.resolve().is_relative_to(root) for root in (SOURCE, PORT)):
        raise ValueError("choose an output outside of the source trees")
    target = load_target(target)
    if target["format"] == "hmod":
        if sdk or checkout or plan:
            raise ValueError("--sdk, --checkout and --plan apply only to Sunrise .smod targets")
        if any(target[key] for key in ("skip_modules", "skip_mixins", "skip_sources")):
            raise ValueError("target module, mixin and source exclusions apply only to .smod targets")
        mod = hmod_manifest(target)
        pin = None
    else:
        pin = tomllib.loads(read(PORT / "pin.toml"))
        mod = manifest(read(SOURCE / "horizon-mod.toml"), pin, target)
        if sdk:
            check_sdk(sdk, pin, mod["native"])
        if checkout:
            check_checkout(checkout, pin, mod["native"])
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".sunset-") as temp:
        folder = Path(temp) / "sunset"
        if pin is None:
            stage_hmod(folder, target)
        else:
            stage(folder, mod, pin, target)
        if plan:
            check_plan(plan, mod, folder)
        archive_suffix = ".hmod" if target["format"] == "hmod" else ".smod"
        if output.suffix in (".smod", ".hmod"):
            if output.suffix != archive_suffix:
                raise ValueError(f"target {target['name']} writes a {archive_suffix} archive, not {output.suffix}")
            bundle = Path(temp) / f"sunset{archive_suffix}"
            archive(folder, bundle)
            os.link(bundle, output)
        else:
            folder.rename(output)
    return mod


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory or .smod/.hmod archive")
    parser.add_argument("--target", default="sunrise",
                        help="built-in target (sunrise, starling, android) or a target TOML file (default: sunrise)")
    parser.add_argument("--sdk", type=Path, help="check the unpacked Sunrise SDK and every mixin target")
    parser.add_argument("--checkout", type=Path, help="check the pinned Sunrise checkout and mixins patch")
    parser.add_argument("--plan", type=Path, help="check every injection in a horizon-mixins plan JSON file")
    args = parser.parse_args()
    try:
        target = load_target(args.target)
        mod = generate(args.output, args.sdk, args.checkout, args.plan, args.target)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    native = mod["native"]
    if target["format"] == "hmod":
        print(f"{mod['name']} {mod['version']} for {target['name']} (Horizon .hmod) "
              f"({len(native['module'])} modules, {len(native['mixin'])} mixins) -> {args.output}")
    else:
        print(f"{mod['name']} {mod['version']} for {target['name']} (Sunrise {native['sunrise'][:12]}) "
              f"({len(native['module'])} modules, {len(native['mixin'])} mixins) -> {args.output}")


if __name__ == "__main__":
    main()
