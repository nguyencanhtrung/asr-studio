---
name: ASR Studio
description: An editorial-engineering workbench for local, source-verifiable meeting transcription.
colors:
  light-background: "#faf9f7"
  light-surface: "#ffffff"
  light-surface-subtle: "#f6f4f0"
  light-ink: "#1c1c21"
  light-ink-secondary: "#52525b"
  light-ink-muted: "#6b6b77"
  light-accent: "#8e2433"
  light-accent-hover: "#741b29"
  light-accent-soft: "#f3e4e6"
  light-hairline: "#e5e2dc"
  light-control-border: "#858078"
  dark-background: "#131318"
  dark-surface: "#1b1b22"
  dark-surface-subtle: "#17171d"
  dark-ink: "#e9e7e3"
  dark-ink-secondary: "#a6a6b0"
  dark-ink-muted: "#83838e"
  dark-accent: "#e08b96"
  dark-accent-hover: "#eea2ab"
  dark-accent-soft: "#35222a"
  dark-hairline: "#2a2a33"
  dark-control-border: "#777783"
  success-light: "#226442"
  success-dark: "#86c9a4"
  warning-light: "#81540f"
  warning-dark: "#efbd69"
  danger-light: "#a63838"
  danger-dark: "#f0958e"
typography:
  access-display:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "clamp(2.65rem, 6vw, 4.5rem)"
    fontWeight: 500
    lineHeight: 1.02
    letterSpacing: "-0.045em"
  access-display-mobile:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "2.7rem"
    fontWeight: 500
    lineHeight: 1.02
    letterSpacing: "-0.045em"
  headline:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "clamp(1.5rem, 3vw, 2.125rem)"
    fontWeight: 500
    lineHeight: 1.2
    letterSpacing: "-0.035em"
  meeting-headline:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "clamp(1.75rem, 3vw, 2.35rem)"
    fontWeight: 500
    lineHeight: 1.2
    letterSpacing: "-0.035em"
  title:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "1.75rem"
    fontWeight: 500
    lineHeight: 1.2
    letterSpacing: "-0.035em"
  calendar-title:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "clamp(1.75rem, 3vw, 2.35rem)"
    fontWeight: 500
    lineHeight: 1.2
  dialog-title:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "1.5rem"
    fontWeight: 500
    lineHeight: 1.2
  dialog-title-mobile:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "1.5rem"
    fontWeight: 500
    lineHeight: 1.2
  mobile-title:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "1.5rem"
    fontWeight: 500
    lineHeight: 1.2
  section-title:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "1.125rem"
    fontWeight: 560
    lineHeight: 1.3
  interface-heading:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "1rem"
    fontWeight: 500
    lineHeight: 1.3
  intro:
    fontFamily: "Inter Variable, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.7
  reading:
    fontFamily: "Inter Variable, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.7
  panel-title:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "1rem"
    fontWeight: 650
    lineHeight: 1.3
  subheading:
    fontFamily: "Newsreader Variable, Georgia, Times New Roman, serif"
    fontSize: "1rem"
    fontWeight: 650
    lineHeight: 1.3
  body:
    fontFamily: "Inter Variable, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.65
  control:
    fontFamily: "Inter Variable, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.55
  body-small:
    fontFamily: "Inter Variable, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.6
  metadata:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.5
  compact-breadcrumb:
    fontFamily: "Inter Variable, system-ui, sans-serif"
    fontSize: "0.6875rem"
    fontWeight: 400
    lineHeight: 1.4
  label:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontSize: "0.75rem"
    fontWeight: 650
    lineHeight: 1.5
    letterSpacing: "0.08em"
rounded:
  sm: "4px"
  md: "8px"
  lg: "12px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  xxl: "32px"
components:
  button-primary-light:
    backgroundColor: "{colors.light-accent}"
    textColor: "#fffafa"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "0 15px"
    height: "40px"
  button-primary-dark:
    backgroundColor: "{colors.dark-accent}"
    textColor: "#2a1117"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "0 15px"
    height: "40px"
  field-light:
    backgroundColor: "{colors.light-surface}"
    textColor: "{colors.light-ink}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "0 12px"
    height: "40px"
  field-dark:
    backgroundColor: "{colors.dark-surface}"
    textColor: "{colors.dark-ink}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "0 12px"
    height: "40px"
  panel-light:
    backgroundColor: "{colors.light-surface}"
    textColor: "{colors.light-ink}"
    rounded: "{rounded.md}"
    padding: "20px"
  panel-dark:
    backgroundColor: "{colors.dark-surface}"
    textColor: "{colors.dark-ink}"
    rounded: "{rounded.md}"
    padding: "20px"
---

# Design System: ASR Studio

## Overview

**Creative North Star: "The Editorial Engineering Ledger"**

ASR Studio feels like a precise working ledger: calm enough for long review sessions, editorial enough to belong to the bibo product family, and technical enough to expose provenance, runtime state, and recoverable errors without ceremony. Warm paper and charcoal fields carry the visual world; burgundy signal lines, fine rules, and disciplined typography establish hierarchy.

