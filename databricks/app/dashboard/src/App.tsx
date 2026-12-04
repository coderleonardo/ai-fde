import { useEffect, useState } from "react";
import { api, type Handler } from "./api";
import { ClaimPage } from "./ClaimPage";
import { EvaluationPage } from "./EvaluationPage";
import { Improvement } from "./Improvement";
import { Configuration } from "./Configuration";
import { Copilot } from "./Copilot";
import { Queue } from "./Queue";
import { Scoreboard } from "./Scoreboard";
import { Settings } from "./Settings";
import { SignedInContext } from "./signedIn";
import { Loading } from "./ui/States";

function useHash(): string {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const update = () => {
      setHash(window.location.hash);
    };
    window.addEventListener("hashchange", update);
    return () => {
      window.removeEventListener("hashchange", update);
    };
  }, []);
  return hash;
}

function Page({ hash }: Readonly<{ hash: string }>) {
  const claim = /^#\/claims\/([\w-]+)$/.exec(hash);
  if (claim?.[1]) return <ClaimPage key={claim[1]} claimId={claim[1]} />;
  const evaluation = /^#\/scoreboard\/([\w-]+)$/.exec(hash);
  if (evaluation?.[1])
    return <EvaluationPage key={evaluation[1]} runId={evaluation[1]} />;
  if (hash === "#/scoreboard") return <Scoreboard />;
  if (hash === "#/improvement") return <Improvement />;
  if (hash === "#/configuration") return <Configuration />;
  if (hash === "#/settings") return <Settings />;
  return <Queue />;
}

/** The handler Databricks signed in, null while asking, or "not-a-handler" when
 * their workspace account isn't one of ours. */
function useSignedInHandler(): Handler | null | "not-a-handler" {
  const [handler, setHandler] = useState<Handler | null | "not-a-handler">(
    null,
  );
  useEffect(() => {
    api.me().then(setHandler, () => {
      setHandler("not-a-handler");
    });
  }, []);
  return handler;
}

export function App() {
  const handler = useSignedInHandler();
  if (handler === "not-a-handler")
    return (
      <main className="shell">
        <p role="alert">
          Your Databricks account isn&apos;t one of our handlers. Ask an admin
          to add your email to UNDERCOVER_HANDLER_EMAILS.
        </p>
      </main>
    );
  if (handler === null) return <Loading what="UnderCover" />;
  return (
    <SignedInContext.Provider value={handler}>
      <Dashboard handler={handler} />
    </SignedInContext.Provider>
  );
}

function Dashboard({ handler }: Readonly<{ handler: Handler }>) {
  const hash = useHash();
  return (
    <>
      <header className="masthead">
        <a className="brand" href="#/">
          UnderCover <span className="tagline">Claims, handled.</span>
        </a>
        <nav aria-label="Main">
          <a
            href="#/"
            aria-current={
              hash.startsWith("#/claims") || hash === "#/" || hash === ""
                ? "page"
                : undefined
            }
          >
            Queue
          </a>
          <a
            href="#/scoreboard"
            aria-current={hash.startsWith("#/scoreboard") ? "page" : undefined}
          >
            Scoreboard
          </a>
          <a
            href="#/improvement"
            aria-current={hash === "#/improvement" ? "page" : undefined}
          >
            Improvement
          </a>
          <a
            href="#/configuration"
            aria-current={hash === "#/configuration" ? "page" : undefined}
          >
            Configuration
          </a>
          <a
            href="#/settings"
            aria-current={hash === "#/settings" ? "page" : undefined}
          >
            Settings
          </a>
        </nav>
        <div className="who" aria-label="Signed in">
          <span>
            {handler.name} <span className="note">{handler.role}</span>
          </span>
        </div>
      </header>
      <div className="shell">
        <main>
          <Page hash={hash} />
        </main>
        <Copilot />
      </div>
    </>
  );
}
