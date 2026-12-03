# Desktop UI and UX Standard

Design compact, readable, accessible applications around their actual tasks. The following patterns are technology-neutral reference designs; apply them selectively rather than copying one application's layout into another.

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

Use system fonts and suitable language fallbacks. Determine minimum size, scrolling and panel collapse from actual content, font metrics, DPI and available display area. Avoid excessive animation, borders, shadows and decoration. A theme is supported only when implemented and verified.

## Interaction and accessibility

Use consistent names for equivalent actions, short predictive verbs, accessible focus and disabled-state reasons. Distinguish preview, execute, cancel and destructive actions. Preserve full paths through editing, copying, tooltips, resizing or appropriate scrolling. Support relevant keyboard and mouse operations, including selection, sorting, filtering, refresh and drag-and-drop.

| Pattern | Appropriate use |
| --- | --- |
| Path input | Files or folders are primary inputs |
| Tabs | Independent tasks within a page |
| Tree | Hierarchical navigation |
| Table and preview | Data exploration and comparison |
| Collapsible section | Related settings or status |
| Progress and logs | Long work and failure diagnosis |
| Overlay | Continuous realtime information |

Assess window controls, resizing, tray, autostart, shortcuts and context menus against actual user tasks. Use opt-in autostart. Restore windows within available monitor bounds after DPI or display changes; notifications must not steal focus unnecessarily. Preserve paths, settings, shortcuts and data during redesign.

## Responsiveness and compatibility

Show usable UI promptly. Defer heavy imports, initialization and remote reads; move long computation off the UI thread and apply results in batches where appropriate. Follow framework thread rules, cancel stale work and handle shutdown safely. Measure cold startup, time to usable UI, first/repeat navigation, memory and CPU separately under [PERFORMANCE.md](PERFORMANCE.md).

Select frameworks according to actual runtime compatibility, offline deployment, input/window behavior, dependencies and maintenance cost. For Windows desktop deployments, verify the intended Windows versions and architecture, DPI, display bounds and runtime; use supported fallbacks for platform-specific effects. No framework or theme migration is implied by this standard.

Store style resources within the owning package. Preserve technology-native resource structures; package required images and icons under the project's asset contract. See [ICONS.md](ICONS.md) and [DIRECTORY.md](DIRECTORY.md).

## Verification

Compare before/after behavior on equivalent hosts: minimum/default/maximized window, high DPI, supported themes, long paths, empty/large lists, keyboard access, sorting/filtering, progress, cancellation, error and update/relaunch behavior. Repeat log opening/closing and state changes to verify base layout stability and retained log content. Check that background work does not block input or unexpectedly change data.

Follow [DEVELOPMENT.md](DEVELOPMENT.md) for risk-based verification and [BUILD.md](BUILD.md) for release gates. Document project-specific exceptions and mark unobserved real-host behavior UNVERIFIED. A static geometry check, screenshot or shared-standard reference does not establish runtime acceptance.