The brand foundation is portable: palette roles, the Newsreader–Inter–IBM Plex Mono relationship, hairlines, compact radii, accessible focus, and restrained motion. The sidebar, calendars, transcript generations, runtime panels, speaker tools, and one-step create-meeting dialog are ASR-specific operational components. Future products may reuse the foundation without copying this application's information architecture.

**Key Characteristics:**

- Editorial headlines paired with dense, legible controls.
- Flat, quiet surfaces divided by hairlines rather than decorative cards.
- Burgundy used as a sparse signal for action and selection.
- Technical metadata visually distinct in mono type.
- Light, dark, and system-following themes with the same semantic hierarchy.

## Colors

The palette pairs warm paper neutrals with charcoal dark surfaces and a reserved oxblood-to-dusty-rose accent.

### Primary

- **Oxblood Signal:** The light-theme action, link, focus, and selected-state color.
- **Dusty Rose Signal:** The corresponding dark-theme accent, raised in lightness to preserve contrast.

### Neutral

- **Warm Paper:** The light canvas; use restrained white and off-white surfaces to establish hierarchy.
- **Charcoal Field:** The dark canvas; use close charcoal steps instead of blue-tinted dashboard layers.
- **Ledger Ink:** Primary copy and titles; secondary and muted ink are reserved for explanation and metadata.
- **Hairline Rule:** One-pixel borders and dividers; it organizes information without becoming a frame.
- **Control Boundary:** `--control-border` separates editable fields, selects, language radio labels and the notes editor frame from their surroundings at ≥3:1 in both themes. Decorative dividers retain `--hairline` and `--line-strong`. Small text, including placeholders and dates outside the calendar month, stays ≥4.5:1; selected metadata uses secondary ink on the accent-soft fill. Placeholders use full opacity in every browser.

### Named Rules

**The Sparse Signal Rule.** Burgundy identifies primary action, selection, focus, or source linkage; it never becomes a full-screen wash.

**The Semantic Independence Rule.** Success, warning, and danger keep their own green, amber, and red roles in both themes and always appear with text, an icon, or another non-color cue.

## Typography

- **Display Font:** Newsreader Variable (with Georgia and Times New Roman fallbacks)
- **Body Font:** Inter Variable (with system UI fallbacks)
- **Label/Mono Font:** IBM Plex Mono (with platform monospace fallbacks)

**Character:** Newsreader gives saved work and section titles an editorial voice. Inter keeps Vietnamese and English controls compact and readable; IBM Plex Mono turns runtime state, timestamps, versions, IDs, and small uppercase labels into a distinct technical layer.

### Hierarchy

- **Headline:** Medium-weight Newsreader with tight tracking for access, empty-state, and meeting titles.
- **Title:** Medium-weight Newsreader for workspace and calendar headings.
- **Body:** Inter at compact dashboard sizes with generous line height for explanations and transcript prose.
- **Reading:** Inter at 16px, with a 1.7 line height for rendered meeting notes and 1.6 for transcript text; the Markdown editor stays in IBM Plex Mono at 15px.
- **Label:** IBM Plex Mono at 12px, usually uppercase with at most 0.08em tracking, for operational metadata rather than long content.
- **Scale:** Every size comes from the `--text-*` tokens in `design-system.css`: label 12, small 13, control 14, body 15, reading 16, subtitle 18, heading 20, title 24, title-lg 28 (px at the default 16px root).

### Named Rules

**The Three-Voice Rule.** Serif names the subject, sans-serif supports the task, and mono reports the machine; do not interchange those roles for decoration.

**The 12px Floor.** No visible text is smaller than 12px, controls are at least 14px and reading prose is at least 16px. Font sizes are rem tokens, never px, so the browser's text size setting applies.

## Layout

Desktop uses a compact navigation ledger beside a flexible workspace capped at a readable maximum width. The ledger stays in the viewport while the workspace scrolls; its navigation scrolls internally when needed, without sideways overflow, and the provider launchers (borderless, only online providers, row hidden when none) and original footer remain reachable. The footer keeps the centered Settings/GitHub icon pair with Version below. Space follows the 4/8/12/16/24/32 progression, with larger gaps marking changes in meaning.

On narrow screens the masthead holds the brand, language/theme controls and the native navigation disclosure. Search, recent meetings and the mini calendar remain available through that disclosure; the workspace Calendar action opens the full calendar. The persistent phone footer holds the online provider launchers and original Settings/GitHub/Version arrangement. Content and the audio dock reserve its actual occupied area. Multi-column content stacks, the create action becomes an accessible icon control and dialogs fit the viewport with their own scrolling. The document must not overflow horizontally at the supported 320px minimum.

A meeting has one restrained title, a breadcrumb, real date/language metadata, grouped recording/transcript/Notes status and a stable tablist directly below the header. Notes reading mode puts one document toolbar outside the paper; Save/Cancel appear in editing states. The paper provides a 720–800px reading measure on desktop and uses the available phone width. Transcript puts compact search/review controls above the reading list and keeps segment/speaker context beside it on desktop, after it in a native disclosure on smaller screens.

The Transcript tab has a fixed bottom audio transport. It uses the existing media element and offers play/pause, seek, time, rate and volume; Details exposes native controls on that same element. Its height follows the visible controls rather than a fixed cap. The desktop context panel sticks near the top and scrolls internally within the area above the dock, with a gap; dock measurements update when Details, viewport size or recording visibility changes. On phones the dock clears the persistent footer. Scroll targets and keyboard focus must remain in the visible area above the dock/footer. The recording identity stays in normal flow; longer playback guidance belongs to the processing disclosure.

