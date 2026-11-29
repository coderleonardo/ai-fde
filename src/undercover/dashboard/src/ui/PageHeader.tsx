import type { ReactNode } from "react";

/** Every page's header: what the page is, and what it's for. */
export function PageHeader({
  title,
  description,
  children,
}: Readonly<{
  title: ReactNode;
  description: ReactNode;
  children?: ReactNode;
}>) {
  return (
    <header className="page-header">
      <div className="page-title">
        <h1>{title}</h1>
        {children}
      </div>
      <p className="note">{description}</p>
    </header>
  );
}
