import { hero } from "@/content/hero";

const fileName = hero.file.split("/").pop();
const cited = hero.citations[1];
// The cited lines with one line of context on each side.
const lines = hero.lines.filter((line) => line.n >= cited.start - 1 && line.n <= cited.end + 1);

/** Shows the answer text with each [n] as the file and lines it cites. */
function Answer() {
  return (
    <p className="leading-7">
      {hero.answer.split(/(\[\d+\])/).filter(Boolean).map((piece, i) => {
        const match = piece.match(/^\[(\d+)\]$/);
        if (!match) return <span key={i}>{piece}</span>;
        const c = hero.citations[Number(match[1])];
        return (
          <span key={i} className="mx-0.5 rounded border border-edge bg-marker/60 px-1.5 py-0.5 align-baseline font-mono text-xs">
            {fileName}:{c.start}-{c.end}
          </span>
        );
      })}
    </p>
  );
}

/**
 * The right half of the auth pages on wide screens: a real answer from the evaluation run and
 * the code it cites, highlighted the way the app highlights cited lines. Static, no motion.
 */
export function AuthPreview() {
  return (
    <aside
      aria-label="An example answer"
      className="bg-grid hidden min-w-0 items-center justify-center border-l border-rule px-10 py-10 lg:flex"
    >
      <div className="flex w-full max-w-xl flex-col gap-5">
        <p className="max-w-[26ch] text-2xl font-semibold leading-tight tracking-tight">
          Every answer points to the lines it came from.
        </p>

        <figure className="flex flex-col overflow-hidden rounded-xl border border-rule bg-surface">
          <div className="flex flex-col gap-2 p-5">
            <p className="font-semibold">{hero.question}</p>
            <Answer />
          </div>
          <div className="border-t border-rule px-5 py-2 font-mono text-xs">
            {hero.repo} / {hero.file}
          </div>
          <pre
            className="overflow-x-auto border-t border-rule py-2 font-mono text-xs leading-5"
            aria-label={`${hero.file}, lines ${lines[0].n} to ${lines[lines.length - 1].n}; lines ${cited.start} to ${cited.end} are cited`}
          >
            {lines.map((line) => (
              <div
                key={line.n}
                className={line.n >= cited.start && line.n <= cited.end ? "bg-marker/60 pr-4" : "pr-4"}
              >
                <span className="inline-block w-12 select-none pr-3 text-right opacity-60">{line.n}</span>
                {line.text || " "}
              </div>
            ))}
          </pre>
        </figure>

        <p className="text-sm">
          A real answer from the evaluation run, unedited. The code is requests at commit {hero.commit.slice(0, 7)}.
        </p>
      </div>
    </aside>
  );
}