Choosing Meeting notes hides the dock without pausing audio, so listening can continue while reading. Playback follows the active transcript segment only while some of the list is visible, audio is playing, no transcript field is being edited and the manual-scroll quiet interval has elapsed. Paused audio, manual reading away from the list, and the Notes tab do not pull the page back to the transcript. Explicit source/review navigation keeps its existing source snapshot, focus and nearest-edge scrolling semantics.

## Elevation & Depth

The system is flat by default. Surface contrast and one-pixel hairlines carry most structure. Modal dialogs, the small recording signal tile and the fixed audio transport may use restrained ambient elevation when they must separate from the canvas or scrolling content.

### Shadow Vocabulary

- **Ambient Tile:** A low-opacity, broad shadow used only beneath the recording signal tile.
- **Modal Lift:** A large soft shadow beneath dialogs, paired with a theme-aware overlay.
- **Transport Lift:** A restrained theme-aware shadow beneath the fixed bottom audio transport, paired with its opaque surface and one-pixel hairline.

### Named Rules

**The Flat-by-Default Rule.** A panel earns elevation only when it floats above the current task; ordinary dashboard regions stay on the ledger plane. The fixed bottom transport is a deliberate floating exception: an opaque surface, a hairline and the restrained Transport Lift separate it from scrolling content. Ordinary reading and context panels do not inherit this elevation.

## Shapes

Corners are compact and engineered: controls use the small radius, content panels use the medium radius, and modal dialogs use the large radius. Circular geometry is reserved for status dots, waveform orbit details, and count badges. Borders remain one pixel; avoid thick accent bars and nested rounded containers.

## Components

### Buttons

- **Shape:** Compact rectangular control with the small radius and a 40px default height.
- **Primary:** Solid accent fill with theme-specific contrast text; reserve it for the next decisive action.
- **Hover / Focus:** A one-pixel upward movement is allowed on hover; keyboard focus uses a two-pixel accent outline. Reduced-motion preferences collapse transitions to effectively instant.
- **Secondary / Text:** Secondary buttons use a neutral surface and strong hairline. Text actions remain transparent and underlined. Running work again over an existing result is secondary and only the first run is primary: **Chạy lại** after **Chép lời**, and **Tạo lại notes · …** after **Tạo notes · …**.
- **Cancel:** The cancel control reads **Hủy**; its panel names what it stops. It reads **Đang dừng…** once the request is sent.
- **Labels:** Button labels are one to three words. Explanations go in field help, not on the button. Help text stays one short line.
- **Disabled:** Neutral surface and muted ink, plus the native disabled state; never communicate disabled only through opacity.

### Meeting Tabs

- **Shape:** A WAI-ARIA tablist of two flat tabs under the header, resting on a one-pixel hairline: Meeting notes and Transcript & bản ghi. No boxes or fills. The selected tab takes accent ink, heavier type and a two-pixel accent underline that replaces the hairline beneath it, so colour is never the only cue. The Transcript tab label carries its counts in mono (12px) beside the name, wrapping under it when the row is narrow: the segments and how many of them show the amber review cue, for example "42 đoạn · 5 cần kiểm tra". With no transcript the label has no counts.
- **Behavior:** Roving tabindex, so only the selected tab is a Tab stop; Left and Right move and wrap, Home and End jump, and the selection follows focus. Each change is a history entry (`#notes` or `#transcript`, path and query kept), so Back returns to the previous tab and a reload keeps the tab. With no hash the meeting picks its tab: Meeting notes when it has a saved notes revision or a notes run in progress, otherwise Transcript, and a saved-source link without a hash opens Transcript, where the source card lives. A hash always wins. Until the notes read has answered (four seconds at most) no tab is selected: the notes panel stays hidden and the transcript panel is laid out but transparent, so neither panel flashes and the transcript's controls are already in place when it is the one; the price is that during that short wait those transparent controls can still take keyboard focus, with no visible ring.
- **Focus / motion:** The usual two-pixel accent outline, drawn inside the tab. The colour transition collapses under reduced motion; forced colors draw the selected tab's underline in `Highlight` and none under the other tab.
- **Narrow:** The two tabs share the row; labels wrap and nothing scrolls sideways down to 320px.

### Status Strip

- **Shape:** One wrapping row of three flat chips under the date and language: Bản ghi, Transcript, Notes (13px, one-pixel hairline, small radius, surface fill). Each holds a 6px status dot and one short line, for example "Transcript · Đang chép lời" or "Notes · 2 bản".
- **State:** The words carry the state; the dot (neutral, success, accent, warning, danger) only repeats it. It is a plain list, not a live region.
- **Counts:** From 681px up, the transcript counts sit on their own row under the status chips. The Notes chip reserves the width of its widest routine label, so page load does not move the row.

### Player

