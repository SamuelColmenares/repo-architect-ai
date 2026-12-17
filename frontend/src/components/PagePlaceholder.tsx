/**
 * Supplies the shared visual structure for the initial application pages.
 */

import type { LucideIcon } from "lucide-react";

/** Props accepted by the page placeholder component. */
export interface PagePlaceholderProps {
  eyebrow: string;
  title: string;
  description: string;
  icon: LucideIcon;
  items: readonly string[];
}

/**
 * Displays an enterprise workspace heading and a set of planned capabilities.
 */
export function PagePlaceholder({
  eyebrow,
  title,
  description,
  icon: Icon,
  items,
}: PagePlaceholderProps): React.ReactNode {
  return (
    <section className="animate-enter-soft space-y-6">
      <div className="space-y-3">
        <span className="inline-flex rounded-md bg-brand-soft px-2.5 py-1 font-mono text-xs text-content">
          {eyebrow}
        </span>
        <div className="max-w-3xl space-y-2">
          <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h2>
          <p className="text-sm leading-6 text-content-secondary sm:text-base">{description}</p>
        </div>
      </div>

      <div className="rounded-lg border border-line bg-panel p-5 shadow-sm sm:p-6">
        <div className="flex items-center gap-3 border-b border-line pb-4">
          <div className="flex size-10 items-center justify-center rounded-md bg-panel-elevated text-brand">
            <Icon aria-hidden="true" className="size-5" />
          </div>
          <div>
            <p className="font-medium">Panel preparado</p>
            <p className="text-sm text-content-secondary">Integración disponible para la siguiente fase</p>
          </div>
        </div>
        <ul className="grid gap-3 pt-4 sm:grid-cols-2">
          {items.map((item) => (
            <li
              key={item}
              className="rounded-md border border-line bg-canvas px-4 py-3 text-sm text-content-secondary"
            >
              {item}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
