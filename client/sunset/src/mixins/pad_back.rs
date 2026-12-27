// B and Start in Sunset's menu: what Esc does there.
fn sunset_pad_back(game: &mut Game<'_>) -> std::ops::ControlFlow<Result<()>> {
    if !crate::game::sunset_pad::menu_open() || game.prompt_open() {
        return std::ops::ControlFlow::Continue(());
    }
    crate::game::sunset_pad::back(game);
    std::ops::ControlFlow::Break(Ok(()))
}