- **Shape:** One compact bottom transport with the small radius, one-pixel hairline, opaque surface and Transport Lift. Play/pause, seek, time, speed and volume control the existing real audio element. Native controls are available in Details on the same element; opening Details changes the dock's height.
- **Behavior:** Fixed near the bottom of the workspace while Transcript is visible, above the phone footer. Use its actual visible geometry for transcript clearance and the desktop context scroller, including viewport changes and expanded native controls. A hidden or unavailable dock does not reserve a fictitious occupied area.
- **Across tabs:** Meeting notes hides the dock but does not pause audio; the reader returns to Transcript to use its controls. Recording identity, processing guidance and source cards remain in normal flow.
- **Focus:** Controls retain accessible names and visible focus indicators. Transcript controls, source/review targets and caret lines stay clear of the dock/footer without changing native Tab order or taking over a reader's manual scroll.

### Transcript Workspace (#283)

Search and the existing review filter lead the transcript. Completed configuration, runtime,
transcript model metadata and task measurements live in **ASR & Diarization**.
**Chạy lại** remains beside that disclosure. The live status stays outside the disclosure,
with progress and Cancel before the reading list. Ordinary completed success is assistive-only;
selected-model blocking guidance, active status and recovery remain visible. Unchanged polling
does not rewrite the status text. Opening or closing metadata must not hide the focused control. At tablet widths the review
navigation and status stack below the search/filter content so both remain readable.

The desktop workspace pairs the reading list with an always-open contextual card with
two modes, **Chi tiết đoạn** and **Người nói**. Row focus or selection updates saved segment text, timestamps, speaker and review
reasons without opening an editor, seeking audio or moving focus. Context **Sửa · timestamp** (accessible name **Chi tiết · Sửa · timestamp**, translated
as **Details · Edit · timestamp**) is distinct from the row action and opens the
existing row editor, where speaker reassignment still uses the existing select. The actual
speaker catalog, inline rename and add form live below the selected segment; no duplicate
mutation controls or draft state are introduced. Technical segment facts retain a separate
closed disclosure. A generation change resets presentation selection; filtering selects a
remaining visible row or shows the existing no-results message.

On phones and narrower workspaces the same context disclosure is after the reading list and
starts closed. Native summary activation retains keyboard focus. The notes speaker-naming link
opens it before focusing the catalog heading. On desktop the panel starts open and scrolls within
the remaining viewport area above the actual fixed bottom dock, including its measured gap.
Closing it is always available. Transcript rows retain
their existing timestamp/edit tab stops and keyboard save/cancel behavior. Playback, drafts,
revision reads, source citations and source locks keep their existing owners and APIs. The
portable evidence capture scrolls the nested speaker catalog into view before taking its
context frame; it does not duplicate the controls or alter the base workspace measurements.

The recording identity stays in normal document flow, separate from the fixed bottom dock; its
long instruction moves into processing details. Existing fonts, color tokens and centered
Settings/GitHub footer are preserved. Implementation lives in `history.css`, `history.js`
and the transcript section of `shell.html`; no Notes styling or framework changes apply.

### Transcript Segments

- **Read mode (default):** One bordered row per segment, on the subtle surface with the medium radius. It holds the timestamp button (mono, 14px, accent; seeks and plays), the speaker name (14px, semibold ink), the text (Inter reading, 16px) and, when the segment needs review, the amber "Cần kiểm tra" cue with its reasons (13px, bordered, never color alone). The text editor, speaker select and save button appear in edit mode. The playing segment keeps its accent border and soft fill.
- **Read-row keyboard order:** In the editable current transcript, Tab reaches the timestamp, the always-visible "Sửa" button at the end of the speaker line, then the "Đã kiểm tra" checkbox. All three accessible names include the start time. With an unsaved draft, "Sửa" also announces "(có bản nháp chưa lưu)".
- **Editor:** "Sửa" swaps only that row for the editor: speaker select, text area (16px), "Lưu đoạn" and "Hủy", and a closed "Chi tiết" disclosure (14px) holding "Gán ban đầu" and the model measures. One editor is open at a time; opening another returns the first row to read mode and keeps its unsaved text. The select saves on change; Esc or "Hủy" closes, Ctrl/⌘+Enter saves from any control in the editor, and focus returns to that row's "Sửa" afterwards. Esc and "Hủy" drop ordinary typed text but keep a conflict-marked draft: the row stays marked, and "Sửa" reopens it with the draft and its review panel.
- **Draft mark:** A row with an unsaved draft shows "Bản nháp chưa lưu" in warning ink on a dashed warning border, so the mark never relies on color alone. After a version conflict, "Tải lại bản mới nhất" sits in the open editor or rename form, and in the conflict panel above the transcript while that row or chip is closed.
- **Locked and historical:** A locked source disables "Sửa" and attaches the reason from the generation status line through `aria-describedby`. In an open editor, the fields and "Lưu đoạn" are disabled and "Hủy" stays usable. A historical transcript is read-only. Each row keeps its closed "Chi tiết" and shows the saved "Đã kiểm tra" value in a disabled checkbox.
- **Feedback:** Text-save results go to the shared polite status above the transcript. The in-editor text status is plain text. Review updates announce their status next to the row's "Đã kiểm tra" checkbox.

### Speaker Chips

