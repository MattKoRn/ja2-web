# Web progression mod
Open **F8** (or Upgrades) inside the game. The overlay pauses the browser pump;
the offline report requires its Dismiss button. Fifty levelable upgrades are
grouped into Combat and Support, with five subtabs each. Levels are arbitrary
precision, except Mobility (20 per upgrade). Each subtab shares a real engine
modifier; the five upgrades have potency 1–5. Effective stats and damage are
bounded because JA2 uses fixed-width integer attributes.

Hostile kills by player mercs roll for a drop using accumulated active combat
time (approximately one per ten minutes while regularly killing, not a guaranteed
timer; a six-second minimum per kill). Offline time is time between browser
sessions or while hidden, and earns one upgrade per ten minutes with a randomized
initial phase. Long absences are processed in bulk; no duration cap. No battles
are simulated offline. Drop messages are shown in-game. Browser localStorage
stores progression independently of campaign saves, per browser profile and
site origin. Use one game tab at a time; clearing site data deletes progression.

Auto-play uses JA2's existing tactical AI list during player turns. The camera
uses its existing slide mechanism for player mercs when they leave the viewport
and suppresses hostile locator pans during combat. It retains the friendly view
on opposing turns. This is not a continuously centered cinematic camera. Named quest NPCs and creatures are not rescaled;
unnamed army/militia soldiers receive randomized instance attributes based on
the current player roster. Militia-only strategic encounters still use the
original resolver. Auto-play and camera can be disabled in the F8 menu.

Install locally with `install-mod.cmd` on Windows (double click) or
`bash install-mod.sh` on Linux/macOS. Requires a running Docker installation
and x86-64-compatible Docker engine; the existing pinned builder compiles WASM.
The script starts a loopback-only container on port 8795 and makes a desktop
shortcut. Select your own legally owned JA2 Data folder. Keep using the same
local URL to retain local saves and progression. The shortcut opens the browser;
Docker must be running. No separate upgrade app is used.

Run `node play/test-progression.mjs` to test the progression core.
