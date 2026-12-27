// The bumpers turn to Sunset's page too, after the player's own (pad_radial_turn with one page more).
fn sunset_radial_turn(game: &mut Game<'_>, forward: bool) -> std::ops::ControlFlow<()> {
    if !crate::game::sunset_pad::active(game) {
        return std::ops::ControlFlow::Continue(());
    }
    let (_, stick, _, tilt) = game.pad_radial_selector();
    let pages = game.settings.controller.radial.len() + 1;
    let Some(wrapped) = game.pad.radial.turn_page(forward, stick, tilt, pages) else {
        return std::ops::ControlFlow::Break(());
    };
    game.pad.radial_look.turned(forward);
    game.pad_rumble(Rumble::RadialPage);
    if wrapped {
        game.pad.radial_rumble_due = Some((Instant::now() + radial::WRAP_TICK_GAP, Rumble::RadialWrap));
    }
    game.pad.radial_page_said = false;
    game.pad.radial_said.reset();
    std::ops::ControlFlow::Break(())
}
