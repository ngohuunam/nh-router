/** Single source of truth cho tên giao thức, đường dẫn endpoint thực tế và xem trước URL/Header trên UI (khớp 1:1 với backend). */

export type CanonicalProtocol = "openai" | "openai_responses" | "anthropic" | "gemini_v1beta";

export interface ProtocolOption {
  value: string;
  label: string;
}

export interface ProtocolDisplayInfo {
  canonical: CanonicalProtocol;
  shortName: string;
  endpointPattern: string;
  placeholderUrl: string;
  hint: string;
  isLegacyAlias: boolean;
}

export interface ProviderUrlPreview {
  isExample: boolean;
  invalidUrl: boolean;
  canonical: CanonicalProtocol;
  requestUrl: string;
  streamUrl: string;
  probeUrl: string;
  authHeaderSummary: string;
  warnings: string[];
}

export const PROVIDER_PROTOCOL_OPTIONS: readonly ProtocolOption[] = [
  { value: "openai", label: "OpenAI Chat — /v1/chat/completions" },
  { value: "openai_responses", label: "OpenAI Responses — /v1/responses" },
  { value: "anthropic", label: "Anthropic Messages — /v1/messages" },
  { value: "gemini_v1beta", label: "Google Gemini — /v1beta/models/{model}:generateContent" },
];

const PROTOCOL_INFO: Record<CanonicalProtocol, Omit<ProtocolDisplayInfo, "canonical" | "isLegacyAlias">> = {
  openai: {
    shortName: "OpenAI Chat",
    endpointPattern: "/v1/chat/completions",
    placeholderUrl: "https://api.openai.com",
    hint: "Chuẩn OpenAI & đa số gateway tương thích (OpenRouter, DeepSeek, vLLM...).",
  },
  openai_responses: {
    shortName: "OpenAI Responses",
    endpointPattern: "/v1/responses",
    placeholderUrl: "https://api.openai.com",
    hint: "API Responses của OpenAI / Codex (stateless).",
  },
  anthropic: {
    shortName: "Anthropic Messages",
    endpointPattern: "/v1/messages",
    placeholderUrl: "https://api.anthropic.com",
    hint: "API gốc Claude / proxy chuẩn Anthropic Messages.",
  },
  gemini_v1beta: {
    shortName: "Google Gemini v1beta",
    endpointPattern: "/v1beta/models/{model}:generateContent",
    placeholderUrl: "https://generativelanguage.googleapis.com",
    hint: "API gốc Google Gemini v1beta (stream tự dùng :streamGenerateContent?alt=sse).",
  },
};

const STATIC_TAILS: Record<Exclude<CanonicalProtocol, "gemini_v1beta">, string> = {
  openai: "/chat/completions",
  openai_responses: "/responses",
  anthropic: "/messages",
};

const STATIC_PROBE_ENDPOINTS = ["/chat/completions", "/messages", "/responses"] as const;
const GEMINI_MODEL_ACTION_RE = /^(.*?\/models\/[^/:]+)(?::[^/]*)?$/;
const GEMINI_PROBE_MODEL_RE = /^(.*?\/models)\/[^/:]+(?::[^/]*)?$/;

export function normalizeProviderProtocol(raw: string | null | undefined): CanonicalProtocol {
  const k = String(raw ?? "").trim().toLowerCase();
  if (k === "gemini" || k === "gemini_v1beta") return "gemini_v1beta";
  if (k === "anthropic" || k === "anthropic_messages") return "anthropic";
  if (k === "openai_responses") return "openai_responses";
  return "openai";
}

export function getProtocolDisplayInfo(raw: string | null | undefined): ProtocolDisplayInfo {
  const k = String(raw ?? "").trim().toLowerCase();
  const canonical = normalizeProviderProtocol(k);
  const base = PROTOCOL_INFO[canonical];
  if (k === "gemini") {
    return {
      canonical,
      ...base,
      isLegacyAlias: true,
      hint: "Alias cũ — hoạt động giống hệt Google Gemini v1beta (/v1beta/models/{model}:generateContent).",
    };
  }
  if (k === "other") {
    return {
      canonical,
      ...base,
      isLegacyAlias: true,
      hint: "Alias cũ — mặc định gửi theo chuẩn OpenAI Chat (/v1/chat/completions).",
    };
  }
  return { canonical, ...base, isLegacyAlias: false };
}

export function getProtocolSelectOptions(currentValue: string | null | undefined): ProtocolOption[] {
  const cur = String(currentValue ?? "").trim();
  const base = [...PROVIDER_PROTOCOL_OPTIONS];
  if (!cur || base.some((o) => o.value === cur)) return base;
  if (cur === "gemini") {
    return [...base, { value: "gemini", label: "Google Gemini (alias cũ → /v1beta/models/{model}:generateContent)" }];
  }
  if (cur === "other") {
    return [...base, { value: "other", label: "Khác (alias cũ → OpenAI Chat /v1/chat/completions)" }];
  }
  return [...base, { value: cur, label: `${cur} (legacy)` }];
}

