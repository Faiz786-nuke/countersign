---
version: alpha
name: Countersign
description: Fraud operations desk. A banknote inspected in daylight and under a UV lamp.
colors:
  light:
    background: "#E9EEEC"
    surface: "#F8FAF9"
    surface-raised: "#FFFFFF"
    surface-sunken: "#DDE5E1"
    outline: "#C0CCC7"
    outline-strong: "#6F807A"
    on-surface: "#14201D"
    on-surface-muted: "#4A5954"
    primary: "#0E4F63"
    primary-hover: "#0A3D4D"
    on-primary: "#FFFFFF"
    primary-container: "#CDE2E8"
    block: "#A3174A"
    on-block: "#FFFFFF"
    block-container: "#F7DCE5"
    review: "#744B00"
    review-container: "#F5E5BF"
    clear: "#1A6241"
    clear-container: "#D1E9DB"
    chart-series: "#0A7AA6"
    chart-block: "#B81D56"
    chart-review: "#B98200"
  dark:
    background: "#110F24"
    surface: "#191733"
    surface-raised: "#232046"
    surface-sunken: "#0C0A1B"
    outline: "#39356A"
    outline-strong: "#7D78B5"
    on-surface: "#E9E8F7"
    on-surface-muted: "#ACA9CF"
    primary: "#74CDF2"
    primary-hover: "#A2E0FA"
    on-primary: "#07202B"
    primary-container: "#1C3A57"
    block: "#FF85A8"
    on-block: "#3A0419"
    block-container: "#471A3B"
    review: "#F0D264"
    review-container: "#3B3322"
    clear: "#7BE3B0"
    clear-container: "#163C3A"
    chart-series: "#3597C4"
    chart-block: "#E0557F"
    chart-review: "#B8941F"
typography:
  display:
    fontFamily: Besley Variable
    fontSize: 34px
    fontWeight: 560
    lineHeight: 1.15
    letterSpacing: -0.01em
  headline:
    fontFamily: Besley Variable
    fontSize: 24px
    fontWeight: 560
    lineHeight: 1.25
  title:
    fontFamily: Hanken Grotesk Variable
    fontSize: 17px
    fontWeight: 650
    lineHeight: 1.35
  body:
    fontFamily: Hanken Grotesk Variable
    fontSize: 15px
    fontWeight: 420
    lineHeight: 1.5
  label:
    fontFamily: Hanken Grotesk Variable
    fontSize: 13px
    fontWeight: 550
    lineHeight: 1.4
  figure:
    fontFamily: Hanken Grotesk Variable
    fontSize: 48px
    fontWeight: 600
    lineHeight: 1
    letterSpacing: -0.02em
  data:
    fontFamily: Spline Sans Mono Variable
    fontSize: 13px
    fontWeight: 450
    lineHeight: 1.45
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 24px
  2xl: 32px
  3xl: 48px
rounded:
  sm: 4px
  md: 8px
  lg: 14px
  full: 999px
motion:
  quick:
    duration: 120ms
    timingFunction: ease-out
  settle:
    duration: 260ms
    timingFunction: cubic-bezier(0.2, 0.8, 0.2, 1)
  lamp:
    duration: 620ms
    timingFunction: cubic-bezier(0.5, 0, 0.2, 1)
