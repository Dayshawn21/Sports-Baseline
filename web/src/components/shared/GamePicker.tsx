import { Select } from 'antd'
import './player-picker.css'

interface Props {
  options: Array<{ value: string, label: string }>
  value: string[]
  onChange: (games: string[]) => void
  noun?: 'games' | 'matches'
}

export default function GamePicker({ options, value, onChange, noun = 'games' }: Props) {
  return <Select className="game-picker" mode="multiple" allowClear aria-label={`Choose ${noun}`} placeholder={`All ${noun}`}
    value={value} onChange={onChange} maxTagCount="responsive" showSearch={false} options={options} />
}
