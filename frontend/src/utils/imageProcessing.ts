import type { ImageInputItem, VideoFrameInput } from "../types";

export const MAX_IMAGE_EDGE = 1280;
export const IMAGE_QUALITY = 0.85;
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
export const MAX_CAROUSEL_IMAGES = 8;
export const MAX_LANDING_PAGE_IMAGES = 3;
export const MAX_VIDEO_FRAMES = 8;

function approxBase64Bytes(base64: string): number {
  return Math.floor((base64.length * 3) / 4);
}

function loadImageElement(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error(`Could not decode image: ${file.name}`));
    };
    img.src = url;
  });
}

function canvasToItem(canvas: HTMLCanvasElement, mimeType: string = "image/jpeg"): ImageInputItem {
  const dataUrl = canvas.toDataURL(mimeType, IMAGE_QUALITY);
  const commaIdx = dataUrl.indexOf(",");
  const base64 = commaIdx >= 0 ? dataUrl.slice(commaIdx + 1) : dataUrl;
  const actualMime = dataUrl.slice(5, dataUrl.indexOf(";")) || mimeType;
  if (approxBase64Bytes(base64) > MAX_IMAGE_BYTES) {
    throw new Error("Processed image exceeds the 5 MB limit after resizing.");
  }
  return { image: base64, image_media_type: actualMime };
}

export async function processImageFile(
  file: File,
  maxEdge: number = MAX_IMAGE_EDGE
): Promise<ImageInputItem> {
  const img = await loadImageElement(file);
  const longEdge = Math.max(img.naturalWidth, img.naturalHeight);
  const scale = longEdge > maxEdge ? maxEdge / longEdge : 1;
  const w = Math.max(1, Math.round(img.naturalWidth * scale));
  const h = Math.max(1, Math.round(img.naturalHeight * scale));

  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas 2D context unavailable.");
  ctx.drawImage(img, 0, 0, w, h);
  return canvasToItem(canvas, "image/jpeg");
}

export async function processLandingPageFiles(
  files: File[],
  maxImages: number = MAX_LANDING_PAGE_IMAGES,
  maxEdge: number = MAX_IMAGE_EDGE
): Promise<ImageInputItem[]> {
  const results: ImageInputItem[] = [];
  for (const file of files) {
    if (results.length >= maxImages) break;
    const img = await loadImageElement(file);
    const { naturalWidth: w, naturalHeight: h } = img;

    // Split very tall screenshots (height > 3x width) into overlapping sections
    if (h > w * 3 && results.length < maxImages) {
      const remainingSlots = maxImages - results.length;
      const numSections = Math.min(remainingSlots, Math.max(2, Math.min(3, Math.ceil(h / (w * 2)))));
      const overlap = 0.15;
      const sliceHeight = h / (numSections - (numSections - 1) * overlap);
      const step = sliceHeight * (1 - overlap);

      for (let i = 0; i < numSections && results.length < maxImages; i++) {
        const sy = Math.min(h - sliceHeight, Math.round(i * step));
        const sh = Math.min(sliceHeight, h - sy);
        const scale = Math.max(w, sh) > maxEdge ? maxEdge / Math.max(w, sh) : 1;
        const dw = Math.max(1, Math.round(w * scale));
        const dh = Math.max(1, Math.round(sh * scale));

        const canvas = document.createElement("canvas");
        canvas.width = dw;
        canvas.height = dh;
        const ctx = canvas.getContext("2d");
        if (!ctx) throw new Error("Canvas 2D context unavailable.");
        ctx.drawImage(img, 0, sy, w, sh, 0, 0, dw, dh);
        results.push(canvasToItem(canvas, "image/jpeg"));
      }
    } else {
      results.push(await processImageFile(file, maxEdge));
    }
  }
  return results;
}

export async function sampleVideoFrames(
  file: File,
  maxFrames: number = MAX_VIDEO_FRAMES,
  maxEdge: number = MAX_IMAGE_EDGE
): Promise<VideoFrameInput[]> {
  const url = URL.createObjectURL(file);
  const video = document.createElement("video");
  video.preload = "auto";
  video.muted = true;
  video.playsInline = true;
  video.src = url;

  try {
    await new Promise<void>((resolve, reject) => {
      video.onloadedmetadata = () => resolve();
      video.onerror = () => reject(new Error(`Could not load video: ${file.name}`));
    });

    const duration = Number.isFinite(video.duration) && video.duration > 0 ? video.duration : 1;
    const count = Math.max(1, Math.min(maxFrames, Math.ceil(duration)));
    const vw = video.videoWidth || 640;
    const vh = video.videoHeight || 360;
    const scale = Math.max(vw, vh) > maxEdge ? maxEdge / Math.max(vw, vh) : 1;
    const cw = Math.max(1, Math.round(vw * scale));
    const ch = Math.max(1, Math.round(vh * scale));

    const canvas = document.createElement("canvas");
    canvas.width = cw;
    canvas.height = ch;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Canvas 2D context unavailable.");

    const frames: VideoFrameInput[] = [];
    for (let i = 0; i < count; i++) {
      const t = count === 1 ? 0 : Math.min(duration - 0.05, (i * duration) / count);
      await new Promise<void>((resolve, reject) => {
        const onSeeked = () => {
          video.removeEventListener("seeked", onSeeked);
          resolve();
        };
        const onErr = () => {
          video.removeEventListener("error", onErr);
          reject(new Error("Failed while seeking video frame."));
        };
        video.addEventListener("seeked", onSeeked, { once: true });
        video.addEventListener("error", onErr, { once: true });
        video.currentTime = Math.max(0, t);
      });

      ctx.drawImage(video, 0, 0, cw, ch);
      const item = canvasToItem(canvas, "image/jpeg");
      frames.push({
        image: item.image,
        image_media_type: item.image_media_type,
        time_seconds: Number(t.toFixed(2)),
      });
    }
    return frames;
  } finally {
    URL.revokeObjectURL(url);
  }
}
