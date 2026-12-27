// No widget of the game is under Sunset's menu for the pad's pointer to snap to.
fn sunset_pad_targets(game: &Game<'_>) -> std::ops::ControlFlow<Vec<Target>> {
    if crate::game::sunset_pad::menu_open() && !game.prompt_open() {
        return std::ops::ControlFlow::Break(Vec::new());
    }
    std::ops::ControlFlow::Continue(())
}
