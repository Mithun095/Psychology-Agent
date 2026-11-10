import { cx } from './ui';
import type { Profile, ScreenerResult } from '../lib/api';

const NAMES: Record<string, string> = {
  phq9: 'Depression (PHQ-9)', gad7: 'Anxiety (GAD-7)', cssrs: 'Safety (C-SSRS)',
  ema_sleep: 'Sleep check-in', ema_stress: 'Stress check-in', ema_energy: 'Energy check-in',
};
const screenerName = (id: string) => NAMES[id] || id;
// Stored results carry no max_score (only a fresh submit does): fall back to each scale's
// maximum, else the highest score seen, so the chart never divides by undefined (NaN).
const MAX: Record<string, number> = { phq9: 27, gad7: 21, cssrs: 6 };
const scaleMax = (id: string, items: ScreenerResult[]) =>
  items[0].max_score || MAX[id] || (id.startsWith('ema_') ? 5 : Math.max(1, ...items.map(r => r.score)));

export function MoodTrend({ points }: { points: Profile['mood_trend'] }) {
  const recent = points.slice(-24);
  if (recent.length === 0) return <p className="text-[15px] text-muted">No readings yet.</p>;
  return (
    <div>
      <div role="img" aria-label={`Your last ${recent.length} mood readings`} className="flex h-16 items-end gap-1">
        {recent.map((p, i) => {
          const h = Math.round(12 + ((p.valence + 1) / 2) * 40); // valence -1..1 → 12..52px
          const tone = p.valence > 0.2 ? 'bg-ok' : p.valence < -0.2 ? 'bg-thread' : 'bg-line-2';
          return <div key={i} title={`${p.mood} (${p.valence.toFixed(1)})`} className={cx('w-2 rounded-full', tone)} style={{ height: h }} />;
        })}
      </div>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-muted" aria-hidden="true">
        <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-ok" />Lighter</span>
        <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-line-2" />Steady</span>
        <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full bg-thread" />Heavier</span>
      </div>
    </div>
  );
}

export function ScreenerTrend({ results }: { results: ScreenerResult[] }) {
  if (results.length === 0) return <p className="text-[15px] text-muted">No screeners taken yet.</p>;

  // Group by screener id
  const byScreener: Record<string, ScreenerResult[]> = {};
  results.forEach(r => {
    if (!byScreener[r.screener]) byScreener[r.screener] = [];
    byScreener[r.screener].push(r);
  });

  return (
    <div className="space-y-6">
      {Object.entries(byScreener).map(([id, items]) => {
        // Items are newest first, so reverse to chart oldest to newest
        const timeline = [...items].reverse();
        if (timeline.length < 2) {
          return (
            <div key={id}>
              <div className="mb-1 text-[15px] font-semibold text-ink">{screenerName(id)}</div>
              <p className="text-[14px] text-muted">One more result and a trend will show here.</p>
            </div>
          );
        }

        const maxScore = scaleMax(id, items);
        const width = 300;
        const height = 60;
        const pts = timeline.map((r, i) => {
          const x = (i / (timeline.length - 1)) * width;
          const y = height - (r.score / maxScore) * height;
          return `${x},${y}`;
        }).join(' ');

        return (
          <div key={id}>
            <div className="mb-2 flex items-baseline justify-between gap-3">
              <span className="text-[15px] font-semibold text-ink">{screenerName(id)}</span>
              <span className="text-[13px] text-muted">{timeline.length} results</span>
            </div>
            <div className="rounded-ctl bg-surface-2 px-3 pb-2 pt-3">
              <svg viewBox={`0 -10 ${width} ${height + 20}`} className="h-16 w-full overflow-visible" preserveAspectRatio="none"
                role="img" aria-label={`${screenerName(id)} scores over ${timeline.length} results, latest ${timeline[timeline.length - 1].score} of ${maxScore}`}>
                <polyline points={pts} fill="none" stroke="rgb(var(--thread))" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
                {timeline.map((r, i) => {
                  const x = (i / (timeline.length - 1)) * width;
                  const y = height - (r.score / maxScore) * height;
                  // Zero-length round-capped line = a dot that stays round under preserveAspectRatio="none".
                  return <line key={i} x1={x} y1={y} x2={x} y2={y} stroke="rgb(var(--thread))" strokeWidth="7" strokeLinecap="round" vectorEffect="non-scaling-stroke" />;
                })}
              </svg>
              <div className="mt-2 flex justify-between text-[13px] text-muted">
                <span>{new Date(timeline[0].created_at || '').toLocaleDateString()}</span>
                <span>{new Date(timeline[timeline.length - 1].created_at || '').toLocaleDateString()}</span>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
