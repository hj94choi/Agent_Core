# UI and UX Standard

Design compact, readable, accessible applications around their actual tasks. The following patterns are technology-neutral reference designs; apply them selectively rather than copying one application's layout into another.

## Choosing a design direction

For a new or changed interface, identify each affected role in the content area, dialogs and window frame. Match labels, inputs, buttons, rows and status text to the project's accepted styles or comparable controls. Where no counterpart exists, use the [visual system](#visual-system) as a starting point. Apply the [readability and spacing checks](#readability-and-spacing-in-applications-and-on-the-web) when defining shared styles and check where local or platform defaults override them.

For desktop work, [resolve the title bar](#desktop-window-controls) for each affected window before implementation, including dialogs and companion windows. Include the frame in the acceptance criteria even if the framework draws it. Inventory affected [pull-downs and appearance controls](#pull-down-and-appearance-checks) at the same time. Use the current reviewed Core workspace check across projects. No extra prompt or project instruction is needed.

Before a desktop build on a managed host, [align the shared verifier](../Reference/Desktop.md#automatic-desktop-verifier-refresh) with the verified local source automatically. Confirm the installed contents even if the version string matches. Keep independent pinned checks in place.

When a fix touches a shared style or focus handler, [check neighboring controls](../Reference/Desktop.md#preserve-neighboring-controls) against the last accepted build. Identify the requested difference and controls that must stay unchanged before editing. Treat a changed expectation as a separate review decision. Preserve visible keyboard focus and existing product choices.

For a focused fix, preserve the accepted layout outside the affected path. For a redesign, separate the principles users rely on from the presentation they want to change. Compare the current view, a small refinement and a different interaction with the same representative content. Look for one relevant improvement in current platform guidance or comparable products. Record the source, date and reason for adopting or rejecting it. Keep personal preferences in their approved context.

For example, compare an expanding log with a fixed summary and an optional separate log view. Measure steps to diagnose a failure, visible rows and movement of primary controls. Check narrow widths, scaling, keyboard navigation, non-color cues and recovery after an error. Explain the strongest drawback of the recommended option and what result would change it. Apply the choice to the requested scope. Verify the [rendered result and interaction](#verification) before claiming improvement.

## Compact actions across desktop and web

Start with the most frequent task. Reuse the family's type roles, spacing, controls and [icon conventions](ICONS.md#family-and-interface-icons) in the product's own layout. Prefer one clearly identifiable next action per group. Let quieter actions share a baseline. Remove repeated headings, large empty rows and redundant instructions before reducing text or click areas. Put related controls together and leave a larger gap between groups. Keep exceptional options discoverable under a named disclosure.

Use the shortest familiar verb that predicts the result. Add the object when nearby actions could be confused. For example, “Save” works beside one preset. Keep “Save copy” distinct from “Overwrite”. Give the same operation the same name in navigation, shortcuts, menus and help. Preserve the target, scope and consequence of consent, payment, recovery and deletion. Keep fuller explanations available to keyboard, touch and assistive technology users. A tooltip alone cannot carry an essential distinction.

For the same command in comparable toolbars, reuse its glyph, label treatment, relative order and hit area. A familiar symbol can stand alone when its meaning and target are clear. Supply an accessible name, keyboard access and a discoverable explanation with the shortcut when available. Keep visible words for ambiguous or consequential choices. A compact toolbar and a platform menu may use different presentations while retaining the same command name and meaning.

Size peer controls together. Center icons inside equal targets. For a pair such as Cancel and Save, use short text, a shared height and a common width that fits the longer label. Emphasize the primary action with the established visual treatment. Omit a decorative check mark that would widen only one button. Grow or reflow the group for translation and text scaling. Follow platform conventions and the product's input needs when choosing dimensions.

Check whether someone can identify the action, predict its effect and find the resulting state without opening help. Compare sibling views using the same data, including empty, busy, error and completed states. Test the longest translated labels at the narrowest supported width and at increased text size. Let groups reflow or stack before clipping text or shrinking hit targets.

## Workspace layout

A sidebar workspace is appropriate for multi-function management tools:

```text
+----------------------------------------------------------+
| Native window title and window controls                   |
+----------------+-----------------------------------------+
| Navigation     | Page title          Primary action       |
| Search         | Inputs / filters / toolbar               |
| Overview       |                                          |
| Tasks          | Main list / tree / table / content       |
| Settings       | Primary and secondary actions            |
+----------------+-----------------------------------------+
| Task state / selection / progress / Logs                  |
+----------------------------------------------------------+
| Optional full-width log panel                            |
+----------------------------------------------------------+
```

Use short navigation labels, meaningful icons and a clear active page. Keep Settings at a stable location. Separate page titles, inputs, content and actions. Add summary cards only when actual data helps the user; never invent values for unqueried state. Use one-line dense rows by default when sufficient, with optional secondary information, neutral tags, overflow indication and full tooltips. Preserve existing sorting, filtering, selection and navigation behavior.

Single-purpose utilities, dialogs, data-intensive analysis and realtime overlays may use simpler or more suitable structures. Do not force a sidebar, cards or a footer where the work does not benefit.

## Stable layout and task state

- Use a single full-width footer for multi-function workspaces. Show actual status, selection count, relevant verification, progress and log control, without duplicating dashboard values.
- Keep individual entries and warnings in the list when they are already visible there. Use the footer for useful totals, settings or status that the list cannot convey. If an action affects a different item from the selection, identify its actual target at the action and in any relevant history. Make the information available without hovering. Avoid an unlabeled second copy of a row.
- Reserve space for changing status and progress so primary controls do not move. Hide irrelevant idle progress where appropriate.
- Put expandable logs below the base workspace as a sibling panel. Opening and closing logs must not move or resize the base sidebar, content, footer or primary buttons.
- In maximized windows or when screen space is insufficient, use an equivalent non-modal log view without losing data or compressing the base layout. Do not persist temporary automatic expansion as the user's preferred base size.
- Separate automatic task logs from interactive terminals. Navigation alone must not trigger builds, writes, network requests or deletion.

## Visual system

Use semantic tokens for backgrounds, navigation, surfaces, inputs, borders, text, focus, selection, disabled state and primary actions. Keep a consistent hierarchy, spacing, control height and icon treatment. Use emphasis for the primary action, neutral styles for secondary controls and text/icons in addition to color for states. Verify actual contrast and keyboard focus in supported themes.

A possible compact starting point (logical pixels; adjust to actual fonts, platform and content):

| Element | Suggested starting value |
| --- | --- |
| Outer margin | 8 |
| Spacing | 4, 8, 12 or 16 |
| Ordinary control height | 28–32 |
| Navigation control height | 34 or more |
| Page title | 19–21, semibold |
| Navigation icon | 16 |
| Card/control corner radius | 8/6 |
| Single-line row | 28 or more, based on font metrics |

Use English for repository prose. Keep application languages separate from repository text. Unless the product explicitly requires a different set, offer English, Korean and Japanese, persist the selection and state when it takes effect. Verify actual labels after reopening, including settings, secondary windows, menus, progress, errors and tooltips. Keep command keys independent of display text. Preserve user content, paths, product names and raw diagnostics. Include a [language selector](../Reference/Desktop.md#language-selection) in applicable desktop evidence.

Use system fonts and suitable language fallbacks. Determine minimum size, scrolling and panel collapse from actual content, font metrics, DPI and available display area. Avoid excessive animation, borders, shadows and decoration. A theme is supported only when implemented and verified.

### Readability and spacing in applications and on the web

Name the task the user finds difficult, such as matching a value to its heading or distinguishing two groups at a glance. Compare the affected view with an accepted counterpart in the same product. If a view is missing, state which conclusions remain provisional.

- **Preserve the visual baseline.** For a spacing correction, keep the font family and fallback, size, weight, line height, surface opacity and emphasis of each role. Change them for a demonstrated problem or requested redesign. Check the same roles in adjacent windows, panels and pages. For new surfaces, start with a small set of shared roles and test the actual fonts and scripts.
- **Measure visible gaps.** Inspect text, icons, badges and controls on both axes. Include nested padding, alignment, transparent icon insets, line boxes and scrollbar space. Compare gaps within groups, between groups and at outer edges. Move spare room to crowded areas while protecting readable line lengths, stable numeric alignment, content growth, focus rings and hit targets.
- **Check grouping.** Two 40-unit groups centered in adjacent 44-unit columns leave 4 units between them. If icons within each group are also 4 units apart, all the icons appear equally related. Widening each column to 52 units creates a 12-unit gap without resizing the icons. Derive actual targets from the content and reference.
- **Preserve meaning.** Reuse accessible state cues. If color alone is insufficient, consider a compact shape with an accessible name. Keep unrelated fields free of duplicate labels. On translucent surfaces, check boundaries against bright, dark and busy backgrounds with fills and markers present. Inspect inherited opacity, clipping and scaling. Keep guides distinct from active regions.


## Desktop verifier alignment

On hosts with automatic Core and desktop updates, align the shared verifier with the verified local revision during synchronization. On older hosts check automatically at project entry and before desktop builds. Follow the [reviewed offline refresh procedure](../Reference/Desktop.md#automatic-desktop-verifier-refresh) within existing authority. Preserve local edits, pinned checks and machine trust. Report a verifier failure separately from source freshness.

## Desktop window controls

Before implementation, resolve the title bar against applicable project and owner references. Check each action separately from the content area. Confirm visible bounds, hit targets and actual effects in the running application and each applicable packaged build. Explain intentional omissions. Missing evidence leaves the affected action unverified and must fail the project check automatically.

Start with the window's intended behavior and the approved design for its role. A matching project or owner reference already selects the caption style. Apply it without waiting for the request to repeat it. Use native controls where the platform requires them or no design is specified. Record the reason for any departure, including accessibility constraints.

For a resizable main window, expect minimize, maximize, restore and close. List the expected actions before inspecting the implementation. Account for each action, even when maximize and restore share a button. Document exceptions by role, such as a fixed dialog with only a close button or an application that closes to the tray.

Include these checks in the regular project build or test command. Fail it on a missing control, a blocked or empty target, or an action with the wrong effect. Record each window and applicable build before measuring them. Use [desktop verification](../Reference/Desktop.md#verify-desktop-controls) to reject incomplete or stale measurements. Exercise one omission per action and a correct window in regression tests.

### Custom title bars

Fit the title bar to the outer frame. Follow the top corners and keep the lower edge flush with the content. Place the icon and title on the left and the window controls on the right. Keep hover and press effects restrained, avoid persistent mouse-focus borders and retain visible keyboard focus. Preserve moving, resizing and supported native Snap behavior. Verify appearance, DPI and accessibility on supported hosts separately from simulated checks.

## Appearance modes and shared dark reference tokens

For new or approved redesigns of applicable desktop management interfaces, provide System (Auto), Light and Dark in the general appearance settings when supported. Default to System for an unset preference on supported platforms and retain existing explicit choices. Use platform theme-change notifications; manual choices must not be overwritten by OS changes. Use shared semantic tokens across existing/new/hidden windows, dialogs, headers, icons and text without polling or unnecessary reconstruction. Do not claim unsupported or unverified modes. Document a suitable fallback.

| Role | Dark reference |
| --- | --- |
| Window | `#111318` |
| Navigation | `#16181D` |
| Surface / card | `#1A1D25` |
| Input / content | `#15171D` |
| Header / menu | `#20232D` |
| Footer | `#16181F` |
| Border | `#2C303B` |
| Control | `#242833` |
| Control border | `#363B49` |
| Primary action | `#555FC0` |
| Primary hover | `#626CCC` |
| Navigation selected | `#292D3B` |
| Row selection | `#36466F` |
| Main text | `#E5E7EF` |
| Heading | `#F0F1F5` |
| Secondary text | `#AEB6C8` |
| Muted text | `#A0A7B7` |
| Focus / icon | `#A3AAFF` |
| Active tab underline | `#929CFF` |
| Disabled text | `#8B90A0` |

Use the dark tokens as the shared reference for applicable workspaces; approved project-specific layouts and accessibility needs may differ. Do not rely on red/green alone to distinguish states. With preview/Save/Cancel settings, preview immediately, persist on Save and restore the saved selection on Cancel/Close. Clearly distinguish immediate-save designs. Include appearance in full settings transfer, separate from data-only export. Check startup/restart, both OS theme transitions, manual selection, existing and invalid settings, save/cancel when applicable, multiple windows and contrast. No framework change or shared runtime dependency is implied.

### Button shapes and numeric inputs

Use compact rectangular buttons with a 6 logical px corner radius for ordinary and playback actions. Follow the same contour for hover, press, selection and keyboard focus. Avoid circular or pill-shaped buttons, circular highlights and focus halos. An idle icon action may have a transparent background. Keep focus visible when the pointer leaves. Apply the same treatment in compact players and secondary windows. Symbols, artwork, radio indicators and system accessibility cues have separate roles. Preserve required platform behavior and document approved differences.

Keep the number, suffix and step controls in one field. Reserve a trailing area for two distinct targets. Center an upward and a downward chevron in their respective halves. Use the same stroke, contrast and alignment as the pull-down indicator. Avoid raised miniature frames or a separate border around each arrow. Give each half local hover and press feedback. Preserve direct entry, keyboard stepping, a readable disabled state and the configured range. Scale the target and glyph once.

In each supported theme and display scale, sample rendered pixels inside each target independently of its border. Reject a blank, clipped, reversed or indistinguishable arrow even when clicking changes the value. Check the two targets separately. Click up and down, repeat with the arrow keys and try to go beyond both limits. Include fractional steps and negative values where supported. Check button corners on the rendered background and focus outline. Include a working control with a missing arrow and a correctly sized button with a circular hover fill as failing regressions.

Use the [desktop interaction check](../Reference/Desktop.md#verify-desktop-interactions) with the normal project tests. Record custom controls explicitly when source detection misses them. Keep visual comparisons independent of the widget's own style constants.

### Pull-down and appearance checks

Use a single centered downward chevron in the trailing area of the field. Reserve room for the longest label, keep the arrow clear of the border and avoid an extra raised frame. Confirm the arrow is visible in both light and dark treatments. Click the arrow, click the field and use the keyboard in separate trials starting from a closed state. Each action must open a visible, unclipped popup with the expected options in order. Choose a different option. Verify the selected value, displayed label and popup dismissal. Reopen it and press Escape. Verify dismissal and the retained selection. Map localized labels to stable IDs from the actual displayed text.

For [appearance modes](#appearance-modes-and-shared-dark-reference-tokens), inspect both the settings control and the rendered application. Compare independently sampled colors in the main view, settings, popups and other affected surfaces, including hidden windows when reopened. Keep the application running. Explicit Light and Dark choices must remain active when the system appearance changes. System must follow both transitions without restarting or reselecting it. Exercise the notification path with an isolated event source. Record simulated and real host coverage separately in the existing test log. Leave machine settings untouched.

Run the current reviewed Core [desktop check](../Reference/Desktop.md#verify-desktop-interactions) on the project after its normal tests. It detects common controls automatically and requires evidence for each detected category on every build. Keep any required older caption check. If a pinned tool only checks window buttons, also run the current check. Use the reviewed shared installation when available. For custom controls or missed detections, register the interactions explicitly. A missing check or an older caption-only result leaves interactions unverified.

## Interaction and accessibility

For a reported regression, trace the responsible default, rendering path and existing checks. Add a native regression to the regular test or build entry point. Confirm that it catches the old failure. A passing caption or theme check alone says nothing about text clipping, menus, persistence or update feedback.

- Keep the beginning of a long path visible when idle. Expose the full value on hover and copy. Preserve editing, selection and caret movement.
- Test disabled actions and measure selected text with the actual bold font at supported scales. Check [context menus](#context-menu-hover) separately from pull-down selection.
- For long updates, show the target, observed stage and final result together. Use a modeless progress dialog where the task calls for one. Keep technical details available on demand. Distinguish dismissing the view from cancelling the work. An operation returning does not itself prove success.

Use consistent names for equivalent actions, short predictive verbs, accessible focus and disabled-state reasons. Distinguish preview, execute, cancel and destructive actions. Preserve full paths through editing, copying, tooltips, resizing or appropriate scrolling. Support relevant keyboard and mouse operations, including selection, sorting, filtering, refresh and drag-and-drop.

Distinguish default activation, keyboard focus, pointer hover/press, selected/checked state and actual feature visibility. An ordinary action or panel toggle must not appear selected merely because the window opens or pointer focus remains. Keep an intentional keyboard focus indicator and keyboard activation; do not suppress input accessibility. For show/hide controls use a stable label and anchor where practical, and bind checked/expanded appearance to the actual panel/window visibility, including failed opens, external close/hide and restoration.

| Pattern | Appropriate use |
| --- | --- |
| Path input | Files or folders are primary inputs |
| Tabs | Independent tasks within a page |
| Tree | Hierarchical navigation |
| Table and preview | Data exploration and comparison |
| Collapsible section | Related settings or status |
| Progress and logs | Long work and failure diagnosis |
| Overlay | Continuous realtime information |

Prefer a restrained fill and a second cue such as weight or a state symbol for selected rows and checked controls. Expose the state to assistive technology. Avoid a persistent outline after a pointer click. Keep keyboard focus clearly visible and distinct from selection, including when the focused control is already selected. Retain native indicators where needed for accessibility or high contrast.

Assess window controls, resizing, tray, autostart, shortcuts and context menus against actual user tasks. Use opt-in autostart. Restore windows within available monitor bounds after DPI or display changes; notifications must not steal focus unnecessarily. Preserve paths, settings, shortcuts and data during redesign.

### Context menu hover

Use one hover treatment for every context menu the application renders, including tray menus, chat and project lists, file trees, editor and log menus, and nested submenus. Include menus created on demand by the UI toolkit. Leave system-owned surfaces such as taskbar jump lists under operating system control.

On pointer hover, change only the enabled row's background to a clearly visible neutral shade of the menu surface. Lighten dark surfaces and darken light ones. Keep the row's inset, corners, border, padding, label weight, icon and text positions stable. Avoid accent fills, leading stripes and new outlines. Disabled items and separators retain their idle appearance. Preserve actual check marks, radio indicators, submenu arrows, visible keyboard focus and system accessibility overrides.

Apply the same rule in Light, Dark and System modes. Use the [native menu checks](../Reference/Desktop.md#verify-context-menu-hover) in the normal build or test command.

## Responsiveness and compatibility

Show usable UI promptly. Defer heavy imports, initialization and remote reads; move long computation off the UI thread and apply results in batches where appropriate. Follow framework thread rules, cancel stale work and handle shutdown safely. Measure cold startup, time to usable UI, first/repeat navigation, memory and CPU separately under [PERFORMANCE.md](PERFORMANCE.md).

Select frameworks according to actual runtime compatibility, offline deployment, input/window behavior, dependencies and maintenance cost. For Windows desktop deployments, verify the intended Windows versions and architecture, DPI, display bounds and runtime; use supported fallbacks for platform-specific effects. No framework or theme migration is implied by this standard.

Store style resources within the owning package. Preserve technology-native resource structures; package required images and icons under the project's asset contract. See [ICONS.md](ICONS.md) and [DIRECTORY.md](DIRECTORY.md).

## Verification

Use the [rendered design check](../Reference/Release_and_Design.md#verify-a-rendered-design) for project UI changes. It compares [shared style values](Design_Tokens.json), rendered views and interaction measurements with reviewed expectations. Run it alongside the project's existing tests. Treat a failing or unobserved view as incomplete. A passing result covers the measured cases only.

For desktop windows, check **every** expected [window control](#desktop-window-controls) separately in the development build and each applicable packaged build. Record the build, window, state, scale, expected target and observed result.

1. Compare the visible glyph and clickable area with the reference. Measure the title bar height, target and glyph sizes, alignment, gaps and edge insets in each supported window state, including maximized where available. Check hover, press, accessible names and keyboard focus. Include the smallest supported width and relevant display scaling.
2. Exercise the center and inside edge of each target. Check that neighboring drag and resize areas do not activate it. Verify minimize and return, maximize and restore to the prior bounds, and the intended close behavior. Check platform snapping where supported. A hit-test code alone cannot establish that a snap menu appeared.
3. Add a regression case to the project's existing checks. Reject a visible but inert button, an overlapping target or a missing restore action. Accept a documented close-only dialog. An observed mismatch fails the check. Missing observations remain UNVERIFIED. Neither result permits a passing window check, even when the body passes or a screenshot looks correct.

In the running application's content area, check a representative control for each [affected role](#choosing-a-design-direction). Review the content area separately from the title bar. A title bar can match while form labels fall back to a different font. Mark any unobserved role UNVERIFIED.

- For each role, compare expected and rendered bounds, corner radius, border, padding, visible gaps, font family and fallback, size and units, weight and line height. Exercise applicable states such as focused, selected and disabled. Check that the expected cues appear, remain distinct and leave room for the text.
- Keep the expected roles and values independent of the implementation under test. Confirm that omitting a role or changing a control to the wrong style fails the comparison. Include an allowed variation to check that the comparison respects text scaling.
- In the existing verification record, identify the revision or build, view, display scale, theme and state. Pair each expectation with the observed result and supporting measurement or interaction. Explain intentional differences and check their effect. For example, a taller row at increased text size can preserve readability if the text and focus ring remain visible.

For readability changes, compare the same content and state before and after at typical and tight supported sizes. Include short and long localized values, relevant text scaling or zoom and any scrollbar or state transition that changes available space. Verify the reported gap, neighboring content and preserved style roles. For a recurring defect, add a focused check to the existing UI or browser tests that would fail on the old example. Check an actual distance alongside alignment. A symmetric layout can waste space on both sides. Distinguish model estimates, inspected renders and real-use acceptance.

Compare before/after behavior on equivalent hosts: minimum/default/maximized window, high DPI, supported themes, long paths, empty/large lists, keyboard access, sorting/filtering, progress, cancellation, error and update/relaunch behavior. Repeat log opening/closing and state changes to verify base layout stability and retained log content. Check that background work does not block input or unexpectedly change data.

Compare equivalent actions side by side across views. Check names, glyphs, order, target sizes and the bounds of paired buttons. With a different row selected and the last edited row filtered out, verify the affected item can still be identified. Check that the footer cannot be mistaken for another selection or warning. Inspect pointer selection followed by keyboard navigation in each supported theme.

For changed buttons and panel toggles verify initial/default focus, pointer click and leave, Tab/Shift+Tab, keyboard activation, deactivate/reactivate, repeated open/close, externally changed visibility, failure and supported themes; retain primary control geometry during log expansion. Reuse an accepted compatible reference implementation and affected regression evidence before introducing another solution.

Follow [DEVELOPMENT.md](DEVELOPMENT.md) for risk-based verification and [BUILD.md](BUILD.md) for release gates. Document project-specific exceptions and mark unobserved real-host behavior UNVERIFIED. A static geometry check, screenshot or shared-standard reference does not establish runtime acceptance.

## Responsive web design

Start from the audience, primary action and real content. Apply the [readability and spacing checks](#readability-and-spacing-in-applications-and-on-the-web) at the relevant widths. Identify the reading order, visual hierarchy and action states before choosing layout, type, spacing and imagery. Borrow principles from references while preserving the product's identity. Avoid copying a desktop frame into a web page. Check the initial viewport with representative data, including long localized text.

- Give the main action a clear label, visible focus and immediate feedback. Support keyboard, pointer and touch. Keep tab order meaningful, return focus after dialogs and provide text or shape alongside color. Avoid hover-only operations.
- Reflow at content breakpoints. Inspect a narrow phone and a wide desktop, intermediate widths near transitions and increased text size. Check overflow, overlap, wrapping, fixed navigation and whether the on-screen keyboard hides the active field. Keep deliberate horizontal scrolling local to a table or canvas.
- Exercise a real task through loading, empty, success, error and retry. Preserve entries and selection where appropriate. Disable duplicate submissions while an effect is unresolved. Check refresh, back navigation and reduced motion when relevant.
- Size media for its rendered use, reserve dimensions and defer below-fold work. Prioritize visible content. Compare transferred bytes, requests, layout shifts and time to usable interaction on matched cold and warm loads. Check responsiveness under slow data and repeat actions.
- Use the existing browser test route. At each width check the rendered view, primary interaction and tab path. A useful smoke assertion is `document.documentElement.scrollWidth <= document.documentElement.clientWidth`. Also inspect clipped descendants, focus visibility and hit targets. An overflow check alone cannot establish visual quality. Report actual browser and viewport coverage and any missing device evidence.
