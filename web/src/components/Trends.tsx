import { cx } from './ui';
import type { Profile, ScreenerResult } from '../lib/api';

export function MoodTrend({ points }: { points: Profile['mood_trend'] }) {
  const recent = points.slice(-24);
  if (recent.length === 0) return <p className="text-[13px] text-muted">No readings yet.</p>;
  return (
    <div className="flex h-16 items-end gap-1">
      {recent.map((p, i) => {
        const h = Math.round(12 + ((p.valence + 1) / 2) * 40); // valence -1..1 → 12..52px
        const tone = p.valence > 0.2 ? 'bg-primary' : p.valence < -0.2 ? 'bg-warm' : 'bg-mind';
        return <div key={i} title={`${p.mood} (${p.valence.toFixed(1)})`} className={cx('w-2 rounded-full', tone)} style={{ height: h }} />;
      })}
    </div>
  );
}

export function ScreenerTrend({ results }: { results: ScreenerResult[] }) {
  if (results.length === 0) return <p className="text-[13px] text-muted">No screeners taken yet.</p>;
  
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
               <div className="flex items-center justify-between mb-2">
                 <span className="text-[12px] font-medium text-ink uppercase tracking-wider">{id === 'phq9' ? 'Depression (PHQ-9)' : id === 'gad7' ? 'Anxiety (GAD-7)' : id}</span>
               </div>
               <p className="text-[12px] text-muted">More data needed for a trend.</p>
             </div>
           );
        }

        const maxScore = items[0].max_score;
        const width = 300;
        const height = 60;
        const pts = timeline.map((r, i) => {
          const x = (i / (timeline.length - 1)) * width;
          const y = height - (r.score / maxScore) * height;
          return `${x},${y}`;
        }).join(' ');

        return (
          <div key={id}>
            <div className="flex items-center justify-between mb-2">
              <span className="text-[12px] font-medium text-ink uppercase tracking-wider">{id === 'phq9' ? 'Depression (PHQ-9)' : id === 'gad7' ? 'Anxiety (GAD-7)' : id}</span>
              <span className="text-[11px] text-muted">{timeline.length} entries</span>
            </div>
            <div className="relative border-b border-line pb-1">
              <svg viewBox={`0 -10 ${width} ${height + 20}`} className="w-full h-16 overflow-visible" preserveAspectRatio="none">
                <polyline points={pts} fill="none" stroke="#6A5BD0" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                {timeline.map((r, i) => {
                  const x = (i / (timeline.length - 1)) * width;
                  const y = height - (r.score / maxScore) * height;
                  return <circle key={i} cx={x} cy={y} r="3" fill="var(--color-surface)" stroke="#6A5BD0" strokeWidth="2" />;
                })}
              </svg>
              {/* Tooltips/labels roughly aligned */}
              <div className="mt-2 flex justify-between text-[10px] text-muted font-mono">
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
