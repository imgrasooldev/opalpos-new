"""The themed HTML version of emails."""

from app.core import email_html


def test_links_become_buttons_and_lists_and_text_is_escaped() -> None:
    body = (
        "Hi <b>Dana</b>,\n\n"
        "  https://app.example.com/set-password?token=abc\n\n"
        "How to log in:\n  1. Open https://shop.example.com\n  2. Username: dana\n     (or your email)\n\n"
        "Thanks"
    )
    page = email_html.render("Set your password", body)
    assert "&lt;b&gt;Dana&lt;/b&gt;" in page and "<b>Dana</b>" not in page
    assert ">Set your password</a>" in page  # the button
    assert 'href="https://app.example.com/set-password?token=abc"' in page
    assert "How to log in" in page and "Username: dana (or your email)" in page
    assert "Help &amp; support" in page  # the footer
    assert '/logo-email.png"' in page  # the logo, from web/public


def test_reset_code_is_shown_large() -> None:
    page = email_html.render("Your OpalPOS code: 482913", "Your code is 482913.")
    assert "Your code</div>" in page and ">482913</div>" in page


def test_a_link_cannot_break_out_of_its_attribute() -> None:
    page = email_html.render("Hi", 'See https://x.example.com/a"onmouseover="alert(1)')
    assert 'onmouseover="alert' not in page
