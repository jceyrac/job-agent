type Kind = "neutral" | "active" | "applied" | "offer" | "rejected";

function kindFor(status: string | null): Kind {
  switch (status) {
    case "ready":
    case "interviewing":
      return "active";
    case "applied":
      return "applied";
    case "offer":
      return "offer";
    case "rejected":
      return "rejected";
    default:
      return "neutral";
  }
}

export function StatusPill({ status }: { status: string | null }) {
  const kind = kindFor(status);
  const label = status ?? "new";
  return <span className={`status-pill status-pill--${kind}`}>{label}</span>;
}
