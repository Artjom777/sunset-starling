// Controllers in Sunset, on Horizon's own gamepad support (its pad pointer, on-screen keyboard and radial menu): the menu
// is a pointer screen like an inventory, pad buttons are bind keys ("key.pad.lb"), and the radial menu has a page of
// Sunset's after the player's own. That page lives here only: nothing of it is written to horizon-controller.txt.
// The hooks are src/mixins/pad_*.rs and radial_*.rs, in the modules whose private parts they use.
use crate::game::sunset_compat::SunsetGame as _;

use super::sunset::*;
use super::sunset_text_edit::EditKey;
use super::{Game, Screen};
use horizon_client::gamepad::{self, Button};
use horizon_client::hud::HudBatch;
use horizon_client_input::radial::SLOTS;
use horizon_client_render::radial_overlay::{Layout, Seen};
use std::f32::consts::FRAC_PI_4;
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};

pub(super) const LIST: &str = "Radial modules";
pub(super) const KEEP_ACTION: &str = "Pad binds keep game action";

// The pad moves the menu's pointer now (the hint line says its buttons), a field was being typed in and the menu was open
// at the last poll, and the bind picker was given the radial menu's opener.
static DRIVING: AtomicBool = AtomicBool::new(false);
static TYPING: AtomicBool = AtomicBool::new(false);
static OPEN: AtomicBool = AtomicBool::new(false);
static REFUSED: AtomicBool = AtomicBool::new(false);

fn key_name(button: Button) -> String {
    format!("key.pad.{}", button.name())
}

pub(crate) fn active(game: &Game<'_>) -> bool {
    ::sunset_core::lifecycle::RUNTIME.running() && game.native_on(ID)
}

pub(crate) fn menu_open() -> bool {
    ::sunset_core::lifecycle::RUNTIME.running() && gui_open()
}

// ---------------------------------------------------------------- binds

fn opener(game: &Game<'_>, button: Button) -> bool {
    game.settings.controller.binding(gamepad::RADIAL) == Some(button)
}

// A pad button in play, as a key: binds, Panic and plugins see it. True when a module took it, so the game's own action
// for the button must not run (ClickGUI's Pad binds keep game action: it runs too). Start is always the pause menu and
// the radial menu's opener always opens it, or a player without a keyboard could lock themselves out.
pub(crate) fn play_button(game: &mut Game<'_>, button: Button, down: bool) -> bool {
    if button == Button::Start {
        return false;
    }
    let name = key_name(button);
    if !down {
        key(game, &name, false);
        return false;
    }
    if !active(game) || opener(game, button) {
        return false;
    }
    let taken = with(|s| {
        s.modules.iter().any(|m| m.key.as_deref() == Some(name.as_str()) && !gui_only(m.name))
            && !s.module("ClickGUI").is_some_and(|m| m.b(KEEP_ACTION))
    });
    key(game, &name, true);
    taken
}

// A press while the bind picker (the menu's, or the Options page's) waits: the button is the bind, the bound one again
// clears it, Start leaves the bind as it was. True when the picker had it.
pub(crate) fn capture(game: &mut Game<'_>, button: Button) -> bool {
    if !::sunset_core::lifecycle::RUNTIME.running() || !(gui_open() || game.screen == Screen::Options) {
        return false;
    }
    let Some(i) = with(|s| s.binding) else {
        return false;
    };
    if opener(game, button) {
        REFUSED.store(true, Relaxed);
        return true;
    }
    REFUSED.store(false, Relaxed);
    let name = key_name(button);
    with(|s| {
        if button != Button::Start {
            let same = s.modules[i].key.as_deref() == Some(name.as_str());
            set_bind(s, i, (!same).then_some(name));
        }
        s.binding = None;
    });
    if button != Button::Start {
        save(game);
    }
    if !gui_open() {
        refresh(game);
    }
    true
}

// ---------------------------------------------------------------- the menu

pub(super) fn driving() -> bool {
    DRIVING.load(Relaxed)
}

// What the pad's buttons do in the menu, for its hint line; None while the mouse or keyboard has it.
pub(super) fn hint(binding: bool, menu_open: bool, searching: bool) -> Option<&'static str> {
    if !driving() {
        return None;
    }
    if !binding {
        REFUSED.store(false, Relaxed);
    }
    Some(if binding && REFUSED.load(Relaxed) {
        "That button opens the radial menu: press another   Start: cancel"
    } else if binding {
        "Press a button   Start: cancel   The bound button again: clear the bind"
    } else if menu_open {
        "A: choose a row   Right stick: scroll   B: back"
    } else if searching {
        "A: on or off   X: settings   Y: keyboard   B: clear the search"
    } else {
        "A: on or off   X: settings   Y: search   Right stick: scroll   B: close"
    })
}

