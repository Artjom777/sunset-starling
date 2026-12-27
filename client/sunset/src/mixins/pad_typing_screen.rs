// The on-screen keyboard stays up over Sunset's menu.
fn sunset_pad_typing_screen() -> std::ops::ControlFlow<bool> {
    if crate::game::sunset_pad::menu_open() {
        return std::ops::ControlFlow::Break(true);
    }
    std::ops::ControlFlow::Continue(())
}
