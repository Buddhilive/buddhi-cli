import type { ContentPart } from '@litert-lm/core';
import type { OpenAiChatMessage, OpenAiContentPart } from './ai-engine.types';

export function extractTextFromContent(
  content: string | readonly OpenAiContentPart[],
): string {
  if (typeof content === 'string') return content;
  return content
    .filter((part): part is Extract<OpenAiContentPart, { type: 'text' }> => part.type === 'text')
    .map((part) => part.text)
    .join('\n');
}

export function detectModalities(messages: readonly OpenAiChatMessage[]): {
  readonly hasImage: boolean;
  readonly hasAudio: boolean;
} {
  let hasImage = false;
  let hasAudio = false;

  for (const msg of messages) {
    if (typeof msg.content === 'string') continue;
    for (const part of msg.content) {
      if (part.type === 'image_url') hasImage = true;
      if (part.type === 'input_audio') hasAudio = true;
    }
  }

  return { hasImage, hasAudio };
}

export interface MagicByteValidationResult {
  readonly valid: boolean;
  readonly detectedMime?: string;
  readonly reason?: string;
}

const DISALLOWED_MIME_TYPES = new Set([
  'image/svg+xml',
  'text/html',
  'application/xhtml+xml',
  'application/javascript',
  'text/javascript',
]);

function matchesBytes(bytes: Uint8Array, prefix: readonly number[], offset = 0): boolean {
  if (bytes.length < offset + prefix.length) return false;
  for (let i = 0; i < prefix.length; i += 1) {
    if (bytes[offset + i] !== prefix[i]) return false;
  }
  return true;
}

function matchesAscii(bytes: Uint8Array, text: string, offset = 0): boolean {
  if (bytes.length < offset + text.length) return false;
  for (let i = 0; i < text.length; i += 1) {
    if (bytes[offset + i] !== text.charCodeAt(i)) return false;
  }
  return true;
}

