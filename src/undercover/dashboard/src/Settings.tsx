import { useEffect, useState } from "react";
import {
  api,
  type AllowedModel,
  type Margins,
  type SettingChange,
  type Settings as PlatformSettings,
} from "./api";
import { label, money, when } from "./format";
import { useSignedIn } from "./signedIn";
import { ConfirmDialog } from "./ui/ConfirmDialog";
import { applyTheme, savedTheme, type Theme } from "./ui/theme";
import { PageHeader } from "./ui/PageHeader";
import { Loading } from "./ui/States";

const measures: [keyof Margins, string, string][] = [
  ["accuracy", "Accuracy", "a difference, such as 0.1 for 10 points"],
  ["grade", "Grade", "a difference on the grade from 0 to 3"],
  ["cost_per_claim", "Cost per claim", "a fraction, such as 0.15 for 15%"],
  ["seconds_per_claim", "Time per claim", "a fraction, such as 0.25 for 25%"],
];

const settingNames: Record<string, string> = {
  approval_limit: "Approval limit",
  objectives: "Business objectives",
  noise: "Noise",
  tolerance: "Tolerance",
  round_spending_limit: "Spending limit for each round",
  round_concurrency: "Claim agents at once in the improver's evaluations",
};

function NumberField({
  name,
  value,
  step,
  disabled,
  onChange,
}: Readonly<{
  name: string;
  value: number;
  step: string;
  disabled: boolean;
  onChange: (value: number) => void;
}>) {
  return (
    <label className="field">
      <span>{name}</span>
      <input
        type="number"
        step={step}
        min={0}
        value={value}
        disabled={disabled}
        onChange={(event) => {
          onChange(Number(event.target.value));
        }}
      />
    </label>
  );
}

function MarginSection({
  kind,
  margins,
  disabled,
  onChange,
}: Readonly<{
  kind: "noise" | "tolerance";
  margins: Margins;
  disabled: boolean;
  onChange: (margins: Margins) => void;
}>) {
  return (
    <section className="panel" aria-labelledby={kind}>
      <h2 id={kind}>{settingNames[kind]}</h2>
      <p className="note">
        {kind === "noise"
          ? "How far a measure must improve before it counts."
          : "How far a measure may get worse in a version that improves another."}{" "}
        {measures.map(([, name, unit]) => `${name}: ${unit}`).join(". ")}.
      </p>
      <div className="fields">
        {measures.map(([key, name]) => (
          <NumberField
            key={key}
            name={name}
            value={margins[key]}
            step="0.01"
            disabled={disabled}
            onChange={(value) => {
              onChange({ ...margins, [key]: value });
            }}
          />
        ))}
      </div>
    </section>
  );
}

/** The platform's settings, a draft of them, the changes and the models allowed. */
function useSettingsPage() {
  const [saved, setSaved] = useState<PlatformSettings | null>(null);
  const [draft, setDraft] = useState<PlatformSettings | null>(null);
  const [changes, setChanges] = useState<SettingChange[]>([]);
  const [models, setModels] = useState<AllowedModel[]>([]);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    // A reply that comes after this load was cleaned up is ignored, so it can't
    // overwrite what the handler has started to type.
    let active = true;
    api.settings().then(
      (settings) => {
        if (!active) return;
        setSaved(settings);
        setDraft(settings);
      },
      () => {
        if (active)
          setProblem("The settings didn't load. Reload the page to try again.");
      },
    );
    void api.settingChanges().then((next) => {
      if (active) setChanges(next);
    });
    void api.models().then((next) => {
      if (active) setModels(next);
    });
    return () => {
      active = false;
    };
  }, []);

  return {
    saved,
    setSaved,
    draft,
    setDraft,
    changes,
    setChanges,
    models,
    problem,
    setProblem,
  };
}