// What a poll of the pad in a menu does to the on-screen keyboard.
pub(crate) enum Osk {
    Open,
    Close,
    Leave,
}

// Each poll: the on-screen keyboard comes up as a field opens under the pad and goes with it. One still up from the chat
// the menu was opened from (.menu) goes as the menu opens.
pub(crate) fn poll(in_use: bool) -> Osk {
    let open = menu_open();
    DRIVING.store(open && in_use, Relaxed);
    let typing = open && with(|s| s.gui.editor.as_ref().is_some_and(|e| e.draft.is_ok() && e.list.is_none()));
    let was_typing = TYPING.swap(typing, Relaxed);
    if !OPEN.swap(open, Relaxed) && open {
        return Osk::Close;
    }
    match (was_typing, typing) {
        (false, true) if in_use => Osk::Open,
        (true, false) => Osk::Close,
        _ => Osk::Leave,
    }
}

// Y: whether the menu has something to type in (a field, a picker's search, else its own search).
pub(crate) fn can_type() -> bool {
    with(|s| s.gui.profile_menu.is_none() && s.binding.is_none() && s.gui.editor.as_ref().is_none_or(|e| e.draft.is_ok()))
}

pub(crate) fn type_text(text: &str) {
    with(|s| {
        if let Some(Editor { draft, list, .. }) = s.gui.editor.as_mut() {
            if let Ok(draft) = draft {
                draft.insert(text);
            }
            if let Some(picker) = list {
                picker.scroll = 0.0;
            }
            return;
        }
        if std::mem::take(&mut s.gui.select_all) {
            s.gui.search.clear();
        }
        for c in text.chars().filter(|c| !c.is_control()) {
            if s.gui.search.chars().count() < 32 {
                s.gui.search.push(c);
            }
        }
    });
}

pub(crate) fn backspace() {
    with(|s| {
        if let Some(Editor { draft, list, .. }) = s.gui.editor.as_mut() {
            if let Ok(draft) = draft {
                draft.key(EditKey::Backspace);
            }
            if let Some(picker) = list {
                picker.scroll = 0.0;
            }
        } else if std::mem::take(&mut s.gui.select_all) {
            s.gui.search.clear();
        } else {
            s.gui.search.pop();
        }
    });
}

// The keyboard's Done: a field's text is applied. A picker or the search only loses the keyboard (what was found is
// there to be clicked).
pub(crate) fn done(game: &mut Game<'_>) {
    let applied = with(|s| {
        let field = s.gui.editor.as_ref().is_some_and(|e| e.list.is_none());
        if field {
            apply_editor(s);
        }
        field
    });
    if applied {
        save(game);
    }
}

// B and Start: what Esc does in the menu.
pub(crate) fn back(game: &mut Game<'_>) {
    gui_key(game, "key.keyboard.escape");
}

// A D-pad step of the pointer, in the game's GUI pixels: a row up or down, a little sideways.
pub(crate) fn step(button: Button) -> (f32, f32) {
    let (x, y) = (12.0 * gui_scale(), row_hh() * gui_scale());
    match button {
        Button::DPadLeft => (-x, 0.0),
        Button::DPadRight => (x, 0.0),
        Button::DPadUp => (0.0, -y),
        _ => (0.0, y),
    }
}

// ---------------------------------------------------------------- the radial menu's page

// The modules a player can put there, for the list's picker.
pub(super) fn choices(modules: &[Module]) -> std::sync::Arc<[Box<str>]> {
    let mut names: Vec<Box<str>> =
        modules.iter().map(|m| m.name).filter(|n| !gui_only(n) && *n != "ClickGUI").map(Into::into).collect();
    names.sort_by_key(|n| n.to_lowercase());
    names.into()
}

// The modules on the page, in the order they were ticked: slots 1 to 7, clockwise. Slot 0, the top, is the menu.
fn listed(s: &State) -> Vec<usize> {
    let Some(gui) = s.module("ClickGUI") else {
        return Vec::new();
    };
    super::sunset_picker::chosen(gui.t(LIST))
        .into_iter()
        .filter_map(|name| s.modules.iter().position(|m| m.name.eq_ignore_ascii_case(name) && !gui_only(m.name)))
        .take(SLOTS - 1)
        .collect()
}

pub(crate) fn filled(slot: usize) -> bool {
    slot == 0 || with(|s| slot <= listed(s).len())
}

// The slot's name and what it says under it.
pub(crate) fn caption(slot: usize) -> Option<(String, &'static str, bool)> {
    if slot == 0 {
        return Some((NAME.to_owned(), "Open the menu", false));
    }
    with(|s| {
        let m = &s.modules[*listed(s).get(slot - 1)?];
        Some((m.name.to_owned(), if m.on { "On" } else { "Off" }, m.on))
    })
}

