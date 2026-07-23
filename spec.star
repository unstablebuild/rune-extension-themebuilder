# xsandbox end-to-end spec for the Theme Builder extension.
#
# Run with:
#   xsandbox --spec spec.star -- /absolute/path/to/python main.py

expect_metadata(
    id = "themebuilder",
    permissions = ["permcmd", "permint", "permnoti", "permwm"],
)

# The extension registers exactly one user-facing command.
c = expect_command("themebuilder")
expect_rpc("text.Editor/SubscribeCommand")

# The first invocation installs a centered floating window with the expected
# title. Alignment.CENTERED is the horizontal (4) and vertical (32) flags.
invoke_command(c, timeout = "15s")
expect_rpc(
    "browser.WindowManager/Floating",
    where = {"request": {"title": "Theme Builder", "alignment": 36}},
    timeout = "5s",
)
w = expect_window(method = "browser.WindowManager/Floating", timeout = "5s")

# Invoking the command again while the builder is open must not install a
# duplicate floating window. Interrupts are redraw requests from RichAdapter.
invoke_command(c, timeout = "15s")
wait_idle("300ms")
assert_no_unexpected_rpcs(ignore = ["browser.EventPublisher/Publish"])

# The initial Rich render contains the sample on the left and all 16 ANSI
# palette slots on the right.
out = render(w, width = 108, height = 34)
for expected in [
    "THEME BUILDER",
    "sample.py",
    "ANSI palette",
    "selected color",
    "black",
    "maroon",
    "green",
    "olive",
    "navy",
    "purple",
    "teal",
    "silver",
    "gray",
    "red",
    "lime",
    "yellow",
    "blue",
    "fuchsia",
    "aqua",
    "white",
]:
    if expected not in out:
        fail("expected %r in initial render, got:\n%s" % (expected, out))

# Select maroon and increase its red channel. The state change requests an
# interrupt and the rebuilt Rich view exposes the new hex value.
r = send_key(w, "<down><tab><right>")
if not r["handled"] or r["quit"]:
    fail("expected navigation to be handled without quitting")
expect_rpc(
    "browser.EventPublisher/Publish",
    where = {"ev": {"type": "TypeInterrupt"}},
    timeout = "5s",
)
out = render(w, width = 108, height = 34)
if "#ff2500" not in out:
    fail("expected maroon green channel to increase to #ff2500, got:\n" + out)

# Direct six-digit hex entry updates the same selected color.
r = send_key(w, "<enter>123abc<enter>")
if not r["handled"] or r["quit"]:
    fail("expected valid hex entry to be handled without quitting")
out = render(w, width = 108, height = 34)
if "#123abc" not in out:
    fail("expected direct hex value #123abc, got:\n" + out)

# Toggle the left panel from sample.py to generated Rune configuration and
# verify that the edited color is present in the output.
r = send_key(w, "y")
if not r["handled"] or r["quit"]:
    fail("expected y to toggle YAML without quitting")
out = render(w, width = 108, height = 34)
for expected in ["theme.yaml", "default_theme: mytheme", 'maroon: "#123abc"']:
    if expected not in out:
        fail("expected %r in YAML render, got:\n%s" % (expected, out))

# Ctrl-C copies the complete YAML through the platform clipboard command.
# The pytest launcher asserts the fake platform command's captured stdin.
r = send_key(w, "<c-c>")
if not r["handled"] or r["quit"]:
    fail("expected Ctrl-C to copy without quitting")
expect_rpc(
    "browser.Notifications/Notify",
    where = {"msg": "Copied to clipboard"},
    timeout = "5s",
)

# xsandbox's WIP headless browser currently consumes an inner floating
# handler's quit result, so send_key reports handled=true but quit=false.
# Prove that Escape really closed the builder by invoking the command again
# and requiring a second Floating install stream.
r = send_key(w, "<esc>")
if not r["handled"]:
    fail("expected Escape to be handled")
wait_idle("100ms")
invoke_command(c, timeout = "15s")
expect_rpc(
    "browser.WindowManager/Floating",
    where = {"request": {"title": "Theme Builder", "alignment": 36}},
    timeout = "5s",
)
