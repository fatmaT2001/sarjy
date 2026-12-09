/** A shimmering block that stands in for content while it loads. Size and shape come from `className`. */
export function Skeleton({ className = "" }: { className?: string }) {
  return <span className={`skeleton ${className}`} aria-hidden="true" />;
}
