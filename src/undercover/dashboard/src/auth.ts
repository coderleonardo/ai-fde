import { createClient } from "@supabase/supabase-js";

// The dashboard's one Supabase client: signing handlers in and out.
const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL,
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY,
);

// The latest access token, kept current as Supabase signs in, out and refreshes it.
let accessToken: string | null = null;
supabase.auth.onAuthStateChange((_event, session) => {
  accessToken = session?.access_token ?? null;
});

// A sign-in lasts an hour; one sent to the Copilot should outlast its turn.
const FRESH_FOR_SECONDS = 20 * 60;

export const auth = {
  /** The signed-in handler's access token, or null when nobody is signed in. */
  token(): string | null {
    return accessToken;
  },

  /** Renew the sign-in when it has less than 20 minutes left. */
  async freshToken(): Promise<void> {
    const { data } = await supabase.auth.getSession();
    const expiresAt = data.session?.expires_at ?? 0;
    if (expiresAt - Date.now() / 1000 < FRESH_FOR_SECONDS)
      await supabase.auth.refreshSession();
  },

  /** Sign in with an email and password: null once signed in, or why not. */
  async signIn(email: string, password: string): Promise<string | null> {
    const { error } = await supabase.auth.signInWithPassword({
      email,
      password,
    });
    if (!error) return null;
    return error.status === 400
      ? "That email and password don't match. Check them and try again."
      : "Can't reach the sign-in service. Try again in a moment.";
  },

  async signOut(): Promise<void> {
    await supabase.auth.signOut();
  },

  /** Hear whether someone is signed in, now and on every change; returns a stop. */
  onChange(listener: (signedIn: boolean) => void): () => void {
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      listener(session !== null);
    });
    return () => {
      data.subscription.unsubscribe();
    };
  },
};
