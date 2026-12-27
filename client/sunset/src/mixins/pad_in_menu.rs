// Sunset's menu is a menu to the pad too: it moves the pointer there, not the player.
fn sunset_pad_in_menu() -> std::ops::ControlFlow<bool> {
    if crate::game::sunset_pad::menu_open() {
        return std::ops::ControlFlow::Break(true);
    }
    std::ops::ControlFlow::Continue(())
}
