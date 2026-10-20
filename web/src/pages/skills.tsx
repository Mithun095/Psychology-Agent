import { useEffect, useState, useCallback } from 'react';
import { Shell } from '../components/Shell';
import { Banner, Card, Chip, Spinner } from '../components/ui';
import { SkillExercise } from '../components/SkillExercise';
import { useRequireAuth } from '../lib/auth';
import * as api from '../lib/api';
import type { DbtModule, DbtSkill, SkillPractice } from '../lib/api';

export default function SkillsPage() {
  const { user } = useRequireAuth();
  const [modules, setModules] = useState<DbtModule[]>([]);
  const [history, setHistory] = useState<SkillPractice[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [active, setActive] = useState<{ module: DbtModule; skill: DbtSkill } | null>(null);

  const load = useCallback(async () => {
    try {
      const [m, h] = await Promise.all([api.getSkillModules(), api.getSkillHistory()]);
      setModules(m.modules);
      setHistory(h.practices);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Could not load skills');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { if (user) load(); }, [user, load]);

  if (!user) return null;

  const titleOf = (skillId: string) =>
    modules.flatMap(m => m.skills).find(s => s.id === skillId)?.title || skillId;

  return (
    <Shell>
      {loading ? (
        <div className="flex items-center gap-2 text-muted"><Spinner /> Loading skills…</div>
      ) : active ? (
        <div className="mx-auto max-w-2xl animate-rise">
          <SkillExercise
            skill={active.skill}
            moduleId={active.module.id}
            moduleTitle={active.module.title}
            onDone={p => { setHistory(h => [p, ...h]); setActive(null); }}
            onCancel={() => setActive(null)}
          />
        </div>
      ) : (
        <div className="mx-auto max-w-4xl animate-rise">
          <div className="mb-6">
            <span className="eyebrow">Evidence-based tool</span>
            <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">DBT Skills</h1>
            <p className="mt-1 text-[14px] text-muted">
              Short, guided exercises from Dialectical Behavior Therapy. Pick one that fits how you feel right now.
            </p>
          </div>

          {error && <Banner tone="signal" className="mb-4">{error}</Banner>}

          <div className="space-y-8">
            {modules.map(module => (
              <section key={module.id}>
                <h2 className="font-display text-xl font-semibold text-ink">{module.title}</h2>
                <p className="mt-1 text-[13px] text-muted">{module.description}</p>
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  {module.skills.map(skill => (
                    <button
                      key={skill.id}
                      onClick={() => setActive({ module, skill })}
                      className="card p-4 text-left transition-colors hover:border-primary/50"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-ink">{skill.title}</span>
                        <Chip tone="neutral">{skill.duration_minutes} min</Chip>
                      </div>
                      <p className="mt-2 text-[13px] leading-relaxed text-muted">{skill.when_to_use}</p>
                    </button>
                  ))}
                </div>
              </section>
            ))}
          </div>

          {history.length > 0 && (
            <Card className="mt-10 p-6">
              <span className="eyebrow">Your practice</span>
              <ul className="mt-3 divide-y divide-line">
                {history.slice(0, 10).map(p => (
                  <li key={p.id} className="flex items-center justify-between py-2 text-[14px]">
                    <span className="text-ink">{titleOf(p.skill_id)}</span>
                    <span className="flex items-center gap-3 text-[12px] text-muted">
                      {p.rating ? <Chip tone="primary">helped {p.rating}/5</Chip> : null}
                      {p.completed_at && new Date(p.completed_at).toLocaleDateString()}
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      )}
    </Shell>
  );
}
