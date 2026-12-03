import { AUTO_REFRESH_HINT, type StripItem } from '../analysisProgress'
import { panelPercent } from '../loadPanel'

interface Props {
  items: StripItem[]
}

export function ActivityBar({ items }: Props) {
  if (items.length === 0) return null
  return (
    <div className="lbs" role="status" aria-live="polite" data-testid="activity-bar">
      <i className="ed" aria-hidden="true" />
      <div className="its">
        {items.map((item) => (
          <span key={item.key} className="it" data-testid="activity-item">
            <b className="tg">{item.tag}</b>
            <span className="tx">{item.text}</span>
            <span className={item.fraction === undefined ? 'bar indeterminate' : 'bar'} aria-hidden="true">
              {item.fraction === undefined ? <i className="sw" /> : <i className="f" style={{ width: `${panelPercent(item.fraction)}%` }} />}
            </span>
            {item.fraction !== undefined && <span className="pc">{panelPercent(item.fraction)}%</span>}
          </span>
        ))}
      </div>
      <span className="hn">{AUTO_REFRESH_HINT}</span>
    </div>
  )
}