function buildAuthHeaderSummary(canonical: CanonicalProtocol, authMode: string | null | undefined): string {
  const mode = String(authMode ?? "api_key").trim().toLowerCase();
  if (canonical === "openai" || canonical === "openai_responses") {
    return mode === "oauth" ? "Authorization: Bearer <token>" : "Authorization: Bearer <key>";
  }
  const keyHdr = canonical === "anthropic" ? "x-api-key" : "x-goog-api-key";
  if (mode === "oauth") return "Authorization: Bearer <token>";
  if (mode === "both") return `API Key: ${keyHdr}: <key> · OAuth: Authorization: Bearer <token>`;
  return `${keyHdr}: <key>`;
}

function appendGeminiStreamQuery(search: string): string {
  const params = new URLSearchParams(search);
  params.delete("alt");
  params.append("alt", "sse");
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export function previewProviderUrls(
  baseUrl: string | null | undefined,
  rawProtocol: string | null | undefined,
  authMode: string | null | undefined = "api_key",
): ProviderUrlPreview {
  const canonical = normalizeProviderProtocol(rawProtocol);
  const info = getProtocolDisplayInfo(rawProtocol);
  const trimmed = String(baseUrl ?? "").trim();
  const isExample = trimmed === "";
  const effectiveRaw = isExample ? info.placeholderUrl : trimmed;
  const authHeaderSummary = buildAuthHeaderSummary(canonical, authMode);
  const warnings: string[] = [];

  if (info.isLegacyAlias) {
    warnings.push(`Giá trị "${String(rawProtocol).trim()}" là alias cũ; nên đổi sang "${canonical}" cho rõ ràng.`);
  }

  let parsed: URL;
  try {
    parsed = new URL(effectiveRaw);
  } catch {
    return {
      isExample,
      invalidUrl: true,
      canonical,
      requestUrl: "",
      streamUrl: "",
      probeUrl: "",
      authHeaderSummary,
      warnings,
    };
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return {
      isExample,
      invalidUrl: true,
      canonical,
      requestUrl: "",
      streamUrl: "",
      probeUrl: "",
      authHeaderSummary,
      warnings,
    };
  }

  const origin = parsed.origin;
  const path = parsed.pathname.replace(/\/+$/, "");
  const search = parsed.search;

  let reqPath = "";
  let streamPath = "";
  let probePath = "";

  if (canonical === "gemini_v1beta") {
    const gm = GEMINI_MODEL_ACTION_RE.exec(path);
    if (gm) {
      reqPath = `${gm[1]}:generateContent`;
      streamPath = `${gm[1]}:streamGenerateContent`;
    } else if (path.endsWith("/models")) {
      reqPath = `${path}/{model}:generateContent`;
      streamPath = `${path}/{model}:streamGenerateContent`;
    } else if (path.endsWith("/v1beta")) {
      reqPath = `${path}/models/{model}:generateContent`;
      streamPath = `${path}/models/{model}:streamGenerateContent`;
    } else {
      reqPath = `${path}/v1beta/models/{model}:generateContent`;
      streamPath = `${path}/v1beta/models/{model}:streamGenerateContent`;
    }

    if (path.endsWith("/models")) {
      probePath = path;
    } else if (path.endsWith("/v1beta")) {
      probePath = `${path}/models`;
    } else {
      const pm = GEMINI_PROBE_MODEL_RE.exec(path);
      probePath = pm ? pm[1] : `${path}/v1beta/models`;
    }

    if (/\/v1\/v1beta\//.test(reqPath)) {
      warnings.push("Base URL có /v1 nên router nối thành /v1/v1beta/...; nếu gọi Google gốc hãy bỏ /v1.");
    }
  } else {
    const tail = STATIC_TAILS[canonical];
    if (path.endsWith(`/v1${tail}`) || path.endsWith(tail)) {
      reqPath = path;
    } else if (path.endsWith("/v1")) {
      reqPath = `${path}${tail}`;
    } else {
      reqPath = `${path}/v1${tail}`;
    }

    const matchedEp = STATIC_PROBE_ENDPOINTS.find((ep) => path.endsWith(ep));
    if (matchedEp) {
      probePath = `${path.slice(0, -matchedEp.length)}/models`;
    } else if (path.endsWith("/models")) {
      probePath = path;
    } else if (path.endsWith("/v1")) {
      probePath = `${path}/models`;
    } else {
      probePath = `${path}/v1/models`;
    }

    if (/\/v[2-9]\d*\/v1\//.test(reqPath)) {
      warnings.push(
        `Base URL chứa tiền tố version khác (/vN) nên router tự thêm /v1${tail}; hãy nhập URL endpoint đầy đủ (...${tail}) nếu upstream không dùng /v1.`,
      );
    }
  }

  return {
    isExample,
    invalidUrl: false,
    canonical,
    requestUrl: `${origin}${reqPath}${search}`,
    streamUrl: streamPath ? `${origin}${streamPath}${appendGeminiStreamQuery(search)}` : "",
    probeUrl: `${origin}${probePath}${search}`,
    authHeaderSummary,
    warnings,
  };
}
