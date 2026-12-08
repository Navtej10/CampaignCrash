import { ChangeEvent, DragEvent, useState } from "react";
import { MAX_CAROUSEL_IMAGES, processImageFile } from "../../utils/imageProcessing";

interface Props {
  value: { images?: string[]; image_media_type?: string; image_media_types?: string[]; ad_platform?: string };
  onChange: (value: Record<string, unknown>) => void;
}

export default function CarouselUpload({ value, onChange }: Props) {
  const images = value.images || [];
  const mediaTypes = value.image_media_types || [];
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  async function handleFiles(fileList: FileList | null) {
    if (!fileList || fileList.length === 0) return;
    setError(null);
    const remaining = MAX_CAROUSEL_IMAGES - images.length;
    if (remaining <= 0) {
      setError(`Carousel supports at most ${MAX_CAROUSEL_IMAGES} slides.`);
      return;
    }
    const picked = Array.from(fileList).slice(0, remaining);
    try {
      const processed = await Promise.all(picked.map((f) => processImageFile(f)));
      const nextImages = [...images, ...processed.map((p) => p.image)];
      const nextTypes = [
        ...images.map((_, i) => mediaTypes[i] || value.image_media_type || "image/jpeg"),
        ...processed.map((p) => p.image_media_type),
      ];
      onChange({
        ...value,
        images: nextImages,
        image_media_type: nextTypes[0] || "image/jpeg",
        image_media_types: nextTypes,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to process carousel image(s).");
    }
  }

  function handleInputChange(e: ChangeEvent<HTMLInputElement>) {
    void handleFiles(e.target.files);
    e.target.value = "";
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    void handleFiles(e.dataTransfer.files);
  }

  function removeSlide(idx: number) {
    const nextImages = images.filter((_, i) => i !== idx);
    const nextTypes = mediaTypes.filter((_, i) => i !== idx);
    onChange({
      ...value,
      images: nextImages,
      image_media_type: nextTypes[0] || "image/jpeg",
      image_media_types: nextTypes,
    });
  }

  return (
    <div className="field-group">
      <div className="field">
        <label>Carousel Slides (2–{MAX_CAROUSEL_IMAGES} images)</label>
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
          <input
            type="file"
            accept="image/*"
            multiple
            onChange={handleInputChange}
            disabled={images.length >= MAX_CAROUSEL_IMAGES}
          />
          <p className="field-helper" style={{ marginTop: "6px" }}>
            Select or drag up to {MAX_CAROUSEL_IMAGES} slides ({images.length}/{MAX_CAROUSEL_IMAGES} added).
          </p>
        </div>

        {error && <p style={{ color: "#e5484d", fontSize: "0.85em", marginTop: "6px" }}>{error}</p>}

        {images.length > 0 && (
          <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", marginTop: "10px" }}>
            {images.map((img, idx) => (
              <div key={idx} style={{ padding: "6px", border: "1px solid #38393d", borderRadius: "4px", width: "110px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75rem", marginBottom: "4px" }}>
                  <span>Slide {idx + 1}</span>
                  <button
                    type="button"
                    onClick={() => removeSlide(idx)}
                    style={{ color: "#e5484d", background: "none", border: "none", cursor: "pointer", padding: 0 }}
                  >
                    ×
                  </button>
                </div>
                <img
                  src={`data:${mediaTypes[idx] || value.image_media_type || "image/jpeg"};base64,${img}`}
                  alt={`Slide ${idx + 1}`}
                  style={{ width: "100%", height: "80px", objectFit: "cover", borderRadius: "3px" }}
                />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
