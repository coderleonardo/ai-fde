import { vi } from "vitest";

type Listener = (
  event: string,
  session: { access_token: string } | null,
) => void;

/** A stand-in for Supabase Auth in the unit tests: signed in until told otherwise. */
export const fakeAuth = {
  session: { access_token: "test-token" } as { access_token: string } | null,
  expiresAt: Date.now() / 1000 + 3600,
  getSession: vi.fn(() =>
    Promise.resolve({
      data: {
        session: fakeAuth.session && {
          ...fakeAuth.session,
          expires_at: fakeAuth.expiresAt,
        },
      },
    }),
  ),
  refreshSession: vi.fn(() => {
    fakeAuth.expiresAt = Date.now() / 1000 + 3600;
    return Promise.resolve({ error: null });
  }),
  signInError: null as { status: number } | null,
  listeners: [] as Listener[],
  signInWithPassword: vi.fn(() => {
    if (fakeAuth.signInError)
      return Promise.resolve({ error: fakeAuth.signInError });
    fakeAuth.tell({ access_token: "test-token" });
    return Promise.resolve({ error: null });
  }),
  signOut: vi.fn(() => {
    fakeAuth.tell(null);
    return Promise.resolve({ error: null });
  }),
  onAuthStateChange: vi.fn((listener: Listener) => {
    fakeAuth.listeners.push(listener);
    listener("INITIAL_SESSION", fakeAuth.session);
    return {
      data: {
        subscription: {
          unsubscribe: () => {
            fakeAuth.listeners = fakeAuth.listeners.filter(
              (l) => l !== listener,
            );
          },
        },
      },
    };
  }),
  tell(session: { access_token: string } | null) {
    fakeAuth.session = session;
    for (const listener of fakeAuth.listeners) listener("CHANGE", session);
  },
  reset() {
    fakeAuth.signInError = null;
    fakeAuth.expiresAt = Date.now() / 1000 + 3600;
    fakeAuth.tell({ access_token: "test-token" });
  },
};
