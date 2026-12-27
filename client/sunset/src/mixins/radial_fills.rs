// A slot of Sunset's radial page ticks as the stick reaches it when it holds something.
fn sunset_radial_fills(game: &Game<'_>, slot: usize) -> std::ops::ControlFlow<bool> {
    if game.pad.radial.page() < game.settings.controller.radial.len() {
        return std::ops::ControlFlow::Continue(());
    }
    std::ops::ControlFlow::Break(crate::game::sunset_pad::filled(slot))
}
