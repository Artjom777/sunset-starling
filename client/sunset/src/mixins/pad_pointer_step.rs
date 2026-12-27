// The D-pad in Sunset's menu: the pointer goes a row up or down, or a little sideways. With A held (a slider or a HUD
// element in hand) Horizon's own small nudge stays.
fn sunset_pad_pointer_step(game: &mut Game<'_>, event_loop: &dyn EventLoopCtl, button: Button) -> std::ops::ControlFlow<()> {
    if !crate::game::sunset_pad::menu_open() || game.prompt_open() || game.pad.menu.held[0] {
        return std::ops::ControlFlow::Continue(());
    }
    if game.pad.menu.pos.is_none() {
        game.pad_take_pointer(event_loop);
    }
    let from = game.pad.menu.glide.map_or(game.cursor, |(_, to, _)| to);
    let (dx, dy) = crate::game::sunset_pad::step(button);
    game.pad_glide_to((from.0 + dx, from.1 + dy));
    std::ops::ControlFlow::Break(())
}
