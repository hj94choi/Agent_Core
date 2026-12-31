# Release and Design guide

[Quick start](../QUICKSTART.md) · [Command reference](../QUICKSTART.md#command-reference)

## Verify a public application release

Follow [repository naming and migration rules](../Engineering_Standards/REPOSITORY_GOVERNANCE.md#public-application-names-and-downloads). Choose a concrete function word independently of the proposed name. For example, a build monitor should tell readers it monitors builds. Verify a GitHub ZIP release from the Core checkout with the actual About description, Markdown files and artifacts.

```sh
python -I -B Tools/core.py public-release --repo ../Build_Monitor --notes ../release/notes.md --repository example/Build_Monitor --version v1.2.3 --asset Build_Monitor-v1.2.3-windows-x64.zip --description "A desktop monitor that tracks build results." --purpose monitor --artifacts ../release
```

- Supply one or more `--purpose` words. Check that the README title describes the function, and that the description and opening prose explain it. Use `--reviewed-title "Exact Brand"` only for a reviewed naming exception. Other checks still apply.
- In the first 20 nonblank lines and 2,000 characters of both the README and release notes, introduce the app in English, link the versioned ZIP and its `.sha256` file directly using inline Markdown, and explain how to extract and run it. An intentional language exception uses `--locale-exception readme`, `--locale-exception notes` or `--locale-exception description` for the relevant document. Review the rendered language, meaning and installer steps yourself. The text checks are heuristics.
- Require exit zero, `PASS` and a matching digest for release verification. Omitting `--artifacts` runs a text preview only. The command checks the ZIP directory and digest offline. Run the project's package tests for payload contents and integrity. It cannot confirm a remote ID, tag, permissions or link availability.
- After authorized publication, check the owner, repository ID, visibility, title, tag commit and release assets. Open the rendered pages signed out, follow the links, and repeat the check with the published files. Confirm the extracted names and test the documented installation. For a rename, verify the previous download, upgrade, retained settings and rollback path.

## Verify a rendered design

An interface request can be a quick question or a high-risk release. The project hook and `instructions --task-stdin` link the [UI standard](../Engineering_Standards/UI_STANDARD.md) and [icon guide](../Engineering_Standards/ICONS.md) without changing the request's authority. Strict requests retain the full starter. A translation, uptime check or code-only change usually needs no visual reminder. Treat text detection as a hint. Carry the actual UI scope into the project checks even when a follow-up omits the product name.

1. **Choose a reference before changing the view.** Identify affected roles, states, supported builds and viewports. Keep real user data and captures local. Use the approved product reference or a reviewed preview for a new design. Compare the same fixture, browser or toolkit, font versions, scale, language and theme. Use a stable region when unrelated dynamic content changes. Review the entire view separately.
2. **Share the design values.** [Design_Tokens.json](../Engineering_Standards/Design_Tokens.json) supplies optional starting values. From a trusted Core checkout, import `tokens` and `css_variables` from [design_tokens](../Agent_Harness/design_tokens.py). For example, `tokens()["control.radius"]` returns a number for the native style and `css_variables()` defines `--control-radius` in CSS pixels. Both accept the same parsed override. A project can commit a root `Design_Tokens.json` such as `{"version":1,"values":{"font.body":14}}`. Pass this override when generating styles. Verification reads it automatically. Keep product-specific values or approved literal expectations for roles that differ. Never derive expectations from the candidate.
3. **Commit the reference.** Put `Design_Reference.json` in the project root. List every relevant tracked input, including detected entries, shared styles, the rendering test and fixtures. A staged source must agree with the measured working copy. Pin each view's dimensions in device pixels and SHA-256 of the approved 8-bit RGB pixels in row order, left to right, with no header or row padding. Decode the image and composite transparency on the intended background first. The following example uses a placeholder digest. Replace it with the reviewed value.

```json
{
  "version": 1,
  "sources": ["panel.py", "test_panel.py"],
  "views": {
    "settings_dark": {
      "platform": "desktop",
      "size": [400, 240],
      "rgb_sha256": "REVIEWED_RGB_DIGEST",
      "metrics": {
        "save.font_size": "$font.body",
        "save.weight": "$weight.emphasis",
        "save.radius": "$control.radius",
        "save.height": 30,
        "save.foreground": "#FFFFFF"
      }
    }
  }
}
```

4. **Measure the rendered candidate.** In the existing native or browser test, save each current RGB buffer to `_build/Design/VIEW.rgb`. Emit `_build/Design_Observations.json` after the test. Include `version` 1, `inputs` mapping the plan, any project token file and every source path to its current file SHA-256, and `views` keyed exactly like the plan. Each observation contains `size` and measured `metrics` using literal values. For example, a measurement for `save.radius` is `6` when nine device pixels are rendered at 150%. Use logical pixels for dimensions and CSS pixels on the web. Other supported properties are `family`, `line_height`, `width`, `padding`, `gap`, `border`, `inset`, `x`, `y`, `icon_size`, `background` and `border_color`. Use resolved colors in #RRGGBB. Re-render after changes.
5. **Check the project.** Run the following from Core. Use both flags for desktop applications, including source and packaged checks where applicable.

```sh
python -I -B Tools/core.py verify --repo PROJECT --design
python -I -B Tools/core.py verify --repo PROJECT --design --desktop
```

Require exit zero and `design.status` equal to `PASS` for design acceptance. Keep [window controls](Desktop.md#verify-desktop-controls) as an independent check. Plain project verification also checks registered plans, project token files, tracked root or public `index.html` and newly staged or changed recognized desktop entries. Keep the explicit flag in the project's UI test command to cover unfamiliar stacks and missing registrations. A failure or absent check leaves the affected design incomplete. Inspect differences before updating a reference. The checker reads project evidence without opening windows, launching browsers or running project code. This comparison cannot authenticate the capture, assess a new design's quality, or cover undeclared views. The overall completion field stays `NOT_RUN`.

### Browser measurements

For each page use at least one phone width up to 480 CSS pixels and one desktop width of at least 1024, plus widths near relevant breakpoints. Give each its own view ID with `platform` set to `web` and the ordinary size, pixel digest and metrics. Add a `web` field to that reference, for example `{"page":"help","width":375,"targets":{"search":"control","guide":"inline"}}`. Use `inline` only for links within flowing text.

Add the following `web` data to each observation. Include every declared target. This example shows just the search control.

```json
{
  "width": 375, "document_width": 375, "unclipped": true,
  "targets": {
    "search": {
      "name": "Search", "tab_reached": true, "focus_visible": true,
      "hit_center": true, "activated": true, "unclipped": true,
      "width": 80, "height": 32, "foreground": "#222222", "background": "#FFFFFF"
    }
  }
}
```

Use the layout viewport's client width (excluding scrollbars) and document scroll width. A declared target must fit that viewport. Inspect cropped descendants as well. Obtain names from the accessibility tree, press Tab, inspect the focus indicator, hit-test the center and exercise activation on a safe fixture. Measure rendered bounds and composited text colors. The check uses a 24 CSS pixel minimum per dimension for controls and a text contrast floor of 4.5. These conservative checks cover selected interactions. Keep project checks for touch, focus order, loading and error states, zoom, assistive technology and supported devices. See [the tests](../Tools/Tests/test_design.py) for complete example records and negative cases.
