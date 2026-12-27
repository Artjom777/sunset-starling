// A pad button in a menu: a bind being chosen takes it, and Y in Sunset's menu opens the on-screen keyboard.
fn sunset_pad_menu_button(game: &mut Game<'_>, button: Button, down: bool) -> std::ops::ControlFlow<Result<()>> {
    if !down || game.prompt_open() || game.pad.menu.osk.is_some() {
        return std::ops::ControlFlow::Continue(());
    }
    if crate::game::sunset_pad::capture(game, button) {
        game.pad.menu.keyboard = false;
        return std::ops::ControlFlow::Break(Ok(()));
    }
    if button == Button::North && crate::game::sunset_pad::menu_open() {
        if crate::game::sunset_pad::can_type() {
            game.pad_open_keyboard();
        }
        return std::ops::ControlFlow::Break(Ok(()));
    }
    std::ops::ControlFlow::Continue(())
}
