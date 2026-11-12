import { useEffect, useState, useCallback } from 'react';
import { Shell } from '../components/Shell';
import { Card, Chip, Spinner, cx } from '../components/ui';
import { SkillExercise } from '../components/SkillExercise';
import { useRequireAuth } from '../lib/auth';
import { LoadError } from '../components/LoadError';
import * as api from '../lib/api';
import type { DbtModule, DbtSkill, SkillPractice } from '../lib/api';

// One soft tint per DBT module, in the order the modules arrive.
const MODULE_TINTS = ['bg-tint-sage', 'bg-tint-sky', 'bg-tint-peach', 'bg-tint-ochre'];

export default function SkillsPage() {
  const { user } = useRequireAuth(['user']);
  const [modules, setModules] = useState<DbtModule[]>([]);
  const [history, setHistory] = useState<SkillPractice[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [active, setActive] = useState<{ module: DbtModule; skill: DbtSkill } | null>(null);

  const load = useCallback(async () => {
    setError(''); setLoading(true);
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
          <div className="mb-8 max-w-[62ch]">
            <h1 className="display text-[clamp(2rem,4vw,3rem)]">Skills to steady yourself</h1>
            <p className="mt-3 text-[16px] leading-relaxed text-muted">
              Short, guided exercises from dialectical behaviour therapy (DBT). Pick one that fits how you feel right now.
            </p>
          </div>

          {error && <LoadError message={error} onRetry={load} className="mb-4" />}

          <div className="space-y-6">
            {modules.map((module, mi) => (
              <section key={module.id} aria-labelledby={`mod-${module.id}`}
                className={cx('rounded-hero p-4 sm:p-6', MODULE_TINTS[mi % MODULE_TINTS.length])}>
                <div className="max-w-[62ch] px-1">
                  <h2 id={`mod-${module.id}`} className="font-display text-[1.5rem] font-medium tracking-[-0.015em] text-ink">{module.title}</h2>
                  <p className="mt-1 text-[15px] leading-relaxed text-ink-2">{module.description}</p>
                </div>
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  {module.skills.map(skill => (
                    <button
                      key={skill.id}
                      type="button"
                      onClick={() => setActive({ module, skill })}
                      className="card group flex flex-col p-4 text-left transition-[box-shadow,transform] hover:-translate-y-px hover:shadow-warm-2 sm:p-5"
                    >
                      <span className="flex items-start justify-between gap-3">
                        <span className="font-display text-[1.2rem] font-medium leading-snug tracking-[-0.015em] text-ink group-hover:text-primary">{skill.title}</span>
                        <Chip tone="neutral" className="mt-0.5">{skill.duration_minutes} min</Chip>
                      </span>
                      <span className="mt-2 text-[15px] leading-relaxed text-muted">{skill.when_to_use}</span>
                    </button>
                  ))}
                </div>
              </section>
            ))}
          </div>

          {history.length > 0 && (
            <section className="mt-10">
              <h2 className="font-display text-[1.35rem] font-medium tracking-[-0.015em] text-ink">Your practice</h2>
              <Card className="mt-3">
                <ul className="divide-y divide-line">
                  {history.slice(0, 10).map(p => (
                    <li key={p.id} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-3 sm:px-5">
                      <span className="text-[15px] font-semibold text-ink">{titleOf(p.skill_id)}</span>
                      {p.rating ? <Chip tone="ok">Helped {p.rating} of 5</Chip> : null}
                      <span className="ml-auto text-[14px] text-muted">
                        {p.completed_at && new Date(p.completed_at).toLocaleDateString()}
                      </span>
                    </li>
                  ))}
                </ul>
              </Card>
            </section>
          )}
        </div>
      )}
    </Shell>
  );
}
