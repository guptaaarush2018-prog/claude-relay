# Nimbus: lightweight macOS browser (Swift + AppKit + WKWebView)

Build: `scripts/build.sh` (`--run` relaunches). SwiftPM + Command Line Tools, no Xcode. It signs with the "Nimbus Dev" self-signed identity; if the keychain prompt can't be answered, `NIMBUS_ADHOC=1`. It installs to `/Applications/Nimbus.app` and quits/relaunches the running copy; `NIMBUS_NO_INSTALL=1` keeps it in `build/`. Keychain "Always Allow" is bound to each build's cdhash, so every rebuild prompts again: rebuild sparingly while the user is using Nimbus.

To test without touching the running copy: copy the app, change its bundle id, re-sign, and run its binary with `CFFIXED_USER_HOME=<temp dir>` holding `Library/Application Support/Nimbus/agent.json` with another port.

## Where things are (`Sources/Nimbus/`)
AppDelegate (menus, session, windows, opening links from other apps); BrowserWindowController (tabs, nav UI, WK delegates, page dialogs via `present(_:for:)`, tab context menu `tabMenu`); Tab; TabBarView (all window chrome: tab strip, `VerticalTabsView`, mode switcher, omnibox); WebConfig (shared config, console capture, downloads, URL resolving); AgentServer / AgentAPI / AgentScripts (agent API); AgentWindow (Claude's view); Bookmarks / BookmarksUI; Modes (BrowserMode, ModeManager sleep sweep, FaviconStore, nimbus://newtab); ContentBlocker (ad blocker); Passwords / PasswordsUI; ChromeData (Chrome history and cookie import); History; FindBar; Suggestions; Settings (`Prefs`, `BrowsingData.clear`, `ClosureTarget`); Downloads; DevTools (private windows, Develop menu); Focus; FocusFilter; SystemIntegration.

## Rules and traps
- Never add an agent route that returns passwords.
- The user's windows, tabs and history are off limits to the agent API: no route lists, reads or changes them (the user asked for this on 2026-12-21). To see a page they mean, ask for its URL.
- Tab sleeping swaps the tab's WKWebView for a fresh one, so never cache `tab.webView` across an await or a selection change.
- Load URLs with `Tab.open(_:)`; build URLs from stored strings with `URLResolver.makeURL` (file:// and javascript: bookmarklets).
- Use `WKWebView.runJS`; the completion-handler JS APIs crash on this macOS.
- Never use KVC (`setValue(forKey:)`) for WebKit `_` SPI properties; call the selector. KVC fell back to ivar writes and crashed.
- Never read the Keychain on the main thread from passive UI: a pending prompt froze the whole browser. Passive vault reads use `peek()` + `unlockInBackground()`.
- Reading Chrome's folder needs the user to pick it in the open panel (`ChromeImport.requestAccess`); ad-hoc signing means the grant doesn't survive rebuilds. ChromeData follows the same rule.
- Agent view: the agent works in its own `BrowserWindowController(agent: true)`, shown inside the user's window or parked in a click-through `AgentNSWindow` behind everything (off-screen windows stop rendering). Use `hostWindow`, not `window`, for first responder and sheets. Closing Claude's last tab must go through `closeAgentBrowser()`; closing only the parking window left a dead view over the user's tabs. While the user has control, mutating routes on agent tabs return 409.
- Web Inspector always opens detached; docked, it hides behind the pinned web view.
- `POST /focus-filter` (FocusFilter.swift) serves the SchoologyAssistant focus lock with its own token in `focus-lock.json`, and answers with a count only. The agent token gets 401 there and the lock token works nowhere else. Keep that route's shape stable.

## Driving the browser (use this instead of agent-chrome MCP)
`bin/nimbus <route> [positional] [key=value…]` talks to a token-protected API on 127.0.0.1:17321 (creds in `~/Library/Application Support/Nimbus/agent.json`); Nimbus must be running with "Allow Agent Access" on. `nimbus help` lists every route. Typical loop: `open <url>` → `snapshot` → `click <ref>` / `type <ref> "text" submit=true` → `text`. Refs reset on every snapshot and page change. Need a login or CAPTCHA: `handoff "Please log in"`. To check UI changes use `window-shot` (screen capture is blocked).