// A commit on the page: the menu opened, or the module switched. False for an empty slot.
pub(crate) fn run(game: &mut Game<'_>, slot: usize) -> bool {
    ensure_loaded(game);
    if slot == 0 {
        open_gui(game);
        return true;
    }
    let Some(i) = with(|s| listed(s).get(slot - 1).copied()) else {
        return false;
    };
    toggle(game, i, true);
    true
}

// A module's letters on its tile: Kill Aura as KA, Flight as Fl.
fn initials(name: &str) -> String {
    let mut words = name.split_whitespace();
    let first = words.next().unwrap_or_default();
    match words.next() {
        Some(second) => first.chars().take(1).chain(second.chars().take(1)).collect(),
        None => first.chars().take(2).collect(),
    }
}

// `text` cut to `width` with the game's font.
fn cut(game: &Game<'_>, text: &str, width: f32) -> String {
    let font = &game.gui.atlas.font;
    let mut out = text.to_owned();
    while font.width(&out) > width && out.pop().is_some() {}
    out
}

// The page's tiles, chips and hub text over the empty dial Horizon drew for it.
pub(crate) fn draw_page(game: &Game<'_>, batch: &mut HudBatch, seen: Seen) {
    // Colours as the batch takes them (red lowest), from 0xAARRGGBB.
    let ink = |argb: u32| {
        let [a, r, g, b] = argb.to_be_bytes();
        horizon_client::hud::rgba(r, g, b, a)
    };
    let (bright, muted) = (ink(0xFFF2_F3F7), ink(0xFFB4_B6C0));
    let atlas = &game.gui.atlas;
    let lay = Layout::new(batch.width, batch.height, &game.ui.room);
    let on_colour = ink(0xFF00_0000 | accent());
    let selected = seen.selected.filter(|_| !seen.waiting);
    if let Some(slot) = selected {
        let middle = slot as f32 * FRAC_PI_4;
        let half = FRAC_PI_4 / 2.0 - 0.03;
        let span = [middle - half, middle + half];
        batch.fill_arc(atlas, [lay.cx, lay.cy], [lay.hub, lay.hub + 2.0], span, on_colour);
    }
    for slot in 0..SLOTS {
        let Some((name, _, on)) = caption(slot) else {
            continue;
        };
        let [x, y, t, _] = lay.tile_rect(slot);
        batch.fill(atlas, x, y, t, t, ink(0xFF14_1418));
        batch.sprite_scaled(atlas, "gui/sprites/gamemode_switcher/slot", x, y, t, t, u32::MAX);
        if selected == Some(slot) {
            batch.sprite_scaled(atlas, "gui/sprites/gamemode_switcher/selection", x, y, t, t, u32::MAX);
        }
        let short = initials(&name);
        let colour = if on || slot == 0 { on_colour } else { bright };
        let tx = (x + (t - atlas.font.width(&short)) / 2.0).ceil();
        batch.text(atlas, &short, tx, (y + (t - 8.0) / 2.0).ceil(), colour, true);
        let label = cut(game, &name, 48.0);
        let width = atlas.font.width(&label).ceil();
        if let Some([cx, cy, cw, ch]) = lay.chip(slot, width) {
            batch.fill(atlas, cx, cy, cw, ch, ink(0xCC10_1014));
            let colour = if selected == Some(slot) { bright } else { muted };
            batch.text(atlas, &label, (cx + (cw - width) / 2.0).floor(), cy + 1.0, colour, true);
        }
    }
    let Some(slot) = selected.filter(|_| lay.lines > 0) else {
        return;
    };
    let (name, state, on) = caption(slot).unwrap_or_else(|| ("Empty".to_owned(), "ClickGUI: Radial modules", false));
    let lines = [(name, bright), (state.to_owned(), if on { on_colour } else { muted })];
    let shown = lay.lines.min(2);
    let mut y = (lay.cy - shown as f32 * 5.0).floor();
    for (text, colour) in lines.into_iter().take(shown) {
        let text = cut(game, &text, lay.hub * 1.8);
        let width = atlas.font.width(&text).ceil();
        batch.text(atlas, &text, (lay.cx - width / 2.0).floor(), y, colour, true);
        y += 10.0;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tiles_say_a_module_in_two_letters() {
        assert_eq!(initials("Kill Aura"), "KA");
        assert_eq!(initials("Flight"), "Fl");
        assert_eq!(initials("No Jump Delay"), "NJ");
        assert_eq!(initials(""), "");
    }

    #[test]
    fn every_button_has_a_bind_name() {
        for button in Button::ALL {
            let name = key_name(button);
            assert_eq!(super::super::sunset_bind_state::canonical(&name).is_some(), button != Button::Start, "{name}");
        }
    }
}
