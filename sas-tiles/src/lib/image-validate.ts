import { TILE_SIZE } from "./tile-math";

export type ImageKind = "jpeg" | "png";

export type ImageInspectResult =
  | { ok: true; kind: ImageKind; width: number; height: number }
  | { ok: false; reason: string };

const PNG_SIG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

export function detectImageKind(bytes: Uint8Array): ImageKind | null {
  if (bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) return "jpeg";
  if (bytes.length >= 8 && PNG_SIG.every((value, index) => bytes[index] === value)) return "png";
  return null;
}

export function looksLikeJson(bytes: Uint8Array): boolean {
  const text = decodePrefix(bytes);
  return text.startsWith("{") || text.startsWith("[");
}

export function looksLikeHtml(bytes: Uint8Array): boolean {
  const text = decodePrefix(bytes).toLowerCase();
  return text.startsWith("<!doctype") || text.startsWith("<html") || text.startsWith("<head") || text.startsWith("<body");
}

export function parseJsonError(bytes: Uint8Array): string | null {
  try {
    const payload = JSON.parse(new TextDecoder().decode(bytes)) as unknown;
    if (!payload || typeof payload !== "object") return null;
    const data = payload as Record<string, unknown>;
    if (data.error && typeof data.error === "object") {
      const error = data.error as { message?: unknown; code?: unknown };
      const message = typeof error.message === "string" ? error.message : "ошибка сервиса";
      const code = typeof error.code === "number" ? ` ${error.code}` : "";
      return `Сервис вернул JSON-ошибку${code}: ${message}.`;
    }
    return "Ответ сервера — JSON, а не изображение тайла.";
  } catch {
    return looksLikeJson(bytes) ? "Ответ сервера похож на JSON, а не на изображение тайла." : null;
  }
}

export function inspectImageBytes(bytes: Uint8Array, expectedSize = TILE_SIZE): ImageInspectResult {
  if (bytes.length === 0) return { ok: false, reason: "Сервер вернул пустое тело ответа." };
  const kind = detectImageKind(bytes);
  if (!kind) {
    if (looksLikeHtml(bytes)) return { ok: false, reason: "Сервер вернул HTML вместо изображения тайла." };
    const jsonError = parseJsonError(bytes);
    if (jsonError) return { ok: false, reason: jsonError };
    return { ok: false, reason: "Тело ответа не похоже на JPEG или PNG." };
  }
  const size = kind === "png" ? pngSize(bytes) : jpegSize(bytes);
  if (!size) {
    return { ok: false, reason: kind === "png" ? "Повреждённый PNG: не удалось прочитать заголовок." : "Повреждённый JPEG: не удалось прочитать заголовок." };
  }
  if (size.width !== expectedSize || size.height !== expectedSize) {
    return {
      ok: false,
      reason: `Размер тайла ${size.width}×${size.height}, ожидается ${expectedSize}×${expectedSize}.`,
    };
  }
  return { ok: true, kind, width: size.width, height: size.height };
}

export async function decodeImageBlob(
  blob: Blob,
  expectedSize = TILE_SIZE,
): Promise<{ ok: true } | { ok: false; reason: string }> {
  if (typeof createImageBitmap !== "function") return { ok: true };
  try {
    const bitmap = await createImageBitmap(blob);
    const width = bitmap.width;
    const height = bitmap.height;
    bitmap.close();
    if (width !== expectedSize || height !== expectedSize) {
      return { ok: false, reason: `Декодированный тайл имеет размер ${width}×${height}, ожидается ${expectedSize}×${expectedSize}.` };
    }
    return { ok: true };
  } catch {
    return { ok: false, reason: "Изображение тайла не удалось декодировать." };
  }
}

function decodePrefix(bytes: Uint8Array): string {
  return new TextDecoder().decode(bytes.slice(0, 64)).trim();
}

function pngSize(bytes: Uint8Array): { width: number; height: number } | null {
  if (bytes.length < 24) return null;
  const width = readU32(bytes, 16);
  const height = readU32(bytes, 20);
  if (width <= 0 || height <= 0) return null;
  return { width, height };
}

function jpegSize(bytes: Uint8Array): { width: number; height: number } | null {
  let offset = 2;
  while (offset + 9 < bytes.length) {
    if (bytes[offset] !== 0xff) {
      offset += 1;
      continue;
    }
    const marker = bytes[offset + 1]!;
    if (marker === 0xd8 || marker === 0xd9) {
      offset += 2;
      continue;
    }
    if (marker === 0xda) break;
    const length = (bytes[offset + 2]! << 8) | bytes[offset + 3]!;
    if (length < 2) return null;
    const isSof =
      (marker >= 0xc0 && marker <= 0xc3) ||
      (marker >= 0xc5 && marker <= 0xc7) ||
      (marker >= 0xc9 && marker <= 0xcb) ||
      (marker >= 0xcd && marker <= 0xcf);
    if (isSof) {
      const height = (bytes[offset + 5]! << 8) | bytes[offset + 6]!;
      const width = (bytes[offset + 7]! << 8) | bytes[offset + 8]!;
      if (width <= 0 || height <= 0) return null;
      return { width, height };
    }
    offset += 2 + length;
  }
  return null;
}

function readU32(bytes: Uint8Array, offset: number): number {
  return ((bytes[offset]! << 24) | (bytes[offset + 1]! << 16) | (bytes[offset + 2]! << 8) | bytes[offset + 3]!) >>> 0;
}
