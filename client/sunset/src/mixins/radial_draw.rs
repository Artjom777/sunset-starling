// Sunset's radial page: Horizon's dial with a page of empty slots named Sunset, then Sunset's tiles on it. The page is
// added to a copy of the player's pages; six are the most a copy takes, so for a player with six the strip has Sunset's
// tab only on its own page, in place of their first.
fn sunset_radial_draw(game: &Game<'_>, batch: &mut horizon_client::hud::HudBatch) -> std::ops::ControlFlow<()> {
    let clock = game.hud_clock();
    let look = &game.pad.radial_look;
    let Some(seen) = game.pad_radial_drawn(clock).filter(|_| crate::game::sunset_pad::active(game)) else {
        return std::ops::ControlFlow::Continue(());
    };
    let mut pages = game.settings.controller.radial.clone();
    let on_sunset = seen.page >= pages.len();
    if pages.add().is_none() {
        if !on_sunset {
            return std::ops::ControlFlow::Continue(());
        }
        pages.remove(0);
        pages.add();
    }
    let sunset = pages.len() - 1;
    pages.rename(sunset, crate::game::sunset::NAME);
    let page = if on_sunset { sunset } else { seen.page };
    let why = pages.page(page).slots().map(|slot| match slot {
        Slot::Action(action) => game.pad_radial_why(*action),
        _ => None,
    });
    let dial = Dial {
        pages: &pages,
        seen: Seen { page, selected: seen.selected.filter(|_| !on_sunset), ..seen },
        available: game.pad_radial_available_on(seen.page),
        why,
        toggles: game.pad_radial_toggles(),
        page_keys: game.pad_radial_page_keys(),
        cancel: game.menu_glyph(MenuJob::Back),
        backing: (game.settings.text_background(radial_overlay::CHIP_BACKING) >> 24) as u8,
        room: &game.ui.room,
    };
    let painter = crate::game::item_draw::IconPainter { game, face: game.pad.radial_face.as_deref() };
    radial_overlay::draw_overlay(batch, &game.gui.atlas, &painter, &dial, look, clock);
    if on_sunset && look.open() {
        crate::game::sunset_pad::draw_page(game, batch, seen);
    }
    std::ops::ControlFlow::Break(())
}
