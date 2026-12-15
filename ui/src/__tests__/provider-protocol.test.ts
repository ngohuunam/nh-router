import { describe, expect, it } from "vitest";
import {
  PROVIDER_PROTOCOL_OPTIONS,
  getProtocolDisplayInfo,
  getProtocolSelectOptions,
  normalizeProviderProtocol,
  previewProviderUrls,
} from "../lib/provider-protocol";

describe("provider-protocol helper (URL resolution & clear labels)", () => {
  it("exposes exactly 4 canonical protocols with explicit endpoint paths and keeps legacy aliases for existing records", () => {
    expect(PROVIDER_PROTOCOL_OPTIONS.map((o) => o.value)).toEqual([
      "openai",
      "openai_responses",
      "anthropic",
      "gemini_v1beta",
    ]);
    for (const opt of PROVIDER_PROTOCOL_OPTIONS) {
      expect(opt.label).toContain("/");
    }

    const gemOpts = getProtocolSelectOptions("gemini");
    expect(gemOpts).toHaveLength(5);
    expect(gemOpts[4]?.label).toContain("alias cũ");
    expect(gemOpts[4]?.label).toContain("/v1beta/models/{model}:generateContent");

    const otherOpts = getProtocolSelectOptions("other");
    expect(otherOpts[4]?.label).toContain("alias cũ");
    expect(otherOpts[4]?.label).toContain("/v1/chat/completions");

    const legacyOpts = getProtocolSelectOptions("anthropic_messages");
    expect(legacyOpts[4]).toEqual({ value: "anthropic_messages", label: "anthropic_messages (legacy)" });

    expect(normalizeProviderProtocol("gemini")).toBe("gemini_v1beta");
    expect(normalizeProviderProtocol("other")).toBe("openai");
    expect(normalizeProviderProtocol("anthropic_messages")).toBe("anthropic");
  });

  it("matches backend build_upstream_url, build_probe_request, and auth header rules across all 4 protocols", () => {
    const oaiRoot = previewProviderUrls("https://api.openai.com", "openai", "api_key");
    expect(oaiRoot.requestUrl).toBe("https://api.openai.com/v1/chat/completions");
    expect(oaiRoot.probeUrl).toBe("https://api.openai.com/v1/models");
    expect(oaiRoot.authHeaderSummary).toBe("Authorization: Bearer <key>");
    expect(oaiRoot.warnings).toEqual([]);

    const oaiFull = previewProviderUrls("https://open.bigmodel.cn/api/paas/v4/chat/completions", "openai", "api_key");
    expect(oaiFull.requestUrl).toBe("https://open.bigmodel.cn/api/paas/v4/chat/completions");
    expect(oaiFull.probeUrl).toBe("https://open.bigmodel.cn/api/paas/v4/models");

    const respV1 = previewProviderUrls("https://api.example-relay.invalid/v1/", "openai_responses", "api_key");
    expect(respV1.requestUrl).toBe("https://api.example-relay.invalid/v1/responses");
    expect(respV1.probeUrl).toBe("https://api.example-relay.invalid/v1/models");

    const antRoot = previewProviderUrls("https://api.anthropic.com", "anthropic", "both");
    expect(antRoot.requestUrl).toBe("https://api.anthropic.com/v1/messages");
    expect(antRoot.probeUrl).toBe("https://api.anthropic.com/v1/models");
    expect(antRoot.authHeaderSummary).toBe("API Key: x-api-key: <key> · OAuth: Authorization: Bearer <token>");

    const gemQuery = previewProviderUrls("https://generativelanguage.googleapis.com/v1beta?key=abc", "gemini_v1beta", "api_key");
    expect(gemQuery.requestUrl).toBe("https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key=abc");
    expect(gemQuery.streamUrl).toBe("https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?key=abc&alt=sse");
    expect(gemQuery.probeUrl).toBe("https://generativelanguage.googleapis.com/v1beta/models?key=abc");
    expect(gemQuery.authHeaderSummary).toBe("x-goog-api-key: <key>");

    const gemFull = previewProviderUrls(
      "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:generateContent",
      "gemini_v1beta",
      "oauth",
    );
    expect(gemFull.requestUrl).toBe("https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:generateContent");
    expect(gemFull.streamUrl).toBe("https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-pro:streamGenerateContent?alt=sse");
    expect(gemFull.probeUrl).toBe("https://generativelanguage.googleapis.com/v1beta/models");
    expect(gemFull.authHeaderSummary).toBe("Authorization: Bearer <token>");
  });

  it("emits clear warnings for double-version paths, legacy aliases, and invalid URLs", () => {
    const gemV1 = previewProviderUrls("https://generativelanguage.googleapis.com/v1", "gemini_v1beta", "api_key");
    expect(gemV1.requestUrl).toBe("https://generativelanguage.googleapis.com/v1/v1beta/models/{model}:generateContent");
    expect(gemV1.warnings.some((w) => w.includes("/v1/v1beta/"))).toBe(true);

    const v4Root = previewProviderUrls("https://open.bigmodel.cn/api/paas/v4", "openai", "api_key");
    expect(v4Root.requestUrl).toBe("https://open.bigmodel.cn/api/paas/v4/v1/chat/completions");
    expect(v4Root.warnings.some((w) => w.includes("/v1/chat/completions"))).toBe(true);

    const legacyGem = previewProviderUrls("", "gemini", "api_key");
    expect(legacyGem.isExample).toBe(true);
    expect(legacyGem.warnings.some((w) => w.includes("alias cũ"))).toBe(true);
    expect(getProtocolDisplayInfo("gemini").isLegacyAlias).toBe(true);

    const bad = previewProviderUrls("not-a-url", "openai", "api_key");
    expect(bad.invalidUrl).toBe(true);
  });
});