export function Settings() {
  const handler = useSignedIn();
  const {
    saved,
    setSaved,
    draft,
    setDraft,
    changes,
    setChanges,
    models,
    problem,
    setProblem,
  } = useSettingsPage();
  const [confirming, setConfirming] = useState(false);
  const canChange = handler.can_approve_over_limit;

  const edited =
    saved && draft
      ? Object.keys(settingNames).filter(
          (key) =>
            JSON.stringify(saved[key as keyof PlatformSettings]) !==
            JSON.stringify(draft[key as keyof PlatformSettings]),
        )
      : [];

  const save = () => {
    if (!draft) return;
    setConfirming(false);
    void api.changeSettings(draft).then((refused) => {
      if (refused) {
        setProblem(refused);
        return;
      }
      setProblem(null);
      setSaved(draft);
      void api.settingChanges().then(setChanges);
    });
  };

  return (
    <>
      <PageHeader
        title="Settings"
        description="The platform's settings, which bind the claim agent and the improver. The improver can't change any of them."
      />
      {!canChange && (
        <p className="notice" role="note">
          You can see the settings, but only a handler who can sign off payouts
          over the limit can change them.
        </p>
      )}
      {problem && (
        <p className="run-error" role="alert">
          {problem}
        </p>
      )}
      {!draft && !problem && <Loading what="the settings" />}
      {draft && (
        <form
          className="settings"
          aria-label="Platform settings"
          onSubmit={(event) => {
            event.preventDefault();
            setConfirming(true);
          }}
        >
          <section className="panel" aria-labelledby="payouts">
            <h2 id="payouts">Payouts</h2>
            <NumberField
              name="Approval limit in US dollars"
              value={draft.approval_limit}
              step="1"
              disabled={!canChange}
              onChange={(value) => {
                setDraft({ ...draft, approval_limit: value });
              }}
            />
            <p className="note">
              A payout over this waits for a sign-off. A new limit applies to
              decisions recorded after it.
            </p>
          </section>
          <section className="panel" aria-labelledby="objectives">
            <h2 id="objectives">Business objectives</h2>
            <p className="note">
              Floors on the held-out set. A new version below either is rolled
              back.
            </p>
            <div className="fields">
              <NumberField
                name="Held-out accuracy, from 0 to 1"
                value={draft.objectives.accuracy}
                step="0.01"
                disabled={!canChange}
                onChange={(value) => {
                  setDraft({
                    ...draft,
                    objectives: { ...draft.objectives, accuracy: value },
                  });
                }}
              />
              <NumberField
                name="Judge's grade, from 0 to 3"
                value={draft.objectives.grade}
                step="0.05"
                disabled={!canChange}
                onChange={(value) => {
                  setDraft({
                    ...draft,
                    objectives: { ...draft.objectives, grade: value },
                  });
                }}
              />
            </div>
          </section>
          {(["noise", "tolerance"] as const).map((kind) => (
            <MarginSection
              key={kind}
              kind={kind}
              margins={draft[kind]}
              disabled={!canChange}
              onChange={(margins) => {
                setDraft({ ...draft, [kind]: margins });
              }}
            />
          ))}
          <section className="panel" aria-labelledby="improver-settings">
            <h2 id="improver-settings">The improver's rounds</h2>
            <div className="fields">
              <NumberField
                name="Spending limit for each round in US dollars"
                value={draft.round_spending_limit}
                step="0.05"
                disabled={!canChange}
                onChange={(value) => {
                  setDraft({ ...draft, round_spending_limit: value });
                }}
              />
              <NumberField
                name="Claim agents at once, 1 to 25"
                value={draft.round_concurrency}
                step="1"
                disabled={!canChange}
                onChange={(value) => {
                  setDraft({ ...draft, round_concurrency: value });
                }}
              />
            </div>
          </section>
          {canChange && (
            <div className="actions">
              <button
                type="button"
                disabled={edited.length === 0}
                onClick={() => {
                  setDraft(saved);
                }}
              >
                Undo changes
              </button>
              <button
                type="submit"
                className="primary"
                disabled={edited.length === 0}
              >
                Save settings
              </button>
            </div>
          )}
        </form>
      )}
      {confirming && (
        <ConfirmDialog
          title="Change the settings?"
          confirm="Save settings"
          onConfirm={save}
          onCancel={() => {
            setConfirming(false);
          }}
        >
          <p>
            This changes {edited.map((key) => settingNames[key]).join(", ")} for
            the whole platform, and records you as making the change.
          </p>
        </ConfirmDialog>
      )}
      <ModelsAllowed models={models} />
      <Changes changes={changes} />
      <Appearance />
    </>
  );
}

function ModelsAllowed({ models }: Readonly<{ models: AllowedModel[] }>) {
  return (
    <section className="panel table-wrap" aria-labelledby="models">
      <h2 id="models">Models allowed</h2>
      <p className="note">
        The models the claim agent may use. They're set in{" "}
        <span className="mono">data/models.json</span> and can't be changed
        here.
      </p>
      <table aria-label="Models allowed">
        <thead>
          <tr>
            <th>Model</th>
            <th>Reasoning efforts</th>
            <th className="amount">Input, per million tokens</th>
            <th className="amount">Output, per million tokens</th>
          </tr>
        </thead>
        <tbody>
          {models.map((m) => (
            <tr key={m.model}>
              <td className="mono">{m.model}</td>
              <td>{m.reasoning_efforts.map(label).join(", ")}</td>
              <td className="amount">{money(m.input_price)}</td>
              <td className="amount">{money(m.output_price)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Changes({ changes }: Readonly<{ changes: SettingChange[] }>) {
  return (
    <section className="panel table-wrap" aria-labelledby="changes">
      <h2 id="changes">Changes</h2>
      {changes.length === 0 ? (
        <p className="note">No setting has been changed since seeding.</p>
      ) : (
        <table aria-label="Setting changes">
          <thead>
            <tr>
              <th>Setting</th>
              <th>New value</th>
              <th>Changed by</th>
              <th>When</th>
            </tr>
          </thead>
          <tbody>
            {changes.map((change) => (
              <tr key={`${change.setting}-${change.at}`}>
                <td>{settingNames[change.setting] ?? change.setting}</td>
                <td className="mono">{change.value}</td>
                <td>{change.handler_name}</td>
                <td>{when(change.at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Appearance() {
  const [theme, setTheme] = useState<Theme>(savedTheme);
  return (
    <section className="panel" aria-labelledby="appearance">
      <h2 id="appearance">Appearance</h2>
      <p className="note">This browser remembers it.</p>
      <div className="choices" role="radiogroup" aria-labelledby="appearance">
        {(
          [
            ["light", "Light"],
            ["dark", "Dark"],
            ["system", "Same as the computer"],
          ] as const
        ).map(([value, name]) => (
          <label key={value}>
            <input
              type="radio"
              name="theme"
              checked={theme === value}
              onChange={() => {
                setTheme(value);
                applyTheme(value);
              }}
            />{" "}
            {name}
          </label>
        ))}
      </div>
    </section>
  );
}
