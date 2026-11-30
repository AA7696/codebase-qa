import { ComponentDemo } from "@/components/component-demo";
import { ThemeToggle } from "@/components/theme-toggle";

const swatches = [
  { name: "Paper", token: "bg-paper" },
  { name: "Ink", token: "bg-ink" },
  { name: "Rule", token: "bg-rule" },
  { name: "Edge", token: "bg-edge" },
  { name: "Link", token: "bg-link" },
  { name: "Marker", token: "bg-marker" },
];

const sample = [
  "def mount(self, prefix, adapter):",
  '    """Registers a connection adapter to a prefix."""',
  "    self.adapters[prefix] = adapter",
];

/** F1 base page: theme, fonts and components. The landing page replaces it in F2. */
export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-12 px-4 py-10">
      <header className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-4xl font-bold tracking-tight">Codebase Q&amp;A</h1>
          <p className="mt-2 max-w-[65ch]">
            Base page for checking the theme, the fonts and the components in light and dark mode.
          </p>
        </div>
        <ThemeToggle />
      </header>

      <section className="flex flex-col gap-3">
        <h2 className="text-2xl font-semibold">Colours</h2>
        <ul className="flex flex-wrap gap-4">
          {swatches.map((s) => (
            <li key={s.name} className="flex flex-col items-center gap-1 text-sm">
              <span className={`size-14 rounded-md border border-rule ${s.token}`} />
              {s.name}
            </li>
          ))}
        </ul>
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="text-2xl font-semibold">Type</h2>
        <p className="max-w-[65ch]">
          Bricolage Grotesque for headings and interface text. JetBrains Mono for code, line numbers and citation
          chips. A <a className="text-link underline underline-offset-2" href="#">link</a> and a citation chip{" "}
          <span className="rounded border border-rule px-1.5 py-0.5 font-mono text-sm">sessions.py:500-502</span>.
        </p>
        <pre className="overflow-x-auto rounded-md border border-rule font-mono text-sm leading-6">
          {sample.map((line, i) => (
            <div key={i} className={i === 2 ? "bg-marker/60" : undefined}>
              <span className="inline-block w-12 select-none pr-3 text-right opacity-60">{500 + i}</span>
              {line}
            </div>
          ))}
        </pre>
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="text-2xl font-semibold">Components</h2>
        <ComponentDemo />
      </section>
    </main>
  );
}
