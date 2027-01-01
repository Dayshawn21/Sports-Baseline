import { SlateDigest } from '~/components/shared/SlateDigest'
import { Link } from 'react-router-dom'
import type { TennisDigestItem } from '~/utils/tennisSlate'

interface Props {
  priced: TennisDigestItem[]
  /** "12 matches to start · next Tue 9:00 AM CT · 2 model-market gaps", under the no-picks headline. */
  status: string
}

/**
 * A slate with a priced best bet shows those picks as boxes, in gray: their EV is the model's own estimate.
 * Otherwise one banner says there are none; each match's lean and gap stay in the table below.
 */
export default function TennisSlateDigest({ priced, status }: Props) {
  if (priced.length > 0) return <SlateDigest label="Priced picks · model estimate, not validated" labelId="tennis-digest-label">
    {priced.map((item) => {
      return <Link key={item.matchKey} to={item.analysisPath} className="slate-digest__play tennis-digest__play">
        <strong>{item.pick}</strong>
        <span className="slate-digest__what">{item.what}</span>
        <span className="slate-digest__what">{item.when}</span>
        <span className="slate-digest__num"><span>{item.odds}</span><span className="tennis-digest__ev">{item.ev} EV</span></span>
        <span className="tennis-digest__foot">
          <span className="tennis-tier is-neutral">{item.tier}</span>
          {item.tone && <span className={`tennis-tour-tag is-${item.tone}`}>{item.tourLabel}</span>}
        </span>
      </Link>
    })}
  </SlateDigest>
  return <section className="tennis-slate-banner" aria-labelledby="tennis-no-picks">
    <div>
      <h2 id="tennis-no-picks" className="tennis-slate-banner__title">No validated match picks</h2>
      {status && <p className="tennis-slate-banner__status">{status}</p>}
    </div>
    <span className="tennis-slate-banner__caveat">All values gray · reference only</span>
  </section>
}
