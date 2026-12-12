import { addIcons } from '@siemens/ix-icons'
import { iconMoon, iconSun } from '@siemens/ix-icons/icons'
import { IxIconButton } from '@siemens/ix-react'
import { useTheme } from './theme'

addIcons({ iconMoon, iconSun })

/** Switches between the light and the dark theme; shows the one it switches to. */
export default function ThemeToggle() {
  const { theme, toggle } = useTheme()
  const next = theme === 'dark' ? 'light' : 'dark'
  return (
    <IxIconButton
      icon={next === 'light' ? iconSun : iconMoon}
      variant="subtle-tertiary"
      aria-label={`Switch to the ${next} theme`}
      title={`Switch to the ${next} theme`}
      onClick={toggle}
    />
  )
}