export function detectMimeFromMagicBytes(bytes: Uint8Array): string | null {
  if (matchesBytes(bytes, [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) {
    return 'image/png';
  }
  if (matchesBytes(bytes, [0xff, 0xd8, 0xff])) {
    return 'image/jpeg';
  }
  if (matchesAscii(bytes, 'GIF87a') || matchesAscii(bytes, 'GIF89a')) {
    return 'image/gif';
  }
  if (matchesAscii(bytes, 'RIFF', 0) && matchesAscii(bytes, 'WEBP', 8)) {
    return 'image/webp';
  }
  if (matchesBytes(bytes, [0x42, 0x4d])) {
    return 'image/bmp';
  }
  if (matchesAscii(bytes, 'RIFF', 0) && matchesAscii(bytes, 'WAVE', 8)) {
    return 'audio/wav';
  }
  if (
    matchesAscii(bytes, 'ID3', 0) ||
    (bytes.length >= 2 && bytes[0] === 0xff && (bytes[1] & 0xe0) === 0xe0)
  ) {
    return 'audio/mpeg';
  }
  if (matchesAscii(bytes, 'OggS', 0)) {
    return 'audio/ogg';
  }
  if (matchesAscii(bytes, 'fLaC', 0)) {
    return 'audio/flac';
  }
  if (matchesBytes(bytes, [0x1a, 0x45, 0xdf, 0xa3])) {
    return 'audio/webm';
  }
  if (matchesAscii(bytes, 'ftyp', 4)) {
    return 'audio/mp4';
  }
  return null;
}

function looksLikeTextOrMarkup(bytes: Uint8Array): boolean {
  const sample = new TextDecoder('utf-8', { fatal: false })
    .decode(bytes.slice(0, 64))
    .trimStart()
    .toLowerCase();
  return (
    sample.startsWith('<svg') ||
    sample.startsWith('<?xml') ||
    sample.startsWith('<!doctype') ||
    sample.startsWith('<html') ||
    sample.startsWith('<script')
  );
}

export async function validateAttachmentMagicBytes(
  file: Blob,
  declaredMime?: string,
): Promise<MagicByteValidationResult> {
  const normalizedDeclared = (declaredMime || file.type || '').toLowerCase().trim();
  if (DISALLOWED_MIME_TYPES.has(normalizedDeclared)) {
    return { valid: false, reason: `File type "${normalizedDeclared}" is not allowed.` };
  }
  if (
    normalizedDeclared &&
    !normalizedDeclared.startsWith('image/') &&
    !normalizedDeclared.startsWith('audio/')
  ) {
    return { valid: false, reason: `Only image and audio files are supported (got "${normalizedDeclared}").` };
  }

  if (file.size <= 0) {
    return { valid: false, reason: 'File is empty (0 bytes).' };
  }

  const headerBuffer = await file.slice(0, 64).arrayBuffer();
  const bytes = new Uint8Array(headerBuffer);
  if (looksLikeTextOrMarkup(bytes)) {
    return { valid: false, reason: 'Markup or SVG files are not supported.' };
  }

  const detectedMime = detectMimeFromMagicBytes(bytes);
  if (!detectedMime) {
    return {
      valid: false,
      reason: 'Unrecognized or unsupported binary image/audio format.',
    };
  }

  const declaredKind = normalizedDeclared.split('/')[0];
  const detectedKind = detectedMime.split('/')[0];
  if ((declaredKind === 'image' || declaredKind === 'audio') && declaredKind !== detectedKind) {
    return {
      valid: false,
      detectedMime,
      reason: `File content (${detectedMime}) does not match declared type (${normalizedDeclared}).`,
    };
  }

  return { valid: true, detectedMime };
}

export function isSafeAttachmentUrl(url: string | undefined): boolean {
  if (!url) return false;
  if (url.startsWith('blob:')) return true;
  if (!url.startsWith('data:')) return false;
  const header = url.slice(5, url.indexOf(',')).toLowerCase();
  const mime = header.split(';')[0];
  if (DISALLOWED_MIME_TYPES.has(mime)) return false;
  return mime.startsWith('image/') || mime.startsWith('audio/');
}

export function decodeBase64ToBlob(base64: string, mimeType: string): Blob {
  if (!base64) {
    throw new Error('Empty base64 payload in multimodal content.');
  }
  try {
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i += 1) {
      bytes[i] = binary.charCodeAt(i);
    }
    return new Blob([bytes], { type: mimeType });
  } catch (err) {
    throw new Error(
      `Invalid base64 payload in multimodal content: ${err instanceof Error ? err.message : String(err)}`,
    );
  }
}

export async function resolveUrlToBlob(url: string): Promise<Blob> {
  if (url.startsWith('data:')) {
    const commaIdx = url.indexOf(',');
    if (commaIdx === -1) {
      throw new Error('Invalid data URL in multimodal content.');
    }
    const header = url.slice(5, commaIdx);
    const data = url.slice(commaIdx + 1);
    const mimeType = header.split(';')[0] || 'application/octet-stream';
    if (DISALLOWED_MIME_TYPES.has(mimeType.toLowerCase())) {
      throw new Error(`Disallowed multimodal MIME type: ${mimeType}`);
    }
    if (header.includes(';base64')) {
      return decodeBase64ToBlob(data, mimeType);
    }
    return new Blob([decodeURIComponent(data)], { type: mimeType });
  }

  if (url.startsWith('blob:')) {
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`Failed to read local blob URL (${response.status}).`);
    }
    return response.blob();
  }

  throw new Error('External or non-local URLs are not permitted for multimodal attachments.');
}

export async function toLiteRtContentParts(
  content: string | readonly OpenAiContentPart[],
): Promise<ContentPart[]> {
  if (typeof content === 'string') {
    return [{ type: 'text', text: content }];
  }

  const parts: ContentPart[] = [];
  for (const part of content) {
    if (part.type === 'text') {
      parts.push({ type: 'text', text: part.text });
    } else if (part.type === 'image_url') {
      const blob = await resolveUrlToBlob(part.image_url.url);
      parts.push({ type: 'image', data: blob });
    } else if (part.type === 'input_audio') {
      const mime = part.input_audio.format === 'mp3' ? 'audio/mpeg' : `audio/${part.input_audio.format}`;
      const blob = decodeBase64ToBlob(part.input_audio.data, mime);
      parts.push({ type: 'audio', data: blob });
    }
  }
  return parts;
}
