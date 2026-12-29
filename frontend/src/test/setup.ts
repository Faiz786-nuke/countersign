import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

afterEach(cleanup)

// jsdom has no layout, so these are missing. Every media query matches except those about motion or colour.
window.matchMedia = (query: string) =>
  Object.assign(new EventTarget(), { matches: query.includes('min-width'), media: query }) as MediaQueryList
// Current browsers return a promise from this.
Element.prototype.scrollIntoView = vi.fn(() => Promise.resolve()) as unknown as Element['scrollIntoView']
HTMLDialogElement.prototype.showModal = function () {
  this.open = true
}
HTMLDialogElement.prototype.close = function () {
  this.open = false
}
