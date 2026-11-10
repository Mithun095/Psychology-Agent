import { Banner, Button } from './ui';

/** A failed page load: the reason, calmly, and a way to try again (warm, not crisis red). */
export function LoadError({ message, onRetry, className }: { message: string; onRetry: () => void; className?: string }) {
  return (
    <Banner tone="warm" className={className}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span>{message}</span>
        <Button size="sm" variant="outline" onClick={onRetry}>Try again</Button>
      </div>
    </Banner>
  );
}
