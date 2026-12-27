// The on-screen keyboard's keys over Sunset's menu go into its open field, or its search.
fn sunset_pad_osk(game: &mut Game<'_>, out: &osk::Output) -> std::ops::ControlFlow<()> {
    if !crate::game::sunset_pad::menu_open() || game.dialog_open() {
        return std::ops::ControlFlow::Continue(());
    }
    match out {
        osk::Output::Text(text) => crate::game::sunset_pad::type_text(text),
        osk::Output::Backspace => crate::game::sunset_pad::backspace(),
        osk::Output::Enter | osk::Output::Done => {
            crate::game::sunset_pad::done(game);
            game.pad.menu.osk = None;
        }
        osk::Output::Close => game.pad.menu.osk = None,
        _ => {}
    }
    std::ops::ControlFlow::Break(())
}
