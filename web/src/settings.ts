import type { SkinInfo } from "./presence/types";

export interface DisplaySettings {
  skin: SkinInfo["id"];
  calm: boolean;
  voice: boolean;
}

const STORAGE_KEY = "avatar.settings.v1";

export function defaultSettings(): DisplaySettings {
  return { skin: "orbit", calm: false, voice: false };
}

export function loadSettings(storage: Storage | null = safeStorage()): DisplaySettings {
  const defaults = defaultSettings();
  if (!storage) {
    return defaults;
  }
  try {
    const raw = storage.getItem(STORAGE_KEY);
    if (!raw) {
      return defaults;
    }
    const parsed: unknown = JSON.parse(raw);
    if (typeof parsed !== "object" || parsed === null) {
      return defaults;
    }
    const record = parsed as Record<string, unknown>;
    return {
      skin: record.skin === "mira" || record.skin === "orbit" ? record.skin : defaults.skin,
      calm: record.calm === true,
      voice: record.voice === true,
    };
  } catch {
    return defaults;
  }
}

export function saveSettings(settings: DisplaySettings, storage: Storage | null = safeStorage()): void {
  if (!storage) {
    return;
  }
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // Storage can be unavailable in private or sandboxed contexts; settings simply stay in memory.
  }
}

function safeStorage(): Storage | null {
  try {
    return typeof window !== "undefined" ? window.localStorage : null;
  } catch {
    return null;
  }
}
