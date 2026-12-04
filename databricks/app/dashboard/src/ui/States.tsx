/** A page or panel waiting for its data, holding its place so nothing jumps. */
export function Loading({ what }: Readonly<{ what: string }>) {
  return (
    <p className="state loading" role="status">
      Loading {what}
    </p>
  );
}

/** Something that didn't load, and what to do next. */
export function Problem({ what }: Readonly<{ what: string }>) {
  return (
    <p className="run-error" role="alert">
      {what} didn't load. Check that the backend is running, then reload the
      page.
    </p>
  );
}
