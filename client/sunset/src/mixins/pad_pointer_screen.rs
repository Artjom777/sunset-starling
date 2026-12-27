// The pad drives Sunset's menu with its pointer, as it does an inventory (nothing in it registers a focus target).
fn sunset_pad_pointer_screen() -> std::ops::ControlFlow<bool> {
    if crate::game::sunset_pad::menu_open() {
        return std::ops::ControlFlow::Break(true);
    }
    std::ops::ControlFlow::Continue(())
}
