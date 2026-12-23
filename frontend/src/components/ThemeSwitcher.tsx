/**
 * Global Theme Switcher Pill
 * Toggles across the entire application:
 *   1. Vibrant Academic (Rich, colorful, warm classroom ambiance)
 *   2. Studio Obsidian (Tactical deep dark console)
 *   3. Modern Daylight (Clean, bright, crisp Scandinavian light theme)
 */
import { Sparkles, Moon, Sun } from 'lucide-react'
import { useStore } from '../store'

export default function ThemeSwitcher() {
  const theme = useStore((s) => s.theme)
  const setTheme = useStore((s) => s.setTheme)

  const themes: Array<{ id: 'vibrant' | 'dark' | 'daylight'; label: string; icon: typeof Sparkles }> = [
    { id: 'vibrant',  label: 'Vibrant',  icon: Sparkles },
    { id: 'dark',     label: 'Obsidian', icon: Moon },
    { id: 'daylight', label: 'Daylight', icon: Sun },
  ]

  const nextTheme = () => {
    const ids: Array<'vibrant' | 'dark' | 'daylight'> = ['vibrant', 'dark', 'daylight']
    const nextIdx = (ids.indexOf(theme) + 1) % ids.length
    setTheme(ids[nextIdx])
  }

  const currentThemeObj = themes.find((t) => t.id === theme) || themes[0]
  const Icon = currentThemeObj.icon

  return (
    <button
      onClick={nextTheme}
      className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-mono bg-bg-card border border-bg-border text-slate-300 hover:text-white hover:border-slate-500 transition-all shadow-2xs"
      title={`Active Theme: ${currentThemeObj.label}. Click to cycle.`}
    >
      <Icon
        size={13}
        className={
          theme === 'vibrant'
            ? 'text-cyan-400'
            : theme === 'daylight'
            ? 'text-amber-500'
            : 'text-emerald-400'
        }
      />
      <span className="capitalize">{currentThemeObj.label}</span>
    </button>
  )
}
