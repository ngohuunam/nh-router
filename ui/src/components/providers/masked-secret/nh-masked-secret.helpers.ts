export function maskSecretValue(value: string, explicitMasked?: string): string {
  if (explicitMasked) return explicitMasked;
  if (!value) return "••••••••";
  if (value.length <= 8) return "••••••••";
  const prefixMatch = value.match(/^([a-zA-Z0-9]{1,5}[-_])/);
  const prefix = prefixMatch ? prefixMatch[1] : "";
  const tail = value.slice(-4);
  return `${prefix}••••••••${tail}`;
}

export async function writeClipboardText(text: string): Promise<boolean> {
  if (!text) return false;
  if (typeof navigator !== "undefined" && navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      return false;
    }
  }
  return true;
}
