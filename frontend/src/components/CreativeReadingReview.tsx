import { useState } from "react";
import type { CampaignInput, CreativeReading, CreativeTextBlock } from "../types";

interface Props {
  input: CampaignInput;
  reading: CreativeReading;
  onConfirm: (updatedReading: CreativeReading) => void;
  onCancel: () => void;
}

function collectThumbnails(input: CampaignInput): Array<{ label: string; src: string }> {
  const thumbs: Array<{ label: string; src: string }> = [];
  const c = input.advertisement_content as Record<string, unknown>;
  if (input.ad_format === "single_image" && typeof c.image === "string" && c.image) {
    const mt = (c.image_media_type as string) || "image/jpeg";
    thumbs.push({ label: "Ad image", src: `data:${mt};base64,${c.image}` });
  } else if (input.ad_format === "carousel" && Array.isArray(c.images)) {
    const mts = Array.isArray(c.image_media_types) ? c.image_media_types : [];
    const defMt = (c.image_media_type as string) || "image/jpeg";
    c.images.forEach((img, idx) => {
      if (typeof img === "string" && img) {
        const mt = (mts[idx] as string) || defMt;
        thumbs.push({ label: `Slide ${idx + 1}`, src: `data:${mt};base64,${img}` });
      }
    });
  } else if (input.ad_format === "video" && Array.isArray(c.frames)) {
    c.frames.forEach((f, idx) => {
      if (f && typeof f === "object" && "image" in f) {
        const frame = f as { image: string; image_media_type?: string; time_seconds?: number };
        thumbs.push({
          label: `Frame ${idx + 1} (${(frame.time_seconds ?? 0).toFixed(1)}s)`,
          src: `data:${frame.image_media_type || "image/jpeg"};base64,${frame.image}`,
        });
      }
    });
  }

  if (input.landing_page_images && input.landing_page_images.length > 0) {
    input.landing_page_images.forEach((lp, idx) => {
      thumbs.push({
        label: `Landing ${idx + 1}`,
        src: `data:${lp.image_media_type};base64,${lp.image}`,
      });
    });
  } else if (input.landing_page_image) {
    thumbs.push({
      label: "Landing 1",
      src: `data:${input.landing_page_image_media_type || "image/jpeg"};base64,${input.landing_page_image}`,
    });
  }
  return thumbs;
}

export default function CreativeReadingReview({ input, reading, onConfirm, onCancel }: Props) {
  const [blocks, setBlocks] = useState<CreativeTextBlock[]>(reading.text_blocks);
  const [fullText, setFullText] = useState<string>(reading.user_edited_full_text || reading.full_text);
  const [customFullText, setCustomFullText] = useState<boolean>(false);

  const thumbs = collectThumbnails(input);

  function handleBlockTextChange(idx: number, nextText: string) {
    const next = blocks.map((b, i) => (i === idx ? { ...b, text: nextText } : b));
    setBlocks(next);
    if (!customFullText) {
      setFullText(next.map((b) => b.text).filter(Boolean).join(" | "));
    }
  }

  function handleConfirm() {
    onConfirm({
      ...reading,
      text_blocks: blocks,
      full_text: fullText.trim(),
      user_edited_full_text: fullText.trim(),
    });
  }

  return (
    <div
      className="brief-card"
      style={{
        marginBottom: "18px",
        padding: "16px",
        border: "1px solid #4b5563",
        borderRadius: "8px",
      }}
      role="region"
      aria-label="What we read from your image"
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "10px" }}>
        <div>
          <h3 style={{ margin: 0, fontSize: "1.05rem" }}>What we read from your image</h3>
          {reading.needs_review && (
            <p style={{ margin: "4px 0 0", fontSize: "0.85rem", color: "#f59e0b" }}>
              Review recommended: {reading.review_reasons.join(" ")}
            </p>
          )}
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: thumbs.length > 0 ? "180px 1fr" : "1fr", gap: "14px" }}>
        {thumbs.length > 0 && (
          <div style={{ display: "flex", flexDirection: "column", gap: "8px", maxHeight: "340px", overflowY: "auto" }}>
            {thumbs.map((t, idx) => (
              <div key={idx} style={{ border: "1px solid #38393d", borderRadius: "4px", padding: "4px" }}>
                <div style={{ fontSize: "0.72rem", color: "#9a9a9d", marginBottom: "3px" }}>{t.label}</div>
                <img src={t.src} alt={t.label} style={{ width: "100%", maxHeight: "120px", objectFit: "contain" }} />
              </div>
            ))}
          </div>
        )}

        <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
          {blocks.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: "6px", maxHeight: "220px", overflowY: "auto" }}>
              {blocks.map((b, idx) => {
                const isLowConf = b.confidence < 0.7 || b.legibility === "illegible";
                return (
                  <div
                    key={idx}
                    style={{
                      padding: "6px 8px",
                      borderRadius: "4px",
                      border: `1px solid ${isLowConf ? "#f59e0b" : "#38393d"}`,
                      background: isLowConf ? "rgba(245, 158, 11, 0.08)" : "transparent",
                    }}
                  >
                    <div style={{ display: "flex", gap: "6px", alignItems: "center", marginBottom: "4px", fontSize: "0.72rem" }}>
                      <span className="brief-chip">{b.role}</span>
                      <span className="brief-chip">{b.legibility}</span>
                      <span style={{ color: isLowConf ? "#f59e0b" : "#9a9a9d" }}>
                        {Math.round(b.confidence * 100)}% conf
                      </span>
                    </div>
                    <input
                      type="text"
                      value={b.text}
                      onChange={(e) => handleBlockTextChange(idx, e.target.value)}
                      style={{ width: "100%", fontSize: "0.85rem" }}
                    />
                  </div>
                );
              })}
            </div>
          )}

          <div>
            <label htmlFor="review-full-text" style={{ display: "block", fontSize: "0.8rem", marginBottom: "4px" }}>
              Canonical text for personas (edit if anything was misread):
            </label>
            <textarea
              id="review-full-text"
              rows={3}
              value={fullText}
              onChange={(e) => {
                setCustomFullText(true);
                setFullText(e.target.value);
              }}
              style={{ width: "100%", fontSize: "0.85rem" }}
            />
          </div>

          <div style={{ display: "flex", gap: "10px", justifyContent: "flex-end", marginTop: "4px" }}>
            <button type="button" onClick={onCancel} className="retest-button">
              Cancel
            </button>
            <button type="button" onClick={handleConfirm} className="run-button">
              Confirm and run
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