components:
  page:
    backgroundColor: "{colors.light.background}"
    textColor: "{colors.light.on-surface}"
    typography: "{typography.body}"
  page-dark:
    backgroundColor: "{colors.dark.background}"
    textColor: "{colors.dark.on-surface}"
    typography: "{typography.body}"
  panel:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.on-surface-muted}"
    rounded: "{rounded.lg}"
    padding: "{spacing.xl}"
  panel-dark:
    backgroundColor: "{colors.dark.surface}"
    textColor: "{colors.dark.on-surface-muted}"
    rounded: "{rounded.lg}"
    padding: "{spacing.xl}"
  button-primary:
    backgroundColor: "{colors.light.primary}"
    textColor: "{colors.light.on-primary}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    height: 40px
  button-primary-hover:
    backgroundColor: "{colors.light.primary-hover}"
    textColor: "{colors.light.on-primary}"
  button-primary-dark:
    backgroundColor: "{colors.dark.primary}"
    textColor: "{colors.dark.on-primary}"
  button-primary-dark-hover:
    backgroundColor: "{colors.dark.primary-hover}"
    textColor: "{colors.dark.on-primary}"
  button-block:
    backgroundColor: "{colors.light.block}"
    textColor: "{colors.light.on-block}"
    rounded: "{rounded.md}"
    height: 40px
  button-block-dark:
    backgroundColor: "{colors.dark.block}"
    textColor: "{colors.dark.on-block}"
  tag-block:
    backgroundColor: "{colors.light.block-container}"
    textColor: "{colors.light.block}"
    rounded: "{rounded.sm}"
  tag-block-dark:
    backgroundColor: "{colors.dark.block-container}"
    textColor: "{colors.dark.block}"
  tag-review:
    backgroundColor: "{colors.light.review-container}"
    textColor: "{colors.light.review}"
    rounded: "{rounded.sm}"
  tag-review-dark:
    backgroundColor: "{colors.dark.review-container}"
    textColor: "{colors.dark.review}"
  tag-clear:
    backgroundColor: "{colors.light.clear-container}"
    textColor: "{colors.light.clear}"
    rounded: "{rounded.sm}"
  tag-clear-dark:
    backgroundColor: "{colors.dark.clear-container}"
    textColor: "{colors.dark.clear}"
  row-selected:
    backgroundColor: "{colors.light.primary-container}"
    textColor: "{colors.light.on-surface}"
  row-selected-dark:
    backgroundColor: "{colors.dark.primary-container}"
    textColor: "{colors.dark.on-surface}"
  field:
    backgroundColor: "{colors.light.surface-raised}"
    textColor: "{colors.light.on-surface}"
    rounded: "{rounded.md}"
    height: 40px
  field-dark:
    backgroundColor: "{colors.dark.surface-raised}"
    textColor: "{colors.dark.on-surface}"
  code-well:
    backgroundColor: "{colors.light.surface-sunken}"
    textColor: "{colors.light.on-surface}"
    typography: "{typography.data}"
    rounded: "{rounded.sm}"
  code-well-dark:
    backgroundColor: "{colors.dark.surface-sunken}"
    textColor: "{colors.dark.on-surface}"
  divider:
    backgroundColor: "{colors.light.outline}"
    height: 1px
  divider-dark:
    backgroundColor: "{colors.dark.outline}"
    height: 1px
  field-border:
    backgroundColor: "{colors.light.outline-strong}"
    size: 1px
  field-border-dark:
    backgroundColor: "{colors.dark.outline-strong}"
    size: 1px
  chart-series:
    backgroundColor: "{colors.light.chart-series}"
    rounded: "{rounded.sm}"
  chart-block:
    backgroundColor: "{colors.light.chart-block}"
    rounded: "{rounded.sm}"
  chart-review:
    backgroundColor: "{colors.light.chart-review}"
    rounded: "{rounded.sm}"
  chart-series-dark:
    backgroundColor: "{colors.dark.chart-series}"
    rounded: "{rounded.sm}"
  chart-block-dark:
    backgroundColor: "{colors.dark.chart-block}"
    rounded: "{rounded.sm}"
  chart-review-dark:
    backgroundColor: "{colors.dark.chart-review}"
    rounded: "{rounded.sm}"
---

# Countersign

## Overview

A desk for fraud analysts who clear a queue of flagged payments all day. It should feel like a well-made
inspection instrument: calm, exact and quick to the hand.

The visual world is the security printing on banknotes, which is the original anti-fraud interface. Bright
mode is the note in daylight. Dark mode is the same note under an ultraviolet lamp. They are two designed
states of one object, and neither is derived from the other.

