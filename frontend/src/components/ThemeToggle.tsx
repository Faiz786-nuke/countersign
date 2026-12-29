import { toggleTheme, useTheme } from '../lib/theme'

export function ThemeToggle() {
  const dark = useTheme() === 'dark'
  return (
    <button
      type="button"
      className="icon-button theme-toggle"
      aria-label={dark ? 'Switch to bright mode' : 'Switch to dark mode'}
      title={dark ? 'Bright mode' : 'Dark mode'}
      onClick={(event) => toggleTheme(event.currentTarget)}
    >
      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
        {dark ? (
          <>
            <circle cx="12" cy="12" r="4.2" />
            <path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7" />
          </>
        ) : (
          <path d="M20 14.2A8.2 8.2 0 0 1 9.8 4a8.2 8.2 0 1 0 10.2 10.2Z" />
        )}
      </svg>
    </button>
  )
}
