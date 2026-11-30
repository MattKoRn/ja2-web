# Web progression mod
Open **F8** (or Upgrades) inside the game. The overlay pauses the browser pump;
the offline report requires its Dismiss button. Fifty levelable upgrades are
grouped into Combat and Support, with five subtabs each. Levels are arbitrary
precision, except Mobility (20 per upgrade). Each subtab shares a real engine
modifier; the five upgrades have potency 1–5. Effective stats and damage are
bounded because JA2 uses fixed-width integer attributes.

Hostile kills by player mercs roll for a drop using accumulated active combat
time (one level per full ten minutes at the next hostile kill, with a fractional
roll for the remaining active combat time). Offline time is time between browser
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
`bash install-mod.sh` on Linux/macOS. Automatically installs Docker if needed, starts the engine, waits for Linux
containers to become available, and compiles WASM using the pinned builder.
Windows uses the signed official Docker Desktop installer and sets up WSL 2
when missing; macOS downloads Docker Desktop; Linux uses Docker's official
local-development installation script. Administrator/password prompts, Docker
license acceptance and a Windows restart may still require user action. If
prompted to restart, run the same installer again afterward. Requires x86-64
Windows/Linux or Intel/Apple silicon macOS (amd64 emulation on Apple silicon).
On Linux, existing Docker access is reused or sudo is used without changing group membership.
The script starts a loopback-only container on port 8795 and makes a desktop
shortcut. Select your own legally owned JA2 Data folder. Keep using the same
local URL to retain local saves and progression. The shortcut opens the browser;
Docker must be running. No separate upgrade app is used.

Run `node play/test-progression.mjs` to test the progression core.

## Automation and persistence refinements
Combat time carries across reloads and is consumed once per kill roll. Short
absences retain partial reward time, and visibility/page-cache events share one
absence timestamp. Disabling auto-play yields after the current merc finishes
(or after an active interrupt). Stationary mercs no longer continuously override
manual scrolling, and explicitly forced recenter requests still work. Damage
modifiers round to nearest and no longer reduce high-damage attacks when a
firepower upgrade is applied.

## Automation and quality-of-life update

F8 now includes optional low-health safety stop (35% of maximum health, living non-vehicle mercs in the sector) and centering on each new active friendly merc. Both options default off and persist independently of campaign saves. Low health disables automation until the player explicitly re-enables it; the existing AI turn boundary performs the handoff. The camera still uses the slide mechanism for movement and keeps enemy turns out of focus. The upgrade button shows the current automation setting; the overlay displays effective caps and remaining offline reward time. Escape closes upgrades, while the offline report still requires Dismiss. Rewardless absences under one minute do not open a report; partial time carries over. Clock rollback preserves the last recorded high-water timestamp to prevent replaying already credited time. All progression remains browser-local; offline battles are not simulated.


## Automation and reward controls

The low-health stop has selectable thresholds of 20%, 35%, 50% or 65% (35% by default). Camera-only-during-auto is optional and defaults off; when enabled, manual play uses the vanilla camera. Camera targets must be active and have a valid grid. The F8 button shows both automation states. Existing preferences and levels migrate without resetting.

The upgrade list previews the next level's actual marginal engine bonus, including rounded-zero gains and caps. Combat kills now grant a level for every full ten-minute interval accumulated since the last eligible kill, plus a fractional chance for the remainder. No rewards are generated by rapid zero-time kills. Only consecutive active combat ticks contribute. Offline reports can optionally be hidden when no levels are earned; partial credit is retained. Large elapsed intervals use exact integer arithmetic. Offline combat is still not simulated; progression still assumes one active game tab.


## Auto-combat engine handoff fix

Auto-combat now uses the normal tactical combat entry point when hostile presence is already known and the player is in a safe movement UI state. It attempts this once per enemy-presence episode to avoid repeated forced turn-based transitions. In combat, automated mercs use seek-enemy orders during action selection, unlimited roaming range (normal movement AP and path constraints still apply), and replan when new opponents appear. Original orders are restored after decision-making. Unknown enemy locations are not revealed. F8 displays the engine-reported state, distinguishing an enabled preference from actual AI control, waiting for contact, and an incompatible WASM engine. Rebuild the WASM engine to use these changes.


## Mid-battle save and automation handoff

Browser AI ownership is now runtime-only. Loading a battle clears stale non-scripted player AI-control flags and unfinished AI actions without refreshing APs, changing the team turn, or clearing interrupts. Automation starts from the loaded tactical screen (after fade/placement), selecting eligible mercs with unspent APs from the current roster, prioritizing those who see enemies. Completed mercs yield to the same live-roster scheduler rather than a potentially stale NPC AI list. Ordinary speech no longer blocks automation in an existing battle; scripted actions, actual conversations, active attacks and manual action locks remain respected. Off returns control at the next merc boundary. Vehicles, robots and escorted NPCs are excluded from automatic control.

The status bridge now requires protocol 2, so the updated page reports an incompatible engine if an older WASM build is still loaded. It does not report older automation as running. Player turn timer counters are no longer updated by the NPC progress bar during browser automation.


## Compatible local engine

The local launcher no longer downloads the upstream Virtastic binary. It compiles the fork with Docker and caches the result by source content, or accepts an explicitly supplied compatible fork bundle/directory. The explicit protocol export is checked at build, staging and browser startup. The localhost save origin remains unchanged. Use `Play-JA2.cmd --build-engine` (Windows) or `python3 play-local.py --build-engine` to force a rebuild.


## Native local build (supersedes the Docker launcher)

The launcher and both local installers no longer use Docker. Windows builds inside WSL Ubuntu or Debian; Linux/macOS use the host shell. The helper installs prerequisites, stages pinned Emscripten 6.0.1 and Rust nightly-2026-07-02, mirrors source to a local workspace and retains incremental Ninja objects. Commercial game data is excluded. The engine is cached by source content and checked for its auto-combat export. The local HTTP origin remains unchanged. Use `--build-engine` to force compilation. Production container recipes remain separate.


## Native Windows compiler (supersedes WSL)

Windows now uses its own Python-driven toolchain setup and CMake/Ninja build, not WSL. Missing host tools are installed using winget and the pinned Emscripten SDK/Rust nightly are installed separately. The Rust host is x64 MSVC; the target remains wasm32-unknown-emscripten. Compiler objects and tools are cached under LOCALAPPDATA. The launcher keeps the same localhost origin and rejects incompatible engine binaries.
