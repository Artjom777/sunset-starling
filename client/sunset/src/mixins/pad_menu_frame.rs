// Each poll of the pad: a text field opened in Sunset's menu brings the on-screen keyboard, and takes it along.
fn sunset_pad_menu_frame(game: &mut Game<'_>) {
    match crate::game::sunset_pad::poll(game.pad.in_use) {
        crate::game::sunset_pad::Osk::Open if game.pad.menu.osk.is_none() => game.pad_open_keyboard(),
        crate::game::sunset_pad::Osk::Close => game.pad.menu.osk = None,
        _ => {}
    }
}
