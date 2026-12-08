import { ChangeEvent, DragEvent, useState } from "react";
import { processImageFile } from "../../utils/imageProcessing";

interface Props {
  value: { image?: string; image_media_type?: string; ad_platform?: string };
  onChange: (value: Record<string, unknown>) => void;
}

export default function SingleImageUpload({ value, onChange }: Props) {
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  async function handleFile(file: File | undefined) {
    if (!file) return;
    setError(null);
    try {
      const item = await processImageFile(file);
      onChange({ ...value, image: item.image, image_media_type: item.image_media_type });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to process image.");
    }
  }

  function handleInputChange(e: ChangeEvent<HTMLInputElement>) {
    void handleFile(e.target.files?.[0]);
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    void handleFile(e.dataTransfer.files?.[0]);
  }

  return (
    <div className="field-group">
      <div className="field">
        <label>Ad Image</label>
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
          <input type="file" accept="image/*" onChange={handleInputChange} required={!value.image} />
          <p className="field-helper" style={{ marginTop: "6px" }}>
            Drag & drop or select an image (auto-resized to max 1280px, ≤5 MB).
          </p>
        </div>
        {error && <p style={{ color: "#e5484d", fontSize: "0.85em", marginTop: "6px" }}>{error}</p>}
        {value.image && (
          <div style={{ marginTop: "8px", position: "relative", display: "inline-block" }}>
            <img
              src={`data:${value.image_media_type || "image/jpeg"};base64,${value.image}`}
              alt="Ad preview"
              style={{ maxWidth: "100%", maxHeight: "150px", objectFit: "contain", border: "1px solid #444", borderRadius: "4px" }}
            />
            <button
              type="button"
              onClick={() => onChange({ ...value, image: undefined, image_media_type: undefined })}
              style={{ marginLeft: "8px", fontSize: "0.8rem", color: "#e5484d", background: "none", border: "none", cursor: "pointer" }}
            >
              Remove
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
