import { useEffect, useState } from "react";
import { api, type Handler } from "./api";
import { auth } from "./auth";
import { ClaimPage } from "./ClaimPage";
import { EvaluationPage } from "./EvaluationPage";
import { Improvement } from "./Improvement";
import { Configuration } from "./Configuration";
import { Copilot } from "./Copilot";
import { Queue } from "./Queue";
import { Scoreboard } from "./Scoreboard";
import { Settings } from "./Settings";
import { SignedInContext } from "./signedIn";
import { SignIn } from "./SignIn";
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

function useSignedInHandler(): Handler | null | "signed-out" {
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  const [handler, setHandler] = useState<Handler | null>(null);
  useEffect(
    () =>
      auth.onChange((now) => {
        setSignedIn(now);
        setHandler(null);
        if (now) void api.me().then(setHandler);
      }),
    [],
  );
  return signedIn === false ? "signed-out" : handler;
}

export function App() {
  const handler = useSignedInHandler();
  if (handler === "signed-out") return <SignIn />;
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
          <button
            type="button"
            onClick={() => {
              void auth.signOut();
            }}
          >
            Sign out
          </button>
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
