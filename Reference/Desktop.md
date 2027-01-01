# Desktop guide

[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)

## Verify desktop controls

Use the [window control standard](../Engineering_Standards/UI_STANDARD.md#desktop-window-controls) when a desktop interface changes. Make the regular project build or test command exercise the real controls, stop on failure and write fresh measurements only after success. Then run the following command from Agent Core against the trusted, idle Git checkout.

```sh
python -B Tools/core.py verify --repo PROJECT --desktop
```

Plain `verify --repo` and Core Desk diagnosis include this check automatically for a root `Desktop_Windows.json` or recognized tracked or staged files. Hints include Window elements in XAML, WPF or WinForms WinExe projects, common Tk or Qt Python entry points and Electron packages with a main entry. Detection examines the first 64 KiB of each candidate and checks Git blobs up to 1 MiB for markers hidden by working edits. Keep `--desktop` in project verification so an unfamiliar stack or a missing inventory cannot silently skip this check.

1. Commit a reviewed `Desktop_Windows.json` at the project root. Name every affected window, all relevant tracked source, test and build inputs, and distinct build files. Use literal root-relative paths with forward slashes. Include every detected input. Omit `packaged` only for a project without a package. The optional metrics below are illustrative, in logical pixels.

```json
{
  "version": 1,
  "sources": ["Main.xaml", "App.cs", "WindowTests.cs"],
  "builds": {"development": "_build/Dev.exe", "packaged": "_build/App.exe"},
  "windows": {
    "main": {"kind": "main", "metrics": {"height": 40, "size": 32, "gap": 4, "right": 12}},
    "about": {"kind": "dialog", "reason": "Fixed information dialog with only a close action"}
  }
}
```

2. Ignore `_build/Desktop_Controls.json` in Git. Invalidate it before building. Write UTF-8 JSON with `version` 1, `inputs` mapping the inventory path and each source path to the SHA-256 of its current bytes, and `builds` keyed as in the inventory. Each build has its file's `sha256` and a `windows` object keyed by window name. Both JSON files must fit within 1 MiB each.
3. For each main window report boolean `effects` for minimize, maximize, restore and close from observed actions. Include `states.normal` with minimize, maximize and close, and `states.maximized` with minimize, restore and close. A documented close-only dialog has only the normal state and close action. Each state reports the title bar's `width`, `height` and `controls` keyed by action. Each control reports a visible `rect` of `[left, top, width, height]` relative to the bar and a boolean `hit` from input testing. Metrics check centered square targets with a one-unit tolerance. See the [executable example](../Tools/Tests/test_desktop.py).

Require exit zero and `desktop.status` equal to `PASS`. A `DESKTOP_CONTROLS` finding gives the reason, sets the workspace to `REVIEW` and returns exit 1. Missing evidence stays `UNVERIFIED`. Rebuild and repeat the checks after changes. The verifier reads files locally and does not launch project code. Hashes bind measurements to files but cannot authenticate a producer, discover every window or establish visual acceptance. Review the inventory and native test coverage separately.

### Automatic desktop verifier refresh

For hosts already configured to synchronize Core and its shared verifier, use the existing sync or project entry point. No separate user command is needed. A source fetch alone only changes the mirror. The local host must perform the offline step.

1. After a successful startup or scheduled sync, resolve the full local `refs/agent-core/verified` commit. Use it even when a code-only change leaves the rules version unchanged. Release the database write lock before checking files. Keep prompt notifications free of Git and network calls.
2. Use a locally reviewed copy of [the offline installer](../Tools/sync_desktop.py). For an existing mirror, the reviewed Git blob at `709e8ddf09145ddae8570916063d4bb28dc789ec:Tools/sync_desktop.py` has SHA-256 `944e2aac698b781504939a9e3c3f90bf1fa11d7c98b670b497df8e66c64bbb37`. Check the raw bytes against an independently approved pin before use. Keep the installer pin separate from the changing target commit. Never execute arbitrary code from a newly fetched branch.
3. Have the host invoke the reviewed installer with Python 3.12 or later, isolated mode, bytecode disabled and `--commit FULL_VERIFIED_SHA --apply`. It validates an existing copy, stages raw Git files, preserves the previous copy and checks the result. Check the exit status and the exact installed revision. A repeated successful check must leave the files and backup count unchanged.
4. On older installations that only synchronize the mirror, the authorized project agent performs this local step at project entry. A build that consumes a managed copy must check it before use. Preserve independent pinned checks. Leave unmanaged machines on their project-native path. Do not install hooks or change machine trust.
5. Keep the last verified copy on network failure. On a busy lock, mismatched ref, modified installation or incomplete checkout, keep the existing files, report the unresolved check and retry on the next successful sync. Never mark a failed gate as passed.

Test the normal trigger with a stale installation, repeat it unchanged, then exercise a modified copy and offline fallback. Check the mirror, `desktop-current/Revision.json`, installed bytes and the consuming build independently. The explicit commands below remain available for diagnosis.

## Verify desktop interactions

Use the same `verify --repo PROJECT`, `--desktop` or Core Desk diagnosis across projects. No per-project instruction or new switch is needed. Run from the current reviewed Core checkout. For a shared Codex installation with a reviewed copy at `~/.codex/agent-core/desktop-current`, use its `Tools/core.py` with the same arguments. Retain older pinned checks and verify the shared copy against the reviewed revision before use.

On each PC with a preconfigured bare mirror at `~/.codex/agent-core/repository.git`, use Python 3.12 or later from the reviewed checkout. Replace `FULL_REVIEWED_SHA` with the full commit ID already verified on that PC as `refs/agent-core/verified`.

```sh
python -I -B Tools/sync_desktop.py --commit FULL_REVIEWED_SHA
python -I -B Tools/sync_desktop.py --commit FULL_REVIEWED_SHA --apply
```

The first command previews the refresh. The second installs the exact Git files and keeps the previous copy in a unique sibling directory. Run the preview again to confirm `CURRENT`. The helper works offline, leaves hooks unchanged and refuses modified installations or a rollback to older or unrelated history. Resolve discrepancies before retrying.

Once a desktop workspace is identified, Core checks tracked and staged application sources for common Tk and Qt selectors, Qt Designer, XAML, WinForms, QML and Electron controls, numeric steppers, playback buttons and Light/Dark/System options. It checks each detected category separately. A missing inventory, uncovered input or missing measurement blocks acceptance. A caption-only project without these signals keeps its previous checks. Core never runs application code to discover controls.

Discovery is a hint. It reads up to 1 MiB per candidate, including differing Git versions up to that size. It skips conventional test, documentation and dependency paths. Web sources are considered only for Electron or when listed in the desktop inventory. Register custom, generated, split or localized controls explicitly. Review the actual inventory even when detection finds one control. A project still needs native tests to produce observations.

Keep the existing [window inventory and controls report](#verify-desktop-controls) at version 1. Include the interaction tests and relevant sources in that inventory. Commit a separate reviewed `Desktop_Interactions.json` at the project root. Omit an unused section from the plan and each build.

```json
{
  "version": 1,
  "pulldowns": {"appearance": ["system", "light", "dark"]},
  "appearance": {
    "main": {"light": "#FFFFFF", "dark": "#18191B"},
    "settings": {"light": "#F5F5F6", "dark": "#292B2F"}
  }
}
```

List at least two distinct nonempty option IDs in display order for each pull-down. For appearance, pin the expected colors of at least two independent rendered surfaces. Use distinct light and dark `#RRGGBB` values for each surface.

Ignore `_build/Desktop_Interactions.json` in Git. Regenerate it from native tests after the controls report. Write UTF-8 JSON with three fields.

- `version` is 1.
- `inputs` maps `Desktop_Interactions.json` and `_build/Desktop_Controls.json` to the lowercase SHA-256 digest of each file's current bytes.
- `builds` contains every declared build label, such as `development` and `packaged`. Each build object has the same `sha256` as its controls report entry and the observations for each declared section.

**Numeric and playback controls.** Use the [button and numeric input standard](../Engineering_Standards/UI_STANDARD.md#button-shapes-and-numeric-inputs). For a player with one stepper and one playback button, add the following sections to the plan. List the other affected controls by distinct ID.

```json
{
  "spinners": {"gain": {"minimum": -1, "maximum": 1, "step": 0.05}},
  "transports": ["play"]
}
```

Each build records `spinners.gain.light` and `spinners.gain.dark`. Observe the glyphs from the rendered field. Check that the targets are separate. Starting at `before`, click up and down, then press Up and Down. At each limit, try to step past it and record the retained value. A typical row follows.

```json
{
  "up_visible": true, "down_visible": true, "separate_targets": true,
  "before": 0.15, "up": 0.20, "down": 0.15, "key_up": 0.20, "key_down": 0.15,
  "at_minimum": -1, "at_maximum": 1
}
```

Each build also records `transports.play.light` and `transports.play.dark`, for example `{"normal":6,"hover":6,"pressed":6,"focus":6}`. Measure the visible contour of each state in logical pixels. Check the keyboard focus outline separately from pointer hover. The compact reference allows one logical pixel of measurement error. A completely transparent idle action can use `null` for `normal` only. At 150% scale convert a measured 9 device pixels to 6 logical pixels. Keep the independently reviewed native screenshots and regressions. An observation validator cannot tell whether a test actually sampled the screen.

**Clone identity.** For desktop Python products with a named Windows build wrapper, test the actual checkout before relying on an executable. Core detects a separator mismatch such as `Demo_Player` and `DemoPlayer` when the wrapper, launcher, package and deployment icon are all tracked. A command-line project with only a naming difference stays outside desktop discovery. Single-file apps keep their native checks. A committed identity section remains required if an input later disappears.

Include all four files and any coexisting version declarations in the window inventory as sources or build paths. Use one `rem Agent-Studio-Source: DemoPlayer.py` declaration in `Build_DemoPlayer.cmd`. Keep the packaged name `DemoPlayer.exe`. Check the repository-named clone even when users also have older product-named folders. Add the following section to the interaction plan.

```json
{
  "identity": {
    "folder": "Demo_Player", "product": "DemoPlayer",
    "version_file": "_project/src/demoplayer/__init__.py",
    "icon": "_project/assets/icons/DemoPlayer.ico"
  }
}
```

Each build records `identity` with the actual `folder`, `product`, displayed `version` without a leading v, lowercase `icon_sha256` of the actual ICO and `icon_visible` from the rendered control. The plan keeps the canonical repository name. A product-named checkout is valid. A linked worktree may use another name when Git confirms the primary checkout uses one of these two names. Regenerate evidence with the observed name in each location.

Verification checks for one unambiguous literal application version in the package, a single compatible launcher, a bounded ICO directory and matching measurements. It checks both names for conflicts in root and `_project/src` launchers and packages under the root, `src`, `_project/src` and `SourceCode`. For a root `pyproject.toml`, use Python 3.11 or newer to compare `[project].version`. Native tests must still decode the image and verify the [project row and fallback behavior](../Engineering_Standards/ICONS.md#build-and-verification). Other layouts use their project's native checks.

### Language selection

Use the existing pull-down measurements. For example, include `"ui_language": ["en", "ko", "ja"]` in `pulldowns` for English, Korean and Japanese. Use stable codes in the actual display order. For multiple surfaces use IDs such as `ui_language.light` and `ui_language.dark`. A Python combo called `ui_language_box` or XAML combo named `UiLanguage` requires a `ui_language` entry. The verifier checks these IDs in every measured build. Generic names such as `language` may refer to programming languages or content and retain their existing checks. Register other display-language controls explicitly. For a product with an explicitly different approved locale set, document the decision in the project and use `ui_language.custom` or `ui_language.custom.light` with the actual options. Selection, visibility, persistence in the control and keyboard checks remain mandatory.

A selector check proves only interaction. Also change each language, save, reopen and check real labels, menu actions and dialog results in the native tests. Confirm that changing language leaves a project named like a command unchanged. Exercise missing translations and selected text at increased scale. Keep language checks in the application build so checks for unrelated work remain unchanged.

**Pull-downs.** In each build's `pulldowns` object, record a result for each declared control. For example, `appearance` can contain the following measurements.

```json
{
  "arrow_visible": true, "arrow_open": true, "field_open": true,
  "keyboard_open": true, "popup_unclipped": true,
  "items": ["system", "light", "dark"],
  "before": "system", "chosen": "dark", "selected": "dark", "displayed": "dark",
  "closed": true, "reopened": "dark", "after_escape": "dark", "escape_closed": true
}
```

**Appearance.** In each build's `appearance` array, record seven observations in order from one running instance. Use this shape for each row, sampling the actual settings control, effective theme and rendered colors after the event.

```json
{"event":"select","instance":"run-1","selected":"light","system":"light","effective":"light","surfaces":{"main":"#FFFFFF","settings":"#F5F5F6"}}
```

| Event | Selected mode | System appearance | Expected effective theme |
| --- | --- | --- | --- |
| `select` | light | light | light |
| `system_change` | light | dark | light |
| `select` | dark | dark | dark |
| `system_change` | dark | light | dark |
| `select` | system | light | light |
| `system_change` | system | dark | dark |
| `system_change` | system | light | light |

To require the plan even when discovery has no match, run `python -I -B Tools/core.py verify --repo PROJECT --desktop-interactions`. This implies `--desktop`. For applicable interactions require exit zero and `PASS` for both `desktop.status` and `desktop.interactions`. A legacy result without `desktop.interactions` covers only the window checks. Keep [rendered design checks](Release_and_Design.md#verify-a-rendered-design) for UI changes.

## Preserve neighboring controls

Before changing a shared style or focus handler, record the requested surface, action and intended difference. List the affected controls, including siblings that share the handler. Use the last accepted build as the baseline. Compare every changed visual assertion with the request, including changes inherited from a new merge base. A test edited alongside the implementation cannot establish approval.

Exercise the requested interaction and an adjacent control that must stay unchanged. Capture pointer entry and exit, the state after closing by click and moving away, keyboard focus, Escape and window reactivation. Check focus visibility independently. Include both controls in the existing native checks for the affected views, themes, scales and builds. For an approved shared redesign, identify each additional control and which states may change.

Use the existing interaction plan and observations to compare traces. Add a `control_states` section for shared changes. The verifier checks declared controls. It cannot discover shared selectors, infer consent or inspect pixels. Review the baseline and request references independently of the observations.

- In the plan, `baseline` identifies the accepted build. `controls` maps at least two distinct control IDs to their accepted state strings for `enter`, `leave`, `click_close`, `keyboard`, `escape` and `reactivate`. Use stable values from independent native measurements, such as `outline` or `filled`. Include the view, theme and scale in the IDs when needed.
- `changes` maps only requested IDs to a nonempty `request` reference and the affected `states`. For example, `{"menu": {"request": "Menu hover review", "states": {"enter": "inset"}}}` permits one change. All other states, including those of a neighboring search button, retain their baseline values.
- In each build report, `control_states` maps those same IDs to the six observed states and `focus_visible` (a boolean measured during keyboard navigation). A missing control, invisible keyboard focus or any unapproved difference fails the comparison. Keep the [menu checks](#verify-context-menu-hover) too.
- Report installed runs separately from development builds, isolated packages and synthetic tests. A passing synthetic comparison tests the verifier only.

## Verify context menu hover

The desktop verifier does not sample menu rows. Include these [hover checks](../Engineering_Standards/UI_STANDARD.md#context-menu-hover) in the project's native tests. Record the menu entry point, build, effective theme, display scale and result in the existing test log.

1. Open each application-owned context menu and submenu from its actual entry point in development and packaged builds. Include temporary edit menus and the tray. Use disposable content and isolated input. Keep system-owned menus outside this result.
2. Move the pointer from an idle area to an enabled row, then to a sibling and out. Sample the interior, leading edge and border away from text and icons. Compare the active row with the independently reviewed neutral fill. Check that the previous row returns to idle and the label, icon, row bounds and hit area stay fixed. Include a failing regression with an accent fill or a leading stripe and a passing neutral example.
3. Confirm that disabled rows and separators never highlight or activate. Check that hovering preserves checked state. Exercise keyboard navigation, visible focus, submenu entry, Escape dismissal and a harmless action. Verify its actual target.
4. Repeat in Light and Dark at supported DPI scales. In System mode, trigger both appearance transitions with an isolated event source and reopen the menus. Verify the resulting colors without changing machine settings. Distinguish simulated transitions from observed host changes.
