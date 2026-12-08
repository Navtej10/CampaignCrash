import { ChangeEvent, DragEvent, useState } from "react";
import type { VideoFrameInput } from "../../types";
import { MAX_VIDEO_FRAMES, sampleVideoFrames } from "../../utils/imageProcessing";

interface Props {
  value: { frames?: VideoFrameInput[]; platform?: string };
  onChange: (value: Record<string, unknown>) => void;
}

export default function VideoUpload({ value, onChange }: Props) {
  const frames = value.frames || [];
  const [sampling, setSampling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  async function handleVideoFile(file: File | undefined) {
    if (!file) return;
    setSampling(true);
    setError(null);
    try {
      const sampled = await sampleVideoFrames(file, MAX_VIDEO_FRAMES);
      onChange({ ...value, frames: sampled });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sample frames from video.");
    } finally {
      setSampling(false);
    }
  }

  function handleInputChange(e: ChangeEvent<HTMLInputElement>) {
    void handleVideoFile(e.target.files?.[0]);
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    void handleVideoFile(e.dataTransfer.files?.[0]);
  }

  function removeFrame(idx: number) {
    onChange({ ...value, frames: frames.filter((_, i) => i !== idx) });
  }

  return (
    <div className="field-group">
      <div className="field">
        <label>Video Ad (sampled in browser — up to {MAX_VIDEO_FRAMES} frames)</label>
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          style={{
            padding: "12px",
            border: `1px dashed ${dragging ? "#6ee7b7" : "#444"}`,
            borderRadius: "6px",
            background: dragging ? "rgba(110, 231, 183, 0.06)" : "transparent",
          }}
        >
          <input type="file" accept="video/*" onChange={handleInputChange} required={frames.length === 0} />
          <p className="field-helper" style={{ marginTop: "6px" }}>
            Frames are sampled locally in your browser; the video file is never uploaded.
          </p>
        </div>
        {sampling && <p style={{ marginTop: "8px", fontSize: "0.9em", color: "#9a9a9d" }}>Sampling video frames…</p>}
        {error && <p style={{ marginTop: "6px", fontSize: "0.85em", color: "#e5484d" }}>{error}</p>}
        {frames.length > 0 && !sampling && (
          <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", marginTop: "10px" }}>
            {frames.map((frame, idx) => (
              <div key={idx} style={{ padding: "6px", border: "1px solid #38393d", borderRadius: "4px", width: "110px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75rem", marginBottom: "4px" }}>
                  <span>{frame.time_seconds.toFixed(1)}s</span>
                  <button
                    type="button"
                    onClick={() => removeFrame(idx)}
                    style={{ color: "#e5484d", background: "none", border: "none", cursor: "pointer", padding: 0 }}
                  >
                    ×
                  </button>
                </div>
                <img
                  src={`data:${frame.image_media_type};base64,${frame.image}`}
                  alt={`Frame at ${frame.time_seconds.toFixed(1)}s`}
                  style={{ width: "100%", height: "72px", objectFit: "cover", borderRadius: "3px" }}
                />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