One element carries the identity: the **risk seal**, a guilloche rosette drawn from each payment's own
details. Everything around it stays quiet.

## Colors

Colour tokens come in two groups with identical names, `light` and `dark`. Code refers to the role only.

- **Primary, petrol intaglio (#0E4F63) / fluorescent blue (#74CDF2):** the main action, the current
  selection, links, and single-series charts.
- **Block, serial carmine (#A3174A) / fluorescent pink (#FF85A8):** stopped payments and confirmed fraud.
- **Review, ochre (#744B00) / fluorescent yellow (#F0D264):** waiting for a person.
- **Clear, banknote green (#1A6241) / fluorescent green (#7BE3B0):** passed or released.
- **Neutrals** lean green by day and violet under the lamp. There is no pure grey and no pure black.

Block, review and clear are reserved for state. They never decorate, and never stand for a chart category
that is not one of those states.

Chart fills use their own steps (`chart-series`, `chart-block`, `chart-review`). The text inks are too dark
by day and too bright under the lamp to work as filled shapes. The chart steps were checked for lightness,
chroma, colour-blind separation and 3:1 contrast on the panel surface of each theme.

## Typography

- **Besley**, a Clarendon, is the lettering of cheques and banknotes. It is used for the product name, page
  titles and the amount on a case, and nowhere else.
- **Hanken Grotesk** does all the work: labels, body, numbers in charts and tables. Columns of figures use
  tabular numerals.
- **Spline Sans Mono** is for things a person might copy exactly: payment ids, rule conditions.

Labels are sentence case at normal tracking. Hierarchy comes from size and weight, never from capitals.

## Layout

A single top bar, then the page. The queue fills the window as two panes, a 380px list and the case, each
with its own scroll. Other pages sit in a 1120px column. Below 900px the queue becomes one pane at a time.

Spacing uses the seven steps in the tokens. Related items sit 8 to 12px apart, groups 24px, sections 32 to 48px.

## Elevation & Depth

Daylight separates surfaces with paper tone and one hairline. The lamp separates them by brightness: closer
is lighter. Only things that float over the page (dialogs, the command palette, toasts) cast a shadow. Only
the risk seal glows, and only under the lamp.

## Shapes

4px on tags and code, 8px on controls, 14px on panels. Switches are the only pills.

## Motion & Micro-interaction

- **Quick** for hover, press and focus.
- **Settle** for anything that arrives or changes value: dialogs, toasts, the seal re-forming.
- **Lamp** for the theme change alone: the new theme spreads in a circle from the toggle.

With reduced motion requested, every one of these becomes an instant change.

## Voice & Content Strategy

Plain verbs, sentence case, specific numbers. A button names its result ("Confirm fraud") and the message
that follows repeats the words ("Confirmed as fraud"). Scores are ranks: "riskier than 99.2% of ordinary
traffic", never "99.2% fraud". Errors say what happened and what to do.

## Components

- **Risk seal.** Drawn from the payment's details, coloured by its outcome. Clean when ordinary, broken when
  risky. Once per case, always next to the same information in words.
- **Tag.** State as a word on its container colour.
- **Queue row.** Amount and flag reason first, id and time second. Selected rows use the primary container.
- **Rank meter.** The model's rank on a scale that stretches the top end, because that is where decisions happen. The
  review line is always marked and labelled.
- **Count badge.** Work that is waiting, in the menu. Hidden at zero.
- **Toast.** Confirms an action or announces a new case, with one thing to do about it.
- **Buttons.** One filled button per decision. The alternative is outlined. Shortcut keys are shown inside.
- **Fields.** Label above, help or error below, never placeholder-as-label.

## Do's and Don'ts

- Do keep text at WCAG AA (4.5:1) or better in both themes.
- Do pair every state colour with its word.
- Do generate CSS from this file with `npm run tokens`.
- Don't type a colour value into component CSS.
- Don't put more than one seal on a screen.
- Don't use Besley below 20px.
- Don't show a model score as a probability.
