"use client";

import { useState } from "react";
import Link from "next/link";
import type { Dataset, Page, Recipe, Run, Quality, Version } from "@/lib/api";
import { saveExport } from "@/lib/api";
import { useResource, useWorkspace } from "./context";
import {
  Button,
  Code,
  ErrorNotice,
  Loading,
  PageHeader,
  useAction,
} from "./ui";

type Weights = Record<string, number>;
type Proposal = {
  id: string;
  status: string;
  proposal: {
    topic_weights?: Weights;
    language_weights?: Weights;
    difficulty_weights?: Weights;
    practice_counts?: Weights;
    practice_strategy?: string;
    suggested_sample_count: number;
    policy: { maximum_internal_budget_usd: number };
  };
};
type Report = {
  practice_counts?: Weights;
  verified: number;
  repairs: number;
  topics: Weights;
  languages: Weights;
  difficulty: Weights;
};
type Result = Omit<Run, "quality"> & {
  quality?: Quality & { curriculum?: Report };
};
const defaults: Weights = {
  addition: 1,
  multiplication: 1,
  algebra: 1,
  geometry: 1,
  motion: 1,
  inventory: 1,
};
function positive(weights: Weights) {
  return Object.fromEntries(
    Object.entries(weights).filter(([, weight]) => weight > 0),
  );
}
function PracticeCounts({ counts, title }: { counts: Weights; title: string }) {
  return (
    <section aria-label={title}>
      <h3>{title}</h3>
      {Object.entries(counts)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([group, n]) => (
          <div className="gen-result" key={group}>
            <span>{group.split("/").join(" · ")}</span>
            <meter
              aria-label={group + " samples"}
              min={0}
              max={Object.values(counts).reduce((a, b) => a + b, 0)}
              value={n}
            />
            <span>{n}</span>
          </div>
        ))}
    </section>
  );
}

function Mix({
  title,
  weights,
  change,
  locked = false,
}: {
  title: string;
  weights: Weights;
  change: (weights: Weights) => void;
  locked?: boolean;
}) {
  const total = Object.values(weights).reduce((a, b) => a + b, 0);
  return (
    <fieldset className="gen-mix" disabled={locked}>
      <legend>{title}</legend>
      {Object.entries(weights).map(([name, weight]) => (
        <label key={name}>
          <span>{name}</span>
          <meter
            aria-label={name + " share"}
            min={0}
            max={total || 1}
            value={weight}
          />
          <input
            type="number"
            min={0}
            max={10000}
            required
            aria-label={name + " weight"}
            value={weight}
            onChange={(e) =>
              change({ ...weights, [name]: Number(e.target.value) })
            }
          />
        </label>
      ))}
    </fieldset>
  );
}
function TrainingExport({ version }: { version: Version }) {
  const { call, organization } = useWorkspace();
  const action = useAction();
  const [teacher, setTeacher] = useState(false);
  const [parallel, setParallel] = useState(false);
  const hash = version.manifest.data_artifact.sha256;
  if (!/^[a-zA-Z0-9_-]+$/.test(version.id) || !/^[a-f0-9]{64}$/.test(hash))
    return <p role="alert">Missing a valid version ID or export checksum.</p>;
  const command = [
    "uv run python scripts/distill.py",
    teacher ? "plan teacher-plan --grant grant.json" : "baseline student-data",
    "--source " + version.id + ".jsonl",
    "--sha256 " + hash,
    ...(parallel ? ["--parallel-languages"] : []),
  ].join(" ");

  return (
    <details>
      <summary>Prepare student training data</summary>
      <div className="gen-controls">
        <p>
          Download the verified source and run the command from the repository
          root. Validation and test questions stay out of teacher requests.
        </p>
        <label className="field">
          Training method
          <select
            value={teacher ? "teacher" : "baseline"}
            onChange={(event) => setTeacher(event.target.value === "teacher")}
          >
            <option value="baseline">Verified equations · no model</option>
            <option value="teacher">Teacher distillation · offline plan</option>
          </select>
        </label>
        <label>
          <input
            type="checkbox"
            checked={parallel}
            onChange={(event) => setParallel(event.target.checked)}
          />{" "}
          Add English, Hindi and Hinglish versions of each training problem
        </label>
        {teacher && (
          <small>
            Configure grant.json for an approved OpenAI-compatible server or a
            saved batch. Planning makes no model calls. See the distillation
            guide in docs/runbooks before approving a run.
          </small>
        )}
        <Button
          type="button"
          variant="secondary"
          busy={action.busy}
          onClick={() =>
            action.perform(() => saveExport(call, version.id, organization.id))
          }
        >
          Download verified source
        </Button>
        <ErrorNotice error={action.error} />
        <Code value={command} />
      </div>
    </details>
  );
}

