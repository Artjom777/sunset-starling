// A pad button in play is a bind key too; one a module is bound to does not run its game action. Menus and the open
// radial menu have their presses first, and a release always goes on, so nothing stays held.
fn sunset_pad_button(game: &mut Game<'_>, button: Button, down: bool) -> std::ops::ControlFlow<Result<()>> {
    if !down {
        crate::game::sunset_pad::play_button(game, button, false);
        return std::ops::ControlFlow::Continue(());
    }
    if !game.pad_focused() || game.pad_in_menu() || game.screen_over_playing() || game.pad_radial_captures() {
        return std::ops::ControlFlow::Continue(());
    }
    if !crate::game::sunset_pad::play_button(game, button, true) {
        return std::ops::ControlFlow::Continue(());
    }
    game.pad.actions[button as usize].clear();
    std::ops::ControlFlow::Break(Ok(()))
}
