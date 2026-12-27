// A commit on Sunset's radial page: its menu, or a module on or off (pad_radial_commit for the player's own pages).
fn sunset_radial_commit(game: &mut Game<'_>, by_a: bool) -> std::ops::ControlFlow<Result<()>> {
    if game.pad.radial.page() < game.settings.controller.radial.len() {
        return std::ops::ControlFlow::Continue(());
    }
    let aimed = game.pad.radial.aimed();
    let selecting = game.pad_radial_selector().0;
    let now = Instant::now();
    let slot = if by_a { game.pad.radial.commit_settled(now) } else { game.pad.radial.commit(now) };
    game.pad_radial_closed(selecting);
    let Some(slot) = slot.filter(|slot| crate::game::sunset_pad::active(game) && crate::game::sunset_pad::filled(*slot)) else {
        if aimed {
            game.pad_rumble(Rumble::RadialNothing);
        }
        return std::ops::ControlFlow::Break(Ok(()));
    };
    game.pad.radial_runs.push(if slot == 0 { "sunset:menu" } else { "sunset:module" });
    game.pad.radial_look.ran(slot);
    game.audio.play("minecraft:ui.button.click", None, UI_CLICK_VOLUME, 1.0);
    crate::game::sunset_pad::run(game, slot);
    if game.pad_in_menu() || game.screen_over_playing() {
        game.pad.radial_look.cut();
    }
    std::ops::ControlFlow::Break(Ok(()))
}
