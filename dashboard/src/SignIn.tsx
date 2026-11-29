import { useState } from "react";
import { auth } from "./auth";

export function SignIn() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  return (
    <main className="sign-in">
      <section className="panel" aria-labelledby="sign-in">
        <p className="brand">
          UnderCover <span className="tagline">Claims, handled.</span>
        </p>
        <h1 id="sign-in">Sign in</h1>
        <p className="note">
          For UnderCover's claims handlers. Use your work email address.
        </p>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            setBusy(true);
            setProblem(null);
            void auth.signIn(email, password).then((why) => {
              setProblem(why);
              setBusy(false);
            });
          }}
        >
          <label>
            Email address
            <input
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(event) => {
                setEmail(event.target.value);
              }}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);
              }}
            />
          </label>
          {problem && (
            <p className="run-error" role="alert">
              {problem}
            </p>
          )}
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Signing in" : "Sign in"}
          </button>
        </form>
      </section>
    </main>
  );
}