- **Shape:** One compact button per speaker (30px minimum height, large radius, strong hairline, surface fill, 14px semibold name) in a wrapping row; hover shifts to the accent border and soft fill.
- **Placement:** The catalog (**Quản lý người nói**) lives in the contextual card's **Người nói** mode: beside the list on desktop and after it on narrow screens. The Notes naming link switches the card to that mode before focusing its heading.
- **Marks:** A speaker still carrying the system default name ("Speaker N") shows an outlined "đặt tên" mark in accent. A name typed and left unsaved shows "bản nháp". Marks are words, not color alone.
- **Rename:** A chip click swaps only that chip for an inline form on its own line (name field, "Lưu tên", "Hủy", "Khôi phục tên mặc định"; the label is 12px). Enter saves, Esc cancels, one rename is open at a time, and focus returns to the chip. "Thêm người nói" stays below the chips.
- **Disabled / read-only:** A locked source disables chips with muted ink and a plain hairline, tied to the lock reason like "Sửa". In a past transcript chips are plain text.

### Task Progress

- **Bar:** A native `<progress>` under the transcript heading while a transcription task is active: 6px tall, small radius, `max="1"`, an accent fill over a hairline track. Its accessible name is the visible Vietnamese stage label on the line above, with the percent at the end of that line in mono tabular figures.
- **Value:** Transcript end divided by recording length, clamped to 1. The percent never shows 100% before the whole recording is transcribed. Later stages (speaker recognition, saving) leave the bar where the transcript ended and change only the label.
- **Unknown:** Without a usable recording length the bar has no value and no percent: a dashed accent outline that pulses. Reduced motion removes the pulse; the dashed outline remains, so the state never relies on motion or colour alone.
- **Forced colors:** The track becomes a one-pixel `CanvasText` outline and the fill `Highlight`, so the bar stays visible in the user's own palette; the dashed unknown state is already an outline and is unchanged.
- **Data:** It is painted from the existing task poll and adds no request.

### Notes Steps

- **Shape:** One flat ordered list on the subtle surface with a hairline and the small radius: Nhận yêu cầu, Khởi chạy, Tạo notes, Lưu notes. Each row has a small round mark, the step name (13px) and its state word in mono at the end.
- **States:** done (success mark, "Đã xong"), current (accent mark, semibold, "Đang chạy", `aria-current="step"`), upcoming (hollow mark, "Chưa tới"). The step that ended a run reads "Thất bại" in danger ink, or "Đã hủy" / "Bị gián đoạn" in warning ink. The word carries the state; the mark only repeats it.
- **Unknown step:** The backend overwrites the stage when a run ends, so the page remembers the last step it saw running. A run first seen after it ended shows dashed marks without state words and one closing row naming how it ended; it never claims "Đã xong" for steps it cannot vouch for.
- **Meta:** Below a hairline, the elapsed time (ink, mono) and one sub-line of provider · model · effort (secondary ink).
- **Placement:** Meeting-level processing sits between the status chip bar and the document tabs in three distinct layers:
  1. **Chip bar (`#meeting-status-bar`):** Single source of truth for stage state using one shared vocabulary across automatic and manual runs (`Đang chờ`, `Đang chép lời`, `Đang tạo`, `Hoàn tất`, `Đã bỏ qua`, `Tạm giữ`, `Cần xác nhận`, `Thất bại`, `Đã hủy`), plus review and speaker count pills (no duplicate segment-count pill).
  2. **Attention callout (`#processing-attention`):** Outside the disclosure and never collapsible; shown only when the user must confirm (`neutral`), processing is blocked by server gate/format/fence (`info`), or a failure occurred (`danger`), with one message and one primary button (plus optional secondary actions) and no focus stealing.
  3. **Toggle row + Details (`#processing-details`):** Shown whenever the meeting has automatic processing or a notes task. The ghost **Chi tiết xử lý** button (sliders icon, accessible name "Chi tiết xử lý cuộc họp", chevron right when closed, down when open; `aria-expanded` and single `aria-controls="processing-details"`) sits beside a one-line `role="status"` summary that updates only on step transitions (never every second). `#processing-details` is a plain `<div>` (surface, 9px radius, hairline border) **closed by default in every state**—it never auto-opens or auto-closes on state transitions, and preserves only the reader's session choice for the current meeting. Inside it sit the Transcript and Notes rows with step-specific reasons (not duplicating the callout), nested Notes sub-steps (`Nhận yêu cầu`, `Khởi chạy`, `Tạo notes`, `Lưu notes`) with elapsed and provider·model·effort metadata, source/version line, and Cancel while active. The section and toggle stay available on every document tab; switching tabs or completing notes does not move the tab row.

### Processing Details

- The outer native `<details>` is summarized as **ASR & Diarization** (14px, secondary ink, standard two-pixel accent focus outline). Once a generation is complete it closes by default and contains the completed configuration, model/runtime facts, long playback instruction, successful status and measurements; **Chạy lại** remains its sibling. The nested **Chi tiết transcript** and runtime-profile **Chi tiết xử lý** disclosures keep provenance and runtime facts separately readable. Pending/active progress, worker state, failure, cancel and task diagnostics stay outside the completed disclosure, and an unavailable model control remains hidden.

### Cards / Containers

- **Corner Style:** Medium radius for panels and compact radius for list rows.
- **Background:** One semantic surface step above the canvas.
- **Shadow Strategy:** Flat at rest; see the elevation rules.
- **Border:** One-pixel semantic hairline.
- **Internal Padding:** Usually 16–24px on desktop and 14–18px on mobile.

