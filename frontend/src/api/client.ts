import type { CampaignInput, CrashTestResult, CreativeReading, RetestResult, StreamEvent } from "../types";

const API_BASE: string = (
  (import.meta.env.VITE_API_URL as string | undefined) ?? ""
).replace(/\/+$/, "");

export class RateLimitError extends Error {
  kind: "daily" | "minute";
  retryAfterSeconds: number | null;

  constructor(
    message: string,
    retryAfterSeconds: number | null = null,
    kind: "daily" | "minute" = "minute"
  ) {
    super(message);
    this.name = "RateLimitError";
    this.retryAfterSeconds = retryAfterSeconds;
    this.kind = kind;
  }
}

interface ErrorResponseBody {
  detail?: string;
  kind?: "daily" | "minute";
  retry_after_seconds?: number | null;
}

async function _throwIfNotOk(res: Response, fallbackMessage: string): Promise<never> {
  const body = (await res.json().catch(() => ({}))) as ErrorResponseBody;
  if (res.status === 429) {
    const headerRetry = res.headers.get("Retry-After");
    const parsedHeader = headerRetry ? Number(headerRetry) : NaN;
    const retryAfterSeconds =
      typeof body.retry_after_seconds === "number"
        ? body.retry_after_seconds
        : Number.isFinite(parsedHeader)
          ? parsedHeader
          : null;
    throw new RateLimitError(
      body.detail ?? "AI usage limit reached.",
      retryAfterSeconds,
      body.kind === "daily" ? "daily" : "minute"
    );
  }
  throw new Error(body.detail ?? `${fallbackMessage} with status ${res.status}`);
}

export interface HealthStatus {
  status: string;
  mock_mode: boolean;
  light_mode?: boolean;
}

export interface LLMHealthStatus {
  provider: string;
  model: string;
  mock_mode: boolean;
  remaining_requests_today: number;
  daily_limit: number;
  remaining_requests_this_minute: number;
  breaker_state: string;
  pacific_reset_time: string;
}

export async function getHealth(): Promise<HealthStatus> {
  const res = await fetch(`${API_BASE}/api/health`);
  if (!res.ok) {
    throw new Error(`Health check failed with status ${res.status}`);
  }
  return res.json();
}

export async function getLLMHealth(): Promise<LLMHealthStatus> {
  const res = await fetch(`${API_BASE}/api/health/llm`);
  if (!res.ok) {
    throw new Error(`LLM health check failed with status ${res.status}`);
  }
  return res.json();
}

export async function fetchCreativeReading(input: CampaignInput): Promise<CreativeReading | null> {
  const res = await fetch(`${API_BASE}/api/creative-reading`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  if (!res.ok) {
    await _throwIfNotOk(res, "Creative reading failed");
  }
  return res.json();
}

export async function runCrashTest(input: CampaignInput): Promise<CrashTestResult> {
  const res = await fetch(`${API_BASE}/api/crash-test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });

  if (!res.ok) {
    await _throwIfNotOk(res, "Request failed");
  }

  return res.json();
}

export async function retestCampaign(
  runId: string,
  revisedInput: CampaignInput,
  includeStressTests = false
): Promise<RetestResult> {
  const res = await fetch(`${API_BASE}/api/crash-test/retest`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      run_id: runId,
      revised_input: revisedInput,
      include_stress_tests: includeStressTests,
    }),
  });

  if (!res.ok) {
    await _throwIfNotOk(res, "Retest failed");
  }

  return res.json();
}

async function _readSseStream(
  res: Response,
  onEvent: (event: StreamEvent) => void
): Promise<void> {
  if (!res.ok) {
    await _throwIfNotOk(res, "Request failed");
  }

  if (!res.body) throw new Error("No response body");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n\n");

    buffer = lines.pop() || "";

    for (const line of lines) {
      if (line.startsWith("data: ")) {
        const dataStr = line.slice(6);
        let event: StreamEvent;
        try {
          event = JSON.parse(dataStr) as StreamEvent;
        } catch (err) {
          console.error("Failed to parse SSE line", dataStr, err);
          continue;
        }
        if (event.type === "stage_error" && event.kind === "rate_limit") {
          const retryAfter =
            typeof event.retry_after_seconds === "number" ? event.retry_after_seconds : null;
          throw new RateLimitError(
            event.message || "AI usage limit reached.",
            retryAfter,
            retryAfter !== null && retryAfter > 60 ? "daily" : "minute"
          );
        }
        onEvent(event);
      }
    }
  }
}

export async function runCrashTestStream(
  input: CampaignInput,
  onEvent: (event: StreamEvent) => void
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/crash-test/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  return _readSseStream(res, onEvent);
}

export async function retryAnalysisStream(
  runId: string,
  onEvent: (event: StreamEvent) => void
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/crash-test/${encodeURIComponent(runId)}/retry-analysis`, {
    method: "POST",
  });
  return _readSseStream(res, onEvent);
}
