import { ChangeEvent, DragEvent, FormEvent, useEffect, useState } from "react";
import type {
  AdFormat,
  AudioContent,
  CampaignInput,
  CtaBannerContent,
  EmailContent,
  ImageInputItem,
  Platform,
  SearchAdContent,
  TextCopyContent,
} from "../types";
import { MAX_LANDING_PAGE_IMAGES, processLandingPageFiles } from "../utils/imageProcessing";
import TextCopyFields from "./ad-formats/TextCopyFields";
import CtaBannerFields from "./ad-formats/CtaBannerFields";
import SingleImageUpload from "./ad-formats/SingleImageUpload";
import CarouselUpload from "./ad-formats/CarouselUpload";
import VideoUpload from "./ad-formats/VideoUpload";
import SearchAdFields from "./ad-formats/SearchAdFields";
import EmailFields from "./ad-formats/EmailFields";
import AudioScriptField from "./ad-formats/AudioScriptField";

const PLATFORM_LABELS: Record<Platform, string> = {
  instagram_feed: "Instagram Feed",
  instagram_story: "Instagram Story",
  facebook_feed: "Facebook Feed",
  youtube: "YouTube",
  google_search: "Google Search",
  email_inbox: "Email Inbox",
  linkedin_feed: "LinkedIn Feed",
  other: "Other",
};

export const COMPATIBLE_PLATFORMS: Record<AdFormat, Platform[]> = {
  text_copy: ["linkedin_feed", "facebook_feed", "instagram_feed", "other"],
  cta_banner: ["other", "linkedin_feed", "facebook_feed"],
  single_image: ["instagram_feed", "instagram_story", "facebook_feed", "linkedin_feed", "youtube", "other"],
  carousel: ["instagram_feed", "facebook_feed", "linkedin_feed", "other"],
  video: ["youtube", "instagram_story", "instagram_feed", "facebook_feed", "linkedin_feed", "other"],
  search_ad: ["google_search", "other"],
  email: ["email_inbox", "other"],
  audio: ["youtube", "other"],
};

interface Props {
  form: CampaignInput;
  onChange: (form: CampaignInput) => void;
  onSubmit: (input: CampaignInput) => void;
  onRetest?: () => void;
  canRetest?: boolean;
  includeStressTests?: boolean;
  onIncludeStressTestsChange?: (checked: boolean) => void;
  isRunning: boolean;
  isRetesting?: boolean;
  runStageLabel?: string | null;
  reviewBeforeRun?: boolean;
  onReviewBeforeRunChange?: (checked: boolean) => void;
}

function hasAdContent(form: CampaignInput): boolean {
  const c = form.advertisement_content as Record<string, unknown>;
  switch (form.ad_format) {
    case "text_copy":
      return Boolean((c.text as string | undefined)?.trim());
    case "cta_banner":
      return Boolean(
        (c.headline as string | undefined)?.trim() ||
          (c.subtext as string | undefined)?.trim() ||
          (c.button_text as string | undefined)?.trim()
      );
    case "single_image":
      return Boolean(c.image);
    case "carousel":
      return Array.isArray(c.images) && c.images.filter((img) => Boolean(img)).length >= 2;
    case "video":
      return Array.isArray(c.frames) && c.frames.length > 0;
    case "search_ad":
      return Array.isArray(c.headlines) && c.headlines.some((h) => Boolean((h as string | undefined)?.trim()));
    case "email":
      return Boolean((c.subject as string | undefined)?.trim() || (c.body as string | undefined)?.trim());
    case "audio":
      return Boolean((c.script as string | undefined)?.trim());
    default:
      return false;
  }
}

export function hasCampaignImages(form: CampaignInput): boolean {
  const adHasImg =
    form.ad_format === "single_image" || form.ad_format === "carousel" || form.ad_format === "video";
  const lpHasImg = Boolean(
    form.landing_page_image || (form.landing_page_images && form.landing_page_images.length > 0)
  );
  return adHasImg || lpHasImg;
}