### Inputs / Fields

- **Style:** Neutral surface, one-pixel border, compact radius, and Inter for ordinary values; tokens, commands, and technical values may use IBM Plex Mono.
- **Focus:** Accent outline and/or border shift with sufficient contrast in both themes.
- **Error / Disabled:** Danger copy accompanies invalid state; disabled fields retain readable value text.

### Notes Frame

Saved notes sit in one full-width frame: a hairline box on the subtle surface with the small radius. One toolbar above it serves the saved revision and holds the version select plus the `notes-toolbar-actions` group: the **Xem | Viết | Markdown** mode toggle, explicit Save/Cancel, saved copy/export, formatted-copy and email-preview actions. The mode group is inside that action group, not on a separate provenance row. Generation follows the saved document (see Notes Action). Switching edit modes does not move these controls. The group has three toggle buttons with `aria-pressed`; the pressed button takes the accent-soft fill and accent ink, the switch is instant, and keyboard focus is the usual two-pixel accent outline drawn inside the group. Runtime modes are `view`/`rich`/`write`: Xem renders the draft at the reading size with headings starting at h4, below the panel's h3; Viết is a direct rich editor with one plaintext contenteditable run per supported paragraph, heading, list, table cell or safe link label, while Markdown remains the full-fidelity mono textarea fallback for structural or unsupported changes. For an unpinned revision, Save and Cancel are immediately visible in both editing modes, and Save is disabled while the draft is clean; pinned revisions remain read-only. The reading, rich-editor and Markdown surfaces use the current `1rem` font size and `1.7` line-height. Unsaved work is marked twice: a warning dot hangs off the **Viết** label while its accessible name says there are unsaved changes, and Xem opens with a thin warning-soft line, "Đang xem bản nháp chưa lưu", so a draft is never mistaken for the saved version. Two polite status lines sit directly under the toolbar (empty messages reserve no space), so each message appears beside the button that caused it: the first says whether the draft differs from the saved Markdown, the second reports the result of the last save, copy, or download. The conflict block follows them, above the frame, in both modes. When the saved Markdown holds a source link that opens no saved source, a bordered warning-soft note sits between the metadata line and the frame, saying in words how many such links there are and quoting the first in mono (12px). In Xem each of them is plain text in warning ink with a dashed underline, never an `<a>`, and carries the words “liên kết nguồn không hợp lệ” for assistive technology, so the mark is not colour alone; the Markdown itself is never changed. At 760px and below the toolbar stacks into full-width rows; at 520px and below long actions remain full-width while the compact copy/export icon actions share one row in DOM order.

### Notes Citation Chips

In Xem, a bullet that has source segments ends with one chip per segment, in the document's order. A chip is a link (`<a>`) to `/meetings/{id}?notes_source={snapshot}&segment={segment}#transcript` and reads the segment's start time in mono at 14px (a grouped range chip too), `mm:ss`, or `h:mm:ss` from one hour on. Its accessible name is "Nghe lại đoạn nguồn lúc …" with the same time, so the visible label stays inside the name. The chip is a small rounded flat pill: one-pixel accent border, accent-soft fill, accent ink (accent fill and accent-contrast ink on hover), at least 24px tall with a 6px gap after the text, wrapping with the bullet and never widening the frame down to 320px. Each chip is its own Tab stop with the usual two-pixel accent outline, offset two pixels so neighbours do not touch; forced colors draw it in `LinkText`. Nothing about a chip animates.

A chip belongs to a bullet only while the bullet's section heading and text equal what the notes were made with. An edited or moved bullet shows none and other bullets keep theirs, with one exception: bullets with the same heading and identical text cannot be told apart in the Markdown, so the group keeps its chips (each bullet its own, in order) only while the notes hold as many of them as they were made with. Editing or deleting one of the group, or adding a copy of it (including by editing another bullet into one), removes the chips of the whole group rather than risk one on the wrong bullet. Viết, the saved Markdown, copy and download never carry a chip or a link. Revisions made before citations were kept show none.

### Source Card

Opening a chip, or a pasted link, shows **Nguồn đã lưu lúc tạo notes** in the Transcript tab as its own normal-flow card before the transcript, separate from the fixed bottom dock: hairline box on the surface fill with the medium radius, the serif title with **Đóng nguồn** beside it (the button drops under the title on a narrow screen), the standing line that this is the frozen snapshot, a three-cell mono block with the time, the speaker and the meeting date of the snapshot (**—** when an older snapshot has none; one column at 520px and below), the snapshot's text behind a one-pixel accent rule, and a polite status line. Whenever the card shows, whether from a chip, a pasted link or Back and Forward, focus moves to its title without scrolling. When the current transcript differs from the snapshot a bordered warning-soft note under the text says so in words (the segment text or speaker changed, the transcript is another run, or the meeting date differs; a legacy snapshot with no date reads as a change once the meeting has its required date). **Tua bản ghi tới mốc này** seeks without playing.

