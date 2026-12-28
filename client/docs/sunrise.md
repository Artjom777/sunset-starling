# Sunset on Sunrise

Horizon is still the default target. The optional Sunrise build uses a separate profile and the same
`sunset` mod ID. Use a fresh profile so the clients keep their own settings, worlds and native builds.

This port targets [Sunrise 26.3 nightly 9425651](https://github.com/sunrise-org/sunrise/tree/94256510f74e6843754e0a93fd9e4da7e45b1056).
The exact game, mixins revision, patch hash and hook overrides live in [pin.toml](../sunrise/pin.toml).
The launcher needs that build. A different nightly can have an incompatible function index.

## Make a package

From the Sunset Git checkout, with Git and Python 3.11 or newer, choose a new output path.

```sh
python client/tools/sunrise.py dist/sunset-sunrise.smod
```

The archive has a flat `sunrise-mod.toml`, Cargo project, selected Rust sources, assets and Sunset licence.
It contains no game, SDK, compiled library or Minecraft resources. To generate an unpacked source project
for development, give a directory instead of an archive name.

```sh
python client/tools/sunrise.py dist/sunrise/sunset
```

The generator reads [Sunset's Horizon manifest](../sunset/horizon-mod.toml) and carries over the metadata,
modules, hook order and bindings. It applies the Sunrise overrides and [compatibility patches](../sunrise/patches/)
only in a temporary folder beside the output. Stale rules, patch conflicts and existing output paths stop the build.

### Targets: Sunrise, Starling and other Android launchers

`--target` selects the launcher package target and its format. `sunrise` is the default desktop target: it
writes a Sunrise `.smod` package from the port. `starling` and `android` also write a Sunrise native `.smod`
package from the port, for Starling 0.9+ (built on Sunrise) and other compatible Android launchers: it has
`sunrise-mod.toml` with `[native] sunrise`, a Cargo project, selected sources and assets.

```sh
python client/tools/sunrise.py dist/sunset-starling.smod --target starling
python client/tools/sunrise.py dist/sunset-android.smod --target android
```

The Android targets change the manifest description to name the launcher and do not add `icon.png`. Target
files live in [`sunrise/targets/`](../sunrise/targets/), and `--target PATH_TO_TARGET.toml` accepts a target
file from another launcher project. A target file can add a 512 x 512 `icon.png` and exclude modules, mixins or
core sources. A target with `format = "hmod"` writes a flat Horizon `.hmod` package from
[`client/sunset`](../sunset/) with `horizon-mod.toml` instead, for older Horizon-based Android launchers; it
does not use `icon.png` or the Sunrise pin overrides.

A Sunrise target uses the source pin in [pin.toml](../sunrise/pin.toml). A launcher built on another Sunrise
commit needs its own pin and compatibility review before a `.smod` package can compile there. Horizon-based
launchers that still load `.hmod` can use a custom target with `format = "hmod"`. Other Rust Minecraft clients
without Sunrise's native mod API (for example Torch or PommeMC) cannot load a `.smod` package.

## Install on desktop

Use the [official Sunrise launcher](https://github.com/sunrise-org/sunrise-launcher/releases/tag/v1.4.1)
and your own Minecraft Java Edition resources. These examples use its CLI. On Windows, use
`sunrise-launcher.exe` or the full path to it. Sign in through Sunrise for normal play.
Native code runs with your account's permissions. Review the source before granting trust.

1. Sign in and prepare a separate profile on the exact game build. If you have the files locally,
   add `--minecraft PATH_TO_MINECRAFT` to `prepare`. Skip profile creation if it already exists.

   ```sh
   sunrise-launcher install nightly-2026-11-20-9425651
   sunrise-launcher prepare --version nightly-2026-11-20-9425651
   sunrise-launcher instance create Sunset-Sunrise
   sunrise-launcher switch nightly-2026-11-20-9425651 --profile Sunset-Sunrise
   ```

2. If you made the archive, extract it to a **new** folder. Skip extraction if you generated the
   source directory directly.

   ```sh
   python -m zipfile -e dist/sunset-sunrise.smod dist/sunrise/sunset
   ```

3. Build the folder containing `sunrise-mod.toml` and select the profile. The launcher downloads the
   matching SDK. Skip `rust install` if the portable toolchain is already installed.

   ```sh
   sunrise-launcher rust install
   sunrise-launcher native-build dist/sunrise/sunset --instance Sunset-Sunrise --version nightly-2026-11-20-9425651 --trust-native-code
   sunrise-launcher instance show Sunset-Sunrise
   sunrise-launcher instance select Sunset-Sunrise
   ```

4. Confirm that `instance show --json` has a `pinned` build starting with `native-9425651-`.
   Launch that profile. Check **Options → Mods → Sunset** and type `.settings crosshair` in a local
   world. Use `.menu` to open ClickGUI. `.panic` stops Sunset until restart and leaves its Mods entry visible.

## Compatibility

The 2.1.2 port uses the stock SDK's function replacement system. It redirects inventory, chunk, HUD,
movement input, hand and connection hooks to this nightly's methods. `.relog` uses Sunrise's one-shot
retry. The disconnected screen's **Cancel Reconnecting** and **Back** buttons cancel the countdown.
The Horizon launcher and release pipeline stay unchanged.

- Ore Sim and the associated seed search require Horizon's world generation extension. The port omits
  them. Baritone's optional companion is separate and isn't bundled or tested here.
- The stock SDK lacks the fork's player movement, direct particle insertion and placed-block mesh hooks.
  Expect differences for movement overrides, some particle filters and Xray's placed-block option.
- Custom skies use HUD preparation and the game's celestial geometry. Sunset restores the original
  sky pipelines before pack reloads and graphics settings rebuilds. Shader packs need separate testing.
- Changing Clear Water opacity rebuilds the resource packs. Let the loading screen finish after a
  change. The duration depends on the installed packs and hardware.
- The port excludes client identity overrides, resource-pack spoofing and Streamer Mode.
  It does not register a launcher hiding marker or remove its Mods row.
- Horizon-specific plugins and auto-reconnect preferences need a separate compatibility review.

### Android: Starling and other Horizon-compatible launchers

Starling 0.9 and later are built on Sunrise and load Sunrise native mods: a flat `.smod` package with
`sunrise-mod.toml` (`[native] sunrise`), `Cargo.toml` and Rust sources. The `starling` and `android` targets
build that native mod package from the Sunrise port.

1. Build the archive and copy it to the phone (or download it there):

   ```sh
   python client/tools/sunrise.py dist/sunset-starling.smod --target starling
   ```

2. Open the `.smod` with Starling or the other launcher. It shows up under **Options > Mods** as a native mod.
3. Turn Sunset on and tap **Compile**. Starling's build service compiles the native mods for the exact app
   build and the phone restarts with that library. It needs a connection, 64-bit ARM, and a new Compile after
   each launcher update. The first Compile can take minutes while the build service wakes.
4. In a world, open chat with the on-screen chat button and type `.menu` to open Sunset's menu. A keyboard or
gamepad can also use Right Shift and the controller bindings where the game supports them.

For another Sunrise-based Android launcher, build with `--target android`. Older Horizon-based Android
launchers that load `.hmod` need a target TOML file with `format = "hmod"` passed to `--target`; that writes the
Horizon `.hmod` package from `client/sunset` instead. `.hnmod` bundles, content-only packages and Java mods do
not load as native mods in Starling.

The `.smod` layout, manifest, sources and line endings are checked offline. Starling's build service and the
touch UI were not run by the Sunset repository checks, so a device test with the target launcher is still
needed. Starling builds on its own Sunrise commit and may repin or adapt the package; check its Compile log
for the error if the API changed.


## Check a pin

1. Get the [matching SDK](https://github.com/sunrise-org/sunrise/releases/tag/sdk-94256510f74e6843754e0a93fd9e4da7e45b1056)
   and a clean Sunrise checkout at the commit in `pin.toml`. The unpacked SDK folder must contain
   `sdk.json` and `build-data/functions.json`.

   ```sh
   python client/tools/sunrise.py dist/checked.smod --sdk PATH_TO_SDK --checkout PATH_TO_SUNRISE
   cargo-sunrise-mod check dist/checked.smod --kind native-mod --json
   python -m unittest discover -s client/tools -p test_sunrise.py
   ```

2. Verify that the SDK and checkout use the same
   [narrow-reference patch](https://github.com/sunrise-org/sunrise/blob/94256510f74e6843754e0a93fd9e4da7e45b1056/tools/mixins/narrow-reference-rule.patch).
   The launcher builds its pinned mixins tool with that patch. For an independent plan, run its
   `horizon-mixins plan` on the SDK's generated `patch-workspace` and `patch-mods`, passing the same
   `--cfg` flags as the `apply` command in `native/build.log` and a fresh JSON output path.
   The SDK creates this workspace from the selected functions in the pinned source. Planning against
   the entire monorepo misses that transformation. Check the plan's revision, injection IDs, helper
   code and bindings by regenerating into a new location.

   ```sh
   python client/tools/sunrise.py dist/planned.smod --sdk PATH_TO_SDK --checkout PATH_TO_SUNRISE --plan PATH_TO_PLAN_JSON
   ```

3. Run the launcher build and test in a disposable single-player world and on a private server.
   With a control socket, set `SUNSET_VERIFY_SOCKET` to the socket path and `SUNSET_VERIFY_SESSION`
   to the folder containing `home/logs/latest.log`. Start with menus closed and the default command prefix.

   ```sh
   python client/tools/verify.py PATH_TO_SUNRISE_CTL "Sunrise compatibility"
   ```

   This standalone check reads the module list, changes Crosshair, restores its settings and verifies
   the session is still playing. It uses no operator commands. Repeat the ordinary Horizon build from
   `client/sunset` as a regression check.

### Scope of the pin

On Sunset `f0eba5e`, a crate rename alone resolved 113 of 132 injection entries on this nightly and
15 of 132 on [Sunrise main 074eb1d](https://github.com/sunrise-org/sunrise/tree/074eb1d37aa7eb844faea57a2f95d7675dae6e24).
The newer tree split gameplay into another crate. Only 3 of 13 Horizon engine patches applied cleanly
after renaming on the nightly and none on that main revision. The port applies **no** Horizon engine patches.
The generated package resolves 124 hooks across 112 functions, with 208 support modules.
Hooking the renderer's star draw and surface release directly passed planning but failed compilation
on this SDK because its generated `gfx` module omitted five imports. Both paths stay on the game side.

Keep [Sunset's licence](../../LICENSE) with the source. Check
[Sunrise's pinned PolyForm Shield terms](https://github.com/sunrise-org/sunrise/blob/94256510f74e6843754e0a93fd9e4da7e45b1056/LICENSE)
with the maintainers before considering a distribution that includes the game or its binaries.
