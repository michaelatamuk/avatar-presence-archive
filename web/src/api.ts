import type {
  ConfigResponse,
  ErrorMessage,
  HelloMessage,
  PresenceMessage,
  RunDetail,
  RunsResponse,
} from "./presence/types";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(message: string, status: number, code: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function readError(response: Response): Promise<ApiError> {
  let code = "http_error";
  let message = `Avatar returned HTTP ${response.status}.`;
  try {
    const body: unknown = await response.json();
    if (typeof body === "object" && body !== null && "error" in body) {
      const error = (body as { error?: unknown }).error;
      if (typeof error === "object" && error !== null) {
        const record = error as Record<string, unknown>;
        if (typeof record.code === "string") code = record.code;
        if (typeof record.message === "string") message = record.message;
      }
    }
  } catch {
    // Non-JSON error body; keep the generic message.
  }
  return new ApiError(message, response.status, code);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  const method = (init?.method ?? "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    headers.set("X-Avatar-Client", "web");
    if (init?.body) {
      headers.set("Content-Type", "application/json");
    }
  }
  let response: Response;
  try {
    response = await fetch(path, { ...init, headers });
  } catch {
    throw new ApiError("Avatar is not reachable.", 0, "unreachable");
  }
  if (!response.ok) {
    throw await readError(response);
  }
  return (await response.json()) as T;
}

export function getConfig(): Promise<ConfigResponse> {
  return request<ConfigResponse>("/api/config");
}

export async function listRuns(): Promise<RunsResponse> {
  return request<RunsResponse>("/api/runs");
}

export function getRun(runId: string): Promise<RunDetail> {
  return request<RunDetail>(`/api/runs/${encodeURIComponent(runId)}`);
}

export function deleteRun(runId: string): Promise<{ ok: boolean; deleted: string }> {
  return request(`/api/runs/${encodeURIComponent(runId)}`, { method: "DELETE" });
}

export function clearRuns(): Promise<{ ok: boolean; removed: number }> {
  return request("/api/runs", { method: "DELETE" });
}

export type ConnectionState = "connecting" | "live" | "reconnecting" | "closed";

export interface SubscriptionHandlers {
  onHello?: (hello: HelloMessage) => void;
  onMessage?: (message: PresenceMessage) => void;
  onBye?: (message: PresenceMessage) => void;
  onServerError?: (error: ErrorMessage["error"]) => void;
  onConnection?: (state: ConnectionState) => void;
}

export interface Subscription {
  close: () => void;
}

/** Subscribe to one run over SSE. EventSource reconnects with Last-Event-ID automatically. */
export function subscribeToRun(runId: string, handlers: SubscriptionHandlers): Subscription {
  const source = new EventSource(`/api/runs/${encodeURIComponent(runId)}/events/stream`);
  let closed = false;

  const close = (): void => {
    if (closed) {
      return;
    }
    closed = true;
    source.close();
    handlers.onConnection?.("closed");
  };

  source.addEventListener("hello", (event) => {
    if (closed) return;
    handlers.onConnection?.("live");
    try {
      handlers.onHello?.(JSON.parse((event as MessageEvent<string>).data) as HelloMessage);
    } catch {
      // Ignore malformed frames; the server is trusted to send valid JSON.
    }
  });

  const onStored = (event: Event): void => {
    if (closed) return;
    let message: PresenceMessage;
    try {
      message = JSON.parse((event as MessageEvent<string>).data) as PresenceMessage;
    } catch {
      return;
    }
    handlers.onConnection?.("live");
    if (message.type === "bye") {
      handlers.onMessage?.(message);
      handlers.onBye?.(message);
      close();
      return;
    }
    handlers.onMessage?.(message);
  };

  source.addEventListener("presence", onStored);
  source.addEventListener("bye", onStored);

  source.addEventListener("error", (event) => {
    if (closed) return;
    const data = (event as MessageEvent<string>).data;
    if (typeof data === "string" && data.length > 0) {
      try {
        const parsed = JSON.parse(data) as ErrorMessage;
        if (parsed.type === "error" && parsed.error) {
          handlers.onServerError?.(parsed.error);
          return;
        }
      } catch {
        // Fall through to a connection error.
      }
    }
    handlers.onConnection?.(source.readyState === EventSource.CLOSED ? "closed" : "reconnecting");
  });

  handlers.onConnection?.("connecting");
  return { close };
}
