// The narrator on Sunset's radial page: its name, then the slot the stick rests on.
fn sunset_radial_narrate(game: &mut Game<'_>, now: Instant) -> std::ops::ControlFlow<()> {
    let page = game.pad.radial.page();
    if page < game.settings.controller.radial.len() {
        return std::ops::ControlFlow::Continue(());
    }
    if horizon_narrator::status() == horizon_narrator::Status::Off || !game.pad.radial.shown(now) {
        return std::ops::ControlFlow::Break(());
    }
    if !std::mem::replace(&mut game.pad.radial_page_said, true) {
        game.say_system_now(&Text::literal(crate::game::sunset::NAME.to_owned()));
    }
    let at = game.pad.radial.selected().map(|slot| (page, slot));
    if let Some((_, slot)) = game.pad.radial_said.poll(at, now) {
        let said = crate::game::sunset_pad::caption(slot).map_or_else(|| "Empty".to_owned(), |(name, state, _)| format!("{name}, {state}"));
        game.say_system_now(&Text::literal(said));
    }
    std::ops::ControlFlow::Break(())
}