function Outcome({ id }: { id: string }) {
  const run = useResource<Result>(
    "/runs/" + id,
    (value) =>
      !["FAILED", "SUCCEEDED", "CANCELLED"].includes(value?.status ?? ""),
  );
  if (run.error) return <ErrorNotice error={run.error} />;
  if (!run.data) return <Loading />;
  const data = run.data,
    report = data.quality?.curriculum;
  return (
    <section className="panel panel-body" aria-label="Run results">
      <h2>
        <Link href={"/runs/" + id}>Run details</Link>
      </h2>
      <p role="status">
        {data.status} · {data.processed} / {data.sample_count} processed
      </p>
      {data.error && <p role="alert">{data.error}</p>}
      {report && (
        <>
          <h3>
            {report.verified} verified · {report.repairs} repaired
          </h3>
          <p>
            {data.quality?.invalid} invalid · {data.quality?.duplicates} exact
            duplicates
          </p>
          {report.practice_counts && (
            <PracticeCounts
              counts={report.practice_counts}
              title="Published practice"
            />
          )}
          {(
            [
              ["Topics", report.topics],
              ["Languages", report.languages],
              ["Difficulty", report.difficulty],
            ] as const
          ).map(([title, values]) => (
            <div key={title}>
              <h3>{title}</h3>
              {Object.entries(values).map(([name, n]) => (
                <div className="gen-result" key={name}>
                  <span>{name}</span>
                  <meter
                    aria-label={name + " samples"}
                    value={n}
                    max={data.sample_count}
                  />
                  <span>{n}</span>
                </div>
              ))}
            </div>
          ))}
        </>
      )}
      {data.version && report && <TrainingExport version={data.version} />}
      {data.version && (
        <Link className="text-link" href={"/datasets/" + data.dataset_id}>
          Inspect dataset and export
        </Link>
      )}
    </section>
  );
}
export function Generation() {
  const { call, organization } = useWorkspace();
  const action = useAction();
  const datasets = useResource<Page<Dataset>>("/datasets?limit=100");
  const feedback = useResource<Page<Proposal>>("/feedback");
  const [dataset, setDataset] = useState("");
  const [selected, setSelected] = useState("");
  const [topics, setTopics] = useState(defaults);
  const [languages, setLanguages] = useState<Weights>({
    en: 6,
    hi: 2,
    hinglish: 2,
  });
  const [difficulty, setDifficulty] = useState<Weights>({
    foundation: 2,
    intermediate: 3,
    advanced: 2,
    expert: 1,
  });
  const [count, setCount] = useState(100);
  const [varied, setVaried] = useState(false);
  const [seed, setSeed] = useState(42);
  const [run, setRun] = useState("");
  const [saved, setSaved] = useState<{
    key: string;
    revision: string;
    cost: number;
    requestKey: string;
  } | null>(null);
  const targets =
    datasets.data?.items.filter(
      (x) =>
        !x.archived &&
        x.modality === "text" &&
        x.protection !== "holdout" &&
        x.policy.allowed_training_use === true,
    ) ?? [];
  const target = targets.find((x) => x.id === dataset);
  const options =
    feedback.data?.items.filter(
      (x) =>
        x.status === "APPROVED" &&
        x.proposal.suggested_sample_count > 0 &&
        Object.keys(x.proposal.topic_weights ?? {}).length > 0,
    ) ?? [];
  const proposal = options.find((x) => x.id === selected)?.proposal;
  const practice = proposal?.practice_counts;
  const config = {
    engine: "verified.text@1",
    count,
    seed,
    curriculum: {
      ...(practice || varied ? { wording: "varied" } : {}),
      topics: positive(proposal?.topic_weights ?? topics),
      languages: positive(proposal?.language_weights ?? languages),
      difficulty: positive(proposal?.difficulty_weights ?? difficulty),
    },
    feedback_id: selected || undefined,
  };
  const key = JSON.stringify([dataset, config]);
  const allowed =
    organization.scopes.includes("datasets:write") &&
    organization.scopes.includes("runs:execute");
  const valid =
    target &&
    allowed &&
    (!selected || proposal) &&
    [
      config.curriculum.topics,
      config.curriculum.languages,
      config.curriculum.difficulty,
    ].every((x) => Object.keys(x).length);
  const cap = proposal?.policy.maximum_internal_budget_usd ?? 10;
  async function prepare() {
    if (!target || !valid) return;
    setSaved(null);
    const recipe = await call<Recipe>("/recipes", {
      method: "POST",
      body: {
        project_id: target.project_id,
        definition: {
          name: "Verified · " + target.name.slice(0, 120),
          schema_version: "1.0",
          nodes: [
            { id: "source", type: "generate", config },
            {
              id: "validate",
              type: "validate",
              config: { minimum_samples: count },
            },
            { id: "publish", type: "publish", config: {} },
          ],
          edges: [
            { from: "source", to: "validate" },
            { from: "validate", to: "publish" },
          ],
          budget: { currency: "USD", maximum: cap },
        },
      },
    });
    if (!recipe.revision) throw new Error("No recipe revision returned.");
    const estimate = await call<{ internal_estimate_usd: number }>(
      "/recipes/" + recipe.id + "/estimate",
      { method: "POST" },
    );
    setSaved({
      key,
      revision: recipe.revision.id,
      cost: estimate.internal_estimate_usd,
      requestKey: crypto.randomUUID(),
    });
  }
  return (
    <>
      <PageHeader
        eyebrow="BUILD / CURRICULUM"
        title="Verified generation"
        description="Balance practice problems by skill, language and operand range. Every answer is checked before publication."
      />
      <ErrorNotice error={action.error || datasets.error || feedback.error} />
      {datasets.isLoading ? (
        <Loading />
      ) : !targets.length ? (
        <p className="notice">
          Choose an active text dataset with training permission.{" "}
          <Link href="/datasets">Open datasets</Link>
        </p>
      ) : (
        <div className="gen-layout">
          <form
            className="panel panel-body"
            onSubmit={(event) => {
              event.preventDefault();
              void action.perform(prepare);
            }}
          >
            <fieldset
              disabled={action.busy || !allowed}
              className="gen-controls"
            >
              <label className="field">
                Training dataset
                <select
                  aria-label="Training dataset"
                  required
                  value={dataset}
                  onChange={(e) => setDataset(e.target.value)}
                >
                  <option value="">Choose dataset</option>
                  {targets.map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Curriculum
                <select
                  aria-label="Curriculum"
                  value={selected}
                  onChange={(e) => {
                    setSelected(e.target.value);
                    const item = options.find((x) => x.id === e.target.value);
                    if (item) setCount(item.proposal.suggested_sample_count);
                  }}
                >
                  <option value="">Custom weights</option>
                  {options.map((x) => (
                    <option key={x.id} value={x.id}>
                      Approved ·{" "}
                      {Object.keys(x.proposal.topic_weights ?? {}).join(", ")} ·{" "}
                      {x.id.slice(-6)}
                    </option>
                  ))}
                </select>
              </label>
              <div className="field-row">
                <label className="field">
                  Sample count
                  <input
                    aria-label="Sample count"
                    type="number"
                    min={1}
                    max={proposal?.suggested_sample_count ?? 10000}
                    required
                    readOnly={!!practice}
                    value={count}
                    onChange={(e) => setCount(Number(e.target.value))}
                  />
                </label>
                <label className="field">
                  Seed
                  <input
                    aria-label="Seed"
                    type="number"
                    min={0}
                    max={2147483647}
                    required
                    value={seed}
                    onChange={(e) => setSeed(Number(e.target.value))}
                  />
                </label>
              </div>
              {practice ? (
                <>
                  <small>
                    The reviewed {proposal?.practice_strategy} allocation is
                    fixed. Changing the seed generates different problems within
                    those groups.
                  </small>
                  <PracticeCounts counts={practice} title="Approved practice" />
                </>
              ) : (
                <>
                  {" "}
                  <label>
                    <input
                      type="checkbox"
                      checked={varied}
                      onChange={(e) => setVaried(e.target.checked)}
                    />{" "}
                    Include more word problems and alternate phrasing
                  </label>
                  <small>
                    Weights are relative. Set a weight to zero to exclude it.
                    Keep at least one positive weight per group.
                  </small>
                  <Mix
                    title="Skills"
                    weights={proposal?.topic_weights ?? topics}
                    change={setTopics}
                    locked={!!selected}
                  />
                  <Mix
                    title="Languages"
                    weights={languages}
                    change={setLanguages}
                  />
                  <Mix
                    title="Difficulty by operand size"
                    weights={difficulty}
                    change={setDifficulty}
                  />
                </>
              )}
            </fieldset>
            {!allowed && (
              <p>
                Writing datasets and executing runs require additional
                permissions.
              </p>
            )}
            <Button
              type="submit"
              variant="secondary"
              disabled={!valid}
              busy={action.busy}
            >
              Save and estimate
            </Button>
            {saved?.key === key && (
              <div>
                <p>
                  Internal estimate ${saved.cost.toFixed(4)} · external cost $0
                </p>
                {saved.cost > cap ? (
                  <p role="alert">
                    Reduce the sample count to stay within the budget.
                  </p>
                ) : (
                  <Button
                    type="button"
                    busy={action.busy}
                    disabled={!valid}
                    onClick={() =>
                      action.perform(async () => {
                        const result = await call<Run>("/runs", {
                          method: "POST",
                          key: saved.requestKey,
                          body: {
                            dataset_id: dataset,
                            recipe_revision_id: saved.revision,
                            max_budget_usd: saved.cost,
                          },
                        });
                        setRun(result.id);
                        setSaved(null);
                      })
                    }
                  >
                    Generate verified samples
                  </Button>
                )}
              </div>
            )}
          </form>
          <aside>
            {run ? (
              <Outcome id={run} />
            ) : (
              <section className="panel panel-body">
                <h2>Verification</h2>
                <p>
                  Answers must satisfy the original integer equation. Inventory
                  tasks also replay stock changes in SQLite.
                </p>
                <p>Coverage and repairs appear here when the run finishes.</p>
                <Link className="text-link" href="/evaluations">
                  Review evaluation feedback
                </Link>
              </section>
            )}
          </aside>
        </div>
      )}
    </>
  );
}