function getMissingContentReason(form: CampaignInput): string {
  if (form.ad_format === "single_image" || form.ad_format === "carousel" || form.ad_format === "video") {
    return "Upload your ad media before running the crash test";
  }
  return "Enter your ad copy before running the crash test";
}

export default function UploadForm({
  form,
  onChange,
  onSubmit,
  onRetest,
  canRetest,
  includeStressTests = false,
  onIncludeStressTestsChange,
  isRunning,
  isRetesting,
  runStageLabel,
  reviewBeforeRun = false,
  onReviewBeforeRunChange,
}: Props) {
  const [inputType, setInputType] = useState<"text" | "image" | "skip">("text");
  const [lpImageError, setLpImageError] = useState<string | null>(null);
  const [lpDragging, setLpDragging] = useState(false);

  const landingImages: ImageInputItem[] =
    form.landing_page_images && form.landing_page_images.length > 0
      ? form.landing_page_images
      : form.landing_page_image
        ? [{ image: form.landing_page_image, image_media_type: form.landing_page_image_media_type || "image/jpeg" }]
        : [];

  useEffect(() => {
    if (form.landing_page && inputType !== "text") {
      setInputType("text");
    } else if (landingImages.length > 0 && inputType !== "image") {
      setInputType("image");
    }
  }, [form.landing_page, landingImages.length]);

  const compatiblePlatforms = COMPATIBLE_PLATFORMS[form.ad_format] ?? ["other"];
  const contentReady = hasAdContent(form);
  const runDisabled = isRunning || isRetesting || !contentReady;
  const runTooltip = !contentReady
    ? getMissingContentReason(form)
    : isRunning
      ? "Crash test is currently running"
      : isRetesting
        ? "Re-test is currently running"
        : undefined;

  async function handleLandingFiles(fileList: FileList | null) {
    if (!fileList || fileList.length === 0) return;
    setLpImageError(null);
    const remaining = MAX_LANDING_PAGE_IMAGES - landingImages.length;
    if (remaining <= 0) {
      setLpImageError(`At most ${MAX_LANDING_PAGE_IMAGES} landing page images allowed.`);
      return;
    }
    try {
      const processed = await processLandingPageFiles(Array.from(fileList), remaining);
      const next = [...landingImages, ...processed].slice(0, MAX_LANDING_PAGE_IMAGES);
      onChange({
        ...form,
        landing_page: undefined,
        landing_page_image: undefined,
        landing_page_image_media_type: undefined,
        landing_page_images: next,
      });
    } catch (err) {
      setLpImageError(err instanceof Error ? err.message : "Failed to process screenshot.");
    }
  }

  function handleImageUpload(e: ChangeEvent<HTMLInputElement>) {
    void handleLandingFiles(e.target.files);
    e.target.value = "";
  }

  function handleLandingDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setLpDragging(false);
    void handleLandingFiles(e.dataTransfer.files);
  }

  function removeLandingImage(idx: number) {
    const next = landingImages.filter((_, i) => i !== idx);
    onChange({
      ...form,
      landing_page_image: undefined,
      landing_page_image_media_type: undefined,
      landing_page_images: next.length > 0 ? next : undefined,
    });
  }

  function update<K extends keyof CampaignInput>(key: K, value: CampaignInput[K]) {
    onChange({ ...form, [key]: value });
  }

  function handleFormatChange(newFormat: AdFormat) {
    const allowed = COMPATIBLE_PLATFORMS[newFormat] ?? ["other"];
    const nextPlatform = allowed[0];
    onChange({
      ...form,
      ad_format: newFormat,
      platform: nextPlatform,
      advertisement_content: {},
    });
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    onSubmit(form);
  }

  return (
    <form className="upload-form" onSubmit={handleSubmit}>
      <div className="format-platform-row">
        <div className="field">
          <label htmlFor="ad_format">Format</label>
          <select
            id="ad_format"
            value={form.ad_format}
            onChange={(e) => handleFormatChange(e.target.value as AdFormat)}
          >
            <option value="text_copy">Text/Copy Ad</option>
            <option value="cta_banner">CTA Banner</option>
            <option value="single_image">Single Image</option>
            <option value="carousel">Carousel</option>
            <option value="video">Video</option>
            <option value="search_ad">Search Ad</option>
            <option value="email">Email</option>
            <option value="audio">Audio Script</option>
          </select>
        </div>

        <div className="field">
          <label htmlFor="platform">Platform</label>
          <select
            id="platform"
            value={compatiblePlatforms.includes(form.platform) ? form.platform : compatiblePlatforms[0]}
            onChange={(e) => update("platform", e.target.value as Platform)}
          >
            {compatiblePlatforms.map((p) => (
              <option key={p} value={p}>
                {PLATFORM_LABELS[p]}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="format-fields">
        {form.ad_format === "text_copy" && (
          <TextCopyFields value={form.advertisement_content as TextCopyContent} onChange={(v) => update("advertisement_content", v)} />
        )}
        {form.ad_format === "cta_banner" && (
          <CtaBannerFields value={form.advertisement_content as CtaBannerContent} onChange={(v) => update("advertisement_content", v)} />
        )}
        {form.ad_format === "single_image" && (
          <SingleImageUpload value={form.advertisement_content as Record<string, string>} onChange={(v) => update("advertisement_content", v)} />
        )}
        {form.ad_format === "carousel" && (
          <CarouselUpload value={form.advertisement_content as { images?: string[]; image_media_type?: string; image_media_types?: string[]; ad_platform?: string }} onChange={(v) => update("advertisement_content", v)} />
        )}
        {form.ad_format === "video" && (
          <VideoUpload value={form.advertisement_content as Record<string, unknown>} onChange={(v) => update("advertisement_content", v)} />
        )}
        {form.ad_format === "search_ad" && (
          <SearchAdFields value={form.advertisement_content as SearchAdContent} onChange={(v) => update("advertisement_content", v)} />
        )}
        {form.ad_format === "email" && (
          <EmailFields value={form.advertisement_content as EmailContent} onChange={(v) => update("advertisement_content", v)} />
        )}
        {form.ad_format === "audio" && (
          <AudioScriptField value={form.advertisement_content as AudioContent} onChange={(v) => update("advertisement_content", v)} />
        )}
      </div>

      <div className="field">
        <label htmlFor="landing_page">
          Landing page <span className="optional-tag">Optional</span>
        </label>
        <div className="segmented-control" role="tablist" aria-label="Landing page input mode">
          <button
            type="button"
            role="tab"
            aria-selected={inputType === "text"}
            className={`segmented-control__btn ${inputType === "text" ? "segmented-control__btn--active" : ""}`}
            onClick={() => {
              setInputType("text");
              onChange({
                ...form,
                landing_page_image: undefined,
                landing_page_image_media_type: undefined,
                landing_page_images: undefined,
              });
            }}
          >
            Paste text
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={inputType === "image"}
            className={`segmented-control__btn ${inputType === "image" ? "segmented-control__btn--active" : ""}`}
            onClick={() => {
              setInputType("image");
              onChange({ ...form, landing_page: undefined });
            }}
          >
            Screenshot
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={inputType === "skip"}
            className={`segmented-control__btn ${inputType === "skip" ? "segmented-control__btn--active" : ""}`}
            onClick={() => {
              setInputType("skip");
              onChange({
                ...form,
                landing_page: undefined,
                landing_page_image: undefined,
                landing_page_image_media_type: undefined,
                landing_page_images: undefined,
              });
            }}
          >
            Skip
          </button>
        </div>

        {inputType === "text" && (
          <textarea
            id="landing_page"
            rows={5}
            placeholder="Paste the landing page copy the ad sends people to..."
            value={form.landing_page || ""}
            onChange={(e) => update("landing_page", e.target.value)}
          />
        )}
        {inputType === "image" && (
          <div>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setLpDragging(true);
              }}
              onDragLeave={() => setLpDragging(false)}
              onDrop={handleLandingDrop}
              style={{
                padding: "10px",
                border: `1px dashed ${lpDragging ? "#6ee7b7" : "#444"}`,
                borderRadius: "6px",
                background: lpDragging ? "rgba(110, 231, 183, 0.06)" : "transparent",
              }}
            >
              <input
                type="file"
                accept="image/*"
                multiple
                onChange={handleImageUpload}
                disabled={landingImages.length >= MAX_LANDING_PAGE_IMAGES}
              />
              <p className="field-helper" style={{ marginTop: "4px" }}>
                Up to {MAX_LANDING_PAGE_IMAGES} screenshots (tall pages auto-split). {landingImages.length}/{MAX_LANDING_PAGE_IMAGES} added.
              </p>
            </div>
            {lpImageError && <p style={{ color: "#e5484d", fontSize: "0.85em", marginTop: "6px" }}>{lpImageError}</p>}
            {landingImages.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", marginTop: "8px" }}>
                {landingImages.map((item, idx) => (
                  <div key={idx} style={{ padding: "6px", border: "1px solid #38393d", borderRadius: "4px", width: "100px" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75rem", marginBottom: "4px" }}>
                      <span>Page {idx + 1}</span>
                      <button
                        type="button"
                        onClick={() => removeLandingImage(idx)}
                        style={{ color: "#e5484d", background: "none", border: "none", cursor: "pointer", padding: 0 }}
                      >
                        ×
                      </button>
                    </div>
                    <img
                      src={`data:${item.image_media_type};base64,${item.image}`}
                      alt={`Landing page ${idx + 1}`}
                      style={{ width: "100%", height: "75px", objectFit: "cover", borderRadius: "3px" }}
                    />
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="field">
        <label htmlFor="target_audience">
          Target audience <span className="optional-tag">Optional</span>
        </label>
        <input
          id="target_audience"
          type="text"
          placeholder="Who is this for?"
          value={form.target_audience}
          onChange={(e) => update("target_audience", e.target.value)}
        />
        <p className="field-helper">Defaults to a general audience if blank</p>
      </div>

      <div className="field">
        <label htmlFor="campaign_objective">Campaign objective</label>
        <input
          id="campaign_objective"
          type="text"
          placeholder="What this campaign needs to do"
          value={form.campaign_objective}
          onChange={(e) => update("campaign_objective", e.target.value)}
          required
        />
        <p className="field-helper">e.g. Get free-trial signups</p>
      </div>

      {hasCampaignImages(form) && onReviewBeforeRunChange && (
        <label style={{ display: "inline-flex", alignItems: "center", gap: "8px", fontSize: "13px", marginBottom: "10px", cursor: "pointer" }}>
          <input
            type="checkbox"
            checked={reviewBeforeRun}
            onChange={(e) => onReviewBeforeRunChange(e.target.checked)}
            disabled={isRunning || isRetesting}
          />
          Review what we read from your image(s) before running
        </label>
      )}

      <div className="form-actions">
        <button
          type="submit"
          className="run-button"
          disabled={runDisabled}
          title={runTooltip}
        >
          {isRunning ? (
            <span className="run-button__loading">
              <span className="spinner" aria-hidden="true" />
              {runStageLabel || "Running crash test…"}
            </span>
          ) : (
            "Run crash test"
          )}
        </button>
        {canRetest && onRetest && (
          <>
            <button
              type="button"
              className="retest-button"
              onClick={onRetest}
              disabled={isRunning || isRetesting}
            >
              {isRetesting ? "Re-testing…" : "Re-test"}
            </button>
            {onIncludeStressTestsChange && (
              <label className="retest-stress-toggle" style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "13px", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={includeStressTests}
                  onChange={(e) => onIncludeStressTestsChange(e.target.checked)}
                  disabled={isRunning || isRetesting}
                />
                Include stress tests
              </label>
            )}
          </>
        )}
      </div>
    </form>
  );
}
