// Which slots of Sunset's radial page would run.
fn sunset_radial_available(game: &Game<'_>, page: usize) -> std::ops::ControlFlow<[bool; radial::SLOTS]> {
    if page < game.settings.controller.radial.len() {
        return std::ops::ControlFlow::Continue(());
    }
    std::ops::ControlFlow::Break(std::array::from_fn(crate::game::sunset_pad::filled))
}
