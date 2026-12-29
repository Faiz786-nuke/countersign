// Turns the tokens in DESIGN.md into CSS variables. `--check` fails if the committed file is out of date.
import { readFileSync, writeFileSync } from 'node:fs'
import { parse } from 'yaml'

const source = new URL('../../DESIGN.md', import.meta.url)
const target = new URL('../src/styles/tokens.css', import.meta.url)

const tokens = parse(readFileSync(source, 'utf8').split(/^---$/m)[1])
const block = (selector, lines) => `${selector} {\n${lines.map((l) => `  ${l};`).join('\n')}\n}\n`
const colors = (theme) => Object.entries(theme).map(([name, value]) => `--${name}: ${value.toLowerCase()}`)

const shared = [
  ...Object.entries(tokens.typography).flatMap(([name, t]) => [
    `--font-${name}: ${t.fontWeight} ${t.fontSize}/${t.lineHeight} '${t.fontFamily}', ${
      t.fontFamily.includes('Mono') ? 'ui-monospace, monospace' : t.fontFamily.includes('Besley') ? 'serif' : 'system-ui, sans-serif'
    }`,
    `--tracking-${name}: ${t.letterSpacing ?? 'normal'}`,
  ]),
  ...Object.entries(tokens.spacing).map(([name, value]) => `--space-${name}: ${value}`),
  ...Object.entries(tokens.rounded).map(([name, value]) => `--radius-${name}: ${value}`),
  ...Object.entries(tokens.motion).map(([name, m]) => `--motion-${name}: ${m.duration} ${m.timingFunction}`),
]

const css = [
  '/* Generated from DESIGN.md by `npm run tokens`. Do not edit. */\n',
  block(':root', shared),
  block(":root,\n:root[data-theme='light']", ['color-scheme: light', ...colors(tokens.colors.light)]),
  block(":root[data-theme='dark']", ['color-scheme: dark', ...colors(tokens.colors.dark)]),
].join('\n')

if (process.argv.includes('--check')) {
  if (readFileSync(target, 'utf8') !== css) {
    console.error('src/styles/tokens.css is out of date with DESIGN.md. Run `npm run tokens`.')
    process.exit(1)
  }
} else {
  writeFileSync(target, css)
}