The transcript row the source names carries a three-pixel accent bar, an accent border and the pill label **Nguồn của mục notes** (13px, accent on accent-soft, bordered), so the mark is text as well as colour and stays while playback moves on. If the segment ID is not in the transcript on screen, the row spanning its start time is marked. Reveal uses the actual safe rectangle: the ceiling is page `scrollPaddingTop` plus the row's `scroll-margin-top`, and the floor is the viewport bottom reduced by the visible dock's 12px gap and, when fixed and visible, the phone footer's 8px gap. A row above the ceiling, below the floor, or taller than the safe area is moved with the corresponding `window.scrollBy` delta; an already-safe row is a no-op, and an oversized row aligns its start to the ceiling. Reduced motion uses instant scrolling. The card title focus does not scroll the page, while the row reveal remains clear of the actual dock/footer.

### Notes Empty State

Without a complete transcript the Meeting notes tab holds one heading, **Cần transcript trước**, one line saying whether the transcript is being made or still has to be, and a secondary button to the Transcript tab. No action, no **Đổi…** and no select is drawn; the notes action returns with the first complete transcript.

### Notes Action

- **One action:** Under the notes heading one button names the saved choice: **Tạo notes · English · ChatGPT GPT 6.1 Sol** (output language, then provider and model). It is the one primary button of the tab. Once notes exist it reads **Tạo lại notes · …**, turns secondary and moves, with everything that belongs to it, after the saved document, so readers reach the saved work before generation settings. The panel’s duplicate visual heading is hidden with the accessible heading retained. The group moves as one: the button keeps its identity and any keyboard focus inside the group goes with it. When a task needs attention, the complete group returns above the document beside the visible task state and cancel action. Existing pending, disabled and retry semantics remain unchanged.
- **Đổi…:** A text button (14px, underlined, accent) beside the action, with `aria-expanded` and `aria-controls`, opens a flat region under it: the output language, provider and model selects in a wrapping row, the line saying what the next run uses (provider · model · effort), the save feedback, and the description of what is sent. The region is closed on every meeting until opened; opening and closing makes no request and no motion. Saving a choice, and the rule that nothing switches provider or model on its own, are as before.
- **Connect:** When the chosen provider is not connected, or has no usable model, the same button reads **Kết nối ChatGPT để tạo notes** or **Kết nối Google Antigravity để tạo notes** and opens the connections dialog at that provider's section, as its header button does. The line explaining why shows without opening **Đổi…**, with **Tải lại lựa chọn** when the saved choice could not be read. A run in progress keeps its own button. When the dialog reports the provider connected the button becomes the action again in place, so the dialog hands focus back to a control that is still there.
- **Speaker reminder:** While the current transcript still has speakers with the system's default name (“Speaker N”), one line under the action reads **Notes sẽ dùng tên người nói hiện tại: Speaker 1, Speaker 2.** (13px, secondary ink) followed by the link **Đặt tên trước**. The link opens the Transcript tab on the current transcript, replaces a past one on screen, switches the context card to **Người nói**, and focuses the speaker catalog heading, so the chips are the next Tab stops. The line never disables the action and steps aside while a run holds the source, when names cannot change.
- **Narrow:** The action's long name wraps inside the button. At 520px and below the button takes the full row and **Đổi…** sits below it; nothing scrolls sideways down to 320px.

### Navigation

The ASR Studio identity pairs a monoline speech waveform with a studio fader; the app mastheads, favicon and README logo share this mark. The wordmark reads “ASR Studio”.

Navigation is a quiet ledger rail: mono wordmark, uppercase technical section labels, compact rows, and an accent-soft current state. A compact sun/moon toggle sits beside the wordmark and exposes a dynamic accessible name for the opposite theme. The language switch borrows the portfolio's pattern: a mono button in the same square box that names the other language (**EN** in Vietnamese, **VI** in English), stores the choice and reloads the page. Vietnamese stays the default. On mobile the rail becomes a top bar containing the brand, language and theme toggles, plus the two provider logo buttons on the same row; the access page keeps its existing masthead arrangement.

### Operational Status

Provider connection appears as two equal-width sticky sidebar-footer buttons, OpenAI and Google, directly above the GitHub/version block. On phones they become logo buttons using the inline OpenAI and Google SVG marks, with no third-party asset loading. The phone footer places these provider buttons beside the Settings/GitHub icon pair and its Version line; the theme/language toggles stay in the masthead. Provider buttons show a status LED at the top right and keep their full names accessible while hiding the text visually. Each button pairs a status dot with explicit status text and its own accessible name. The ChatGPT usage link in the Settings dialog is 14px.

The dialog title is the Vietnamese **Cài đặt** h2 above a fixed-height two-column body. The desktop navigation has four titled sections on a subtle surface (see the rail description below); the scrolling content column shows one section at a time. The selected tab uses the soft accent fill, accent border and heavier weight. At 680px and below, the list becomes a row above the content. At 22.5rem and below, the **Theme** choices use two even rows with one choice per row. Arrow keys, Home and End move between sections on either axis.

The **Tổng quan** (Overview) page is read-only and lists **OpenAI**, **Google Antigravity** and disabled **Local AI** with **Coming later**. On phones only top-level items remain in the row; provider and processing pages expose a back link. Each provider page always includes an account disclosure: it is closed when connected and steady, open while disconnected or while sign-in, an error, confirmation or focus requires it, and account rows appear only when account data exists. Its marker rotates over 150 ms, with the existing reduced-motion override removing that transition. Each help line sits under the control it explains, and disconnect confirmation uses the danger colours. The page title is 18px Inter Variable 600, group titles are 15px Inter Variable 600, and the dialog title is the only serif heading.

