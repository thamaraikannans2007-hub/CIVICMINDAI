import { useState } from "react";
import { ImageOff, Maximize2 } from "lucide-react";
import { cn } from "../../lib/utils";
import { EvidenceImage } from "./EvidenceImage";

function Frame({
  src,
  contentSrc,
  label,
  tone,
  onExpired,
}: {
  src: string | null;
  contentSrc?: string | null;
  label: string;
  tone: string;
  onExpired?: () => void;
}) {
  return (
    <figure className="relative overflow-hidden rounded-xl bg-ink-900">
      <figcaption
        className={cn(
          "absolute left-3 top-3 z-10 rounded-full px-2.5 py-1 text-[11px] font-bold uppercase tracking-wide text-white",
          tone,
        )}
      >
        {label}
      </figcaption>
      <EvidenceImage
        src={src}
        contentSrc={contentSrc}
        alt={label}
        className="h-64 w-full object-cover sm:h-80"
        onExpired={onExpired}
      />
    </figure>
  );
}

export function BeforeAfter({
  before,
  after,
  beforeContentSrc,
  afterContentSrc,
  beforeCaption = "Before · Citizen",
  afterCaption = "After · Department",
  onImageError,
}: {
  before: string | null;
  after: string | null;
  beforeContentSrc?: string | null;
  afterContentSrc?: string | null;
  beforeCaption?: string;
  afterCaption?: string;
  onImageError?: () => void;
}) {
  const [mode, setMode] = useState<"side" | "slider">("side");
  const [position, setPosition] = useState(50);

  if (!before && !after && !beforeContentSrc && !afterContentSrc) {
    return (
      <div className="card flex h-48 flex-col items-center justify-center gap-2 text-ink-400">
        <ImageOff className="h-7 w-7" />
        <p className="text-sm">No photographs available for this complaint.</p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-semibold text-ink-700">Before &amp; after comparison</p>
        <div className="inline-flex overflow-hidden rounded-lg border border-ink-200">
          {(["side", "slider"] as const).map((option) => (
            <button
              key={option}
              onClick={() => setMode(option)}
              className={cn(
                "px-3 py-1.5 text-xs font-semibold transition",
                mode === option ? "bg-civic-700 text-white" : "bg-white text-ink-600 hover:bg-ink-50",
              )}
            >
              {option === "side" ? "Side by side" : "Slider"}
            </button>
          ))}
        </div>
      </div>

      {mode === "side" || (!after && !afterContentSrc) ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <Frame src={before} contentSrc={beforeContentSrc} label={beforeCaption} tone="bg-rose-600/90" onExpired={onImageError} />
          <Frame src={after} contentSrc={afterContentSrc} label={afterCaption} tone="bg-teal-600/90" onExpired={onImageError} />
        </div>
      ) : (
        <div className="space-y-3">
          <div className="relative overflow-hidden rounded-xl bg-ink-900">
            {/* The base image fills the whole frame and stays visible to the right
                of the handle, so it must be the AFTER shot. The clipped overlay on
                the left is the BEFORE shot, which is what the left label says. */}
            <EvidenceImage
              src={after}
              contentSrc={afterContentSrc}
              alt="After"
              className="h-72 w-full object-cover sm:h-96"
              onExpired={onImageError}
            />
            <div className="absolute inset-0 overflow-hidden" style={{ width: `${position}%` }}>
              <EvidenceImage
                src={before}
                contentSrc={beforeContentSrc}
                alt="Before"
                className="h-72 w-full object-cover sm:h-96"
                style={{ width: `${(100 / Math.max(position, 1)) * 100}%`, maxWidth: "none" }}
                onExpired={onImageError}
              />
            </div>
            <span className="absolute bottom-3 right-3 rounded-full bg-black/60 px-2.5 py-1 text-[11px] font-semibold text-white">
              After
            </span>
            <span className="absolute bottom-3 left-3 rounded-full bg-black/60 px-2.5 py-1 text-[11px] font-semibold text-white">
              Before
            </span>
            <div
              className="pointer-events-none absolute inset-y-0 w-0.5 bg-white/90"
              style={{ left: `${position}%` }}
            />
          </div>
          <label className="flex items-center gap-3 text-xs font-medium text-ink-600">
            <Maximize2 className="h-4 w-4 text-ink-400" />
            <input
              type="range"
              min={0}
              max={100}
              value={position}
              onChange={(event) => setPosition(Number(event.target.value))}
              className="w-full accent-teal-600"
              aria-label="Reveal the before photograph"
            />
          </label>
        </div>
      )}
    </div>
  );
}
