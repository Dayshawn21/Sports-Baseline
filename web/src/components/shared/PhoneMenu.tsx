import { Menu } from 'antd'
import { phoneMenuItems } from '~/utils/sportNav'

interface PhoneMenuProps {
  pathname: string
  adminVisible: boolean
  /** The sport's Model record, which the phone tab bar gives up to Watchlist. */
  modelPath: string | null
  onNavigate: (path: string) => void
}

/** The phone More drawer's page list. Its own chunk, because antd's Menu is the shell's heaviest dependency. */
export default function PhoneMenu({ pathname, adminVisible, modelPath, onNavigate }: PhoneMenuProps) {
  return (
    <Menu
      theme="dark"
      mode="inline"
      selectedKeys={[pathname]}
      items={phoneMenuItems(adminVisible, modelPath)}
      onClick={({ key }) => onNavigate(key)}
      style={{ borderRight: 'none' }}
    />
  )
}
