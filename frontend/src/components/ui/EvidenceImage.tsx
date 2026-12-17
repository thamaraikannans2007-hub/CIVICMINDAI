import { useEffect, useRef, useState } from "react";
import { ImageOff } from "lucide-react";
import { cn } from "../../lib/utils";
import { http } from "../../lib/api";

/**
 * Renders complaint evidence held in a private Supabase bucket.
 *
 * `contentSrc` fetches the private object through the authenticated API. The
 * signed URL remains as a fallback and for opening the image in a new tab.
 */
export function EvidenceImage({
  src,
  contentSrc,
  alt,
  className,
  style,
  onExpired,
  placeholderClassName,
}: {
  src: string | null;
  contentSrc?: string | null;
  alt: string;
  className?: string;
  style?: React.CSSProperties;
  onExpired?: () => void;
  placeholderClassName?: string;
}) {
  const [failed, setFailed] = useState(false);
  const [contentFailed, setContentFailed] = useState(false);
  const [contentLoading, setContentLoading] = useState(Boolean(contentSrc));
  const [blobSrc, setBlobSrc] = useState<string | null>(null);
  const refreshRequested = useRef(false);

  useEffect(() => {
    setFailed(false);
    setContentFailed(false);
    refreshRequested.current = false;
  }, [src, contentSrc]);

  useEffect(() => {
    if (!contentSrc) {
      setBlobSrc(null);
      setContentLoading(false);
      setContentFailed(false);
      return;
    }

    let active = true;
    let objectUrl: string | null = null;
    setBlobSrc(null);
    setContentLoading(true);
    setContentFailed(false);

    http
      .get<Blob>(contentSrc, { responseType: "blob" })
      .then(({ data }) => {
        if (!data.size) throw new Error("The image response was empty.");
        objectUrl = URL.createObjectURL(data);
        if (active) setBlobSrc(objectUrl);
        else URL.revokeObjectURL(objectUrl);
      })
      .catch(() => {
        if (active) setContentFailed(true);
      })
      .finally(() => {
        if (active) setContentLoading(false);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [contentSrc]);

  const displaySrc = contentSrc && !contentFailed
    ? blobSrc ?? (contentLoading ? null : src)
    : src;

  if ((!src && !contentSrc) || failed || !displaySrc) {
    return (
      <div
        className={cn(
          "flex h-full w-full flex-col items-center justify-center gap-1 bg-ink-100 text-ink-400",
          className,
          placeholderClassName,
        )}
        style={style}
        title={src || contentSrc ? "This photograph could not be loaded." : "No photograph available."}
      >
        <ImageOff className="h-5 w-5" />
        <span className="text-[10px] font-semibold uppercase tracking-wide">
          {contentLoading ? "Loading photo…" : src || contentSrc ? "Photo unavailable" : "No photo"}
        </span>
      </div>
    );
  }

  return (
    <img
      src={displaySrc ?? undefined}
      alt={alt}
      className={className}
      style={style}
      loading="lazy"
      onError={() => {
        if (contentSrc && blobSrc) {
          URL.revokeObjectURL(blobSrc);
          setBlobSrc(null);
          setContentFailed(true);
          return;
        }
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