**Theme** holds language and display-mode radio groups for system, light and dark. They always show the value in use and remain browser preferences owned by `i18n.js` and `theme.js`; a language change reloads the page and reopens Settings at Theme. **About** holds the software description, real version, source link, developer's name and website.

**ASR Model** lists the three catalog models from the real `/api/asr-models` read as hairline rows. Each row shows the name, a **Mặc định** badge on the model that **Tự động** resolves to, and a status badge with one of **Sẵn sàng**, **Chưa chuẩn bị**, **Cần GPU NVIDIA** or **Chưa kiểm tra được**. Each status badge pairs colour with text. An unprepared model shows required and remaining space and a primary **Cài đặt model** button. During installation, the status badge reads **Đang cài đặt** in the accent tint. The row shows the phase, a 6px `task-progress-bar`, received and total bytes in mono, and a secondary **Hủy** button. Conversion has no number and uses a dashed bar. A failure shows a plain danger sentence with primary **Thử lại**. Short free space disables the button and states the shortfall. The row keeps focus: the replacement button receives focus. Without a running installer, the row keeps the prepare guidance and a read-only, copyable command field that wraps the whole command and keeps the model name visible. With no worker, the rows omit the repeated reason and one line above the list states the reason. Qwen3-ASR states the GPU requirement in plain words.

The dialog adds no new colour or size tokens; every size is a `--text-*` token. In the transcript workspace, the outer **ASR & Diarization** disclosure closes after a completed generation; its nested runtime-profile **Chi tiết xử lý** disclosure holds the runtime facts. When a focused status completes and the metadata closes, focus moves to the visible summary, which describes that status. The completion live region remains accessible outside the disclosure. Other controls retain focus; ordinary refreshes preserve scroll. Task measurements, generations, timestamps and diagnostic IDs use mono metadata inside flat bordered groups. Loading, saved, warning and error states pair semantic colour with explicit language. Transcript and history layouts belong to this product; preserve their scan order when restyling.

## Do's and Don'ts

### Do:

- **Do** use semantic tokens from `design-system.css`; add a role there before adding a page-specific color.
- **Do** load fonts and visual assets from the packaged application only.
- **Do** preserve visible keyboard focus, semantic labels, and reduced-motion behavior.
- **Do** keep operational state compact, textual, and easy to scan in both themes.
- **Do** verify new surfaces at desktop and narrow mobile widths in light and dark modes.

### Don't:

- **Don't** return to the teal, blue-black SaaS dashboard palette.
- **Don't** copy portfolio hero, timeline, or marketing-page composition into the workspace.
- **Don't** use burgundy for success, warning, or danger.
- **Don't** introduce gradients, glass effects, heavy shadows, pill-shaped primary controls, or decorative card grids.
- **Don't** stack uppercase mono overlabels directly above headings; put essential state in operational metadata.
- **Don't** load fonts, icons, CSS, scripts, telemetry, or visual assets from third-party origins at runtime.


## Workspace composition correction (#295)

The handoff v2 prototype defines the visual composition. The previous functional
parity work did not establish acceptance of its layout. Use a compact 252px rail,
a quiet breadcrumb/header, one restrained meeting title, grouped real status,
stable tabs, and a document toolbar outside the Notes paper. Reading mode shows
copy/export/history/edit actions; Save and Cancel belong to an active draft.
Provenance and routine processing detail follow the document. Keep live/error
feedback and recovery actions available when needed.

Transcript uses a reading column with an adjacent segment/speaker context panel
on wide screens and a disclosure on smaller screens. Its compact transport docks
at the bottom, above the persistent phone footer. An accessible Details disclosure
exposes the browser's native controls on the same audio element. Seek, playback,
volume, follow scrolling, source pins and generation ownership remain real.

Settings rail: group titles are plain uppercase mono text with a wide gap
between groups; each item leads with a 16px line icon, left-aligned with the
title text. Page kickers read `<group title> / <item label>`.

Settings remains a native modal with its full provider-specific forms. Its rail,
selected states and quiet grouped surfaces share the workspace grammar; it does
not become the prototype's workspace route. Calendar retains month/year selection,
event chips and selected-day details. Import retains its
existing popup, server policy, validation, options and cancel/retry states.

Keep the owner's original centered Settings/GitHub icon pair with Version below.
On phones, keep provider launchers and that footer reachable above a reserved
content inset. Model readiness, provider connection, selected defaults and online
reachability come from their existing independent contracts. Prototype counts,
installed models and connected badges are illustrative, never production state.


The composition's headline endpoints and compact breadcrumb size above follow
`.meeting-intro h2`, `.calendar-head h2` and the phone `.workspace-breadcrumb`
rules in `shell.css`/`history.css`. Small status pills use a rounded outline;
primary actions keep the existing small control radius. The calendar picker uses
the theme's `--shadow-color`, including in dark mode. Notes source markers and
email-compatible exported styling retain their existing semantic contracts.
