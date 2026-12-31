import React from 'react';

/**
 * Tiny, dependency-free renderer for the light markdown the agent emits:
 * **bold**, [text](href) links, bare URLs, and `- ` bullet lists. It builds
 * React elements directly (no dangerouslySetInnerHTML), and only renders links
 * whose scheme is on an allowlist — so the crisis flow's tel:/sms: deep links
 * are tappable while anything unexpected degrades to plain text.
 */

const SAFE_SCHEME = /^(https?:|tel:|sms:|mailto:)/i;
const INLINE = /\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)]+)\)|(https?:\/\/[^\s)]+)/g;

const linkClass =
  'font-semibold underline decoration-thread decoration-2 underline-offset-[4px] hover:decoration-primary';

function Link({ href, children, k }: { href: string; children: React.ReactNode; k: string }) {
  if (!SAFE_SCHEME.test(href.trim())) return <React.Fragment key={k}>{children}</React.Fragment>;
  return (
    // Only web links open a new tab: a helpline's tel:/sms: link must dial straight away.
    <a key={k} href={href.trim()} {...(/^https?:/i.test(href.trim()) ? { target: '_blank', rel: 'noopener noreferrer' } : {})} className={linkClass}>
      {children}
    </a>
  );
}

function renderInline(text: string, kp: string): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  INLINE.lastIndex = 0;
  while ((m = INLINE.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index));
    if (m[1] !== undefined) {
      out.push(<strong key={`${kp}-b${i}`}>{m[1]}</strong>);
    } else if (m[2] !== undefined && m[3] !== undefined) {
      out.push(<Link key={`${kp}-l${i}`} k={`${kp}-l${i}`} href={m[3]}>{m[2]}</Link>);
    } else if (m[4] !== undefined) {
      out.push(<Link key={`${kp}-u${i}`} k={`${kp}-u${i}`} href={m[4]}>{m[4]}</Link>);
    }
    last = INLINE.lastIndex;
    i++;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function RichText({ text, className }: { text: string; className?: string }) {
  const lines = (text || '').replace(/\r/g, '').split('\n');
  const blocks: React.ReactNode[] = [];
  let para: string[] = [];
  let items: string[] = [];
  let key = 0;

  const flushPara = () => {
    if (para.length) {
      blocks.push(
        <p key={`p${key}`} className="whitespace-pre-wrap">{renderInline(para.join('\n'), `p${key}`)}</p>,
      );
      key++;
      para = [];
    }
  };
  const flushList = () => {
    if (items.length) {
      const k = key++;
      blocks.push(
        <ul key={`u${k}`} className="ml-4 list-disc space-y-0.5">
          {items.map((it, idx) => <li key={idx}>{renderInline(it, `u${k}-${idx}`)}</li>)}
        </ul>,
      );
      items = [];
    }
  };

  for (const line of lines) {
    const bullet = line.match(/^\s*[-*]\s+(.*)$/);
    if (bullet) { flushPara(); items.push(bullet[1]); continue; }
    flushList();
    if (line.trim() === '') { flushPara(); continue; }
    para.push(line.replace(/^#{1,6}\s+/, ''));
  }
  flushPara();
  flushList();

  return <div className={className ?? 'space-y-2'}>{blocks}</div>;
}
