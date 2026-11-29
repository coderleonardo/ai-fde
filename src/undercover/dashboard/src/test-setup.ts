import { afterEach, vi } from "vitest";
import { fakeAuth } from "./fakeSupabase.test-utils";

vi.mock("@supabase/supabase-js", () => ({
  createClient: () => ({ auth: fakeAuth }),
}));

afterEach(() => {
  fakeAuth.reset();
});

// jsdom has no modal dialogs, so open and close them as a browser would.
HTMLDialogElement.prototype.showModal = function showModal(
  this: HTMLDialogElement,
) {
  this.open = true;
};
HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
  this.open = false;
};
