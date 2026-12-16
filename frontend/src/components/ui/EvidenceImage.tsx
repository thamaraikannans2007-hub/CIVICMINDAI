import { useEffect, useRef, useState } from "react";
import { ImageOff } from "lucide-react";
import { cn } from "../../lib/utils";

/**
 * Renders complaint evidence held in a private Supabase bucket.
 *
 * `src` is a temporary signed URL. When it no longer loads (the link expired, or
 * the object was moved) the component asks the page for a freshly signed URL
 * exactly once, then falls back to a placeholder instead of a broken image.
 */
export function EvidenceImage({
  src,
  alt,
  className,
  style,
  onExpired,
  placeholderClassName,
}: {
  src: string | null;
  alt: string;
  className?: string;
  style?: React.CSSProperties;
  onExpired?: () => void;
  placeholderClassName?: string;
}) {
  const [failed, setFailed] = useState(false);
  const refreshRequested = useRef(false);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  if (!src || failed) {
    return (
      <div
        className={cn(
          "flex h-full w-full flex-col items-center justify-center gap-1 bg-ink-100 text-ink-400",
          className,
          placeholderClassName,
        )}
        style={style}
        title={src ? "This photograph could not be loaded." : "No photograph available."}
      >
        <ImageOff className="h-5 w-5" />
        <span className="text-[10px] font-semibold uppercase tracking-wide">
          {src ? "Photo unavailable" : "No photo"}
        </span>
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={alt}
      className={className}
      style={style}
      loading="lazy"
      onError={() => {
        // One refetch per mounted image: a signed URL lives for an hour, so a
        // failure usually means it expired while the page stayed open.
        if (!refreshRequested.current && onExpired) {
          refreshRequested.current = true;
          onExpired();
          return;
        }
        setFailed(true);
      }}
    />
  );
}
