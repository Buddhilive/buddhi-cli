import type { Signal } from '@angular/core';
import type { InputOverflowStrategy } from '@litert-lm/core';

export type EngineKind = 'built-in-ai' | 'litert-lm';

export type EngineLifecycleStatus = 'idle' | 'initializing' | 'ready' | 'error';

export type OpenAiChatRole = 'system' | 'user' | 'assistant' | 'tool';

export interface OpenAiTextContentPart {
  readonly type: 'text';
  readonly text: string;
}

export interface OpenAiImageUrlContentPart {
  readonly type: 'image_url';
  readonly image_url: {
    readonly url: string;
    readonly detail?: 'auto' | 'low' | 'high';
  };
}

export interface OpenAiInputAudioContentPart {
  readonly type: 'input_audio';
  readonly input_audio: {
    readonly data: string;
    readonly format: 'wav' | 'mp3' | (string & {});
  };
}

export type OpenAiContentPart =
  | OpenAiTextContentPart
  | OpenAiImageUrlContentPart
  | OpenAiInputAudioContentPart;

export interface OpenAiChatMessage {
  readonly role: OpenAiChatRole;
  readonly content: string | readonly OpenAiContentPart[];
  readonly name?: string;
}

export interface LiteRtRequestConfig {
  readonly systemInstruction?: string;
  readonly fewShotTurns?: readonly { readonly role: 'user' | 'assistant'; readonly text: string }[];
  readonly samplerParams?: {
    readonly temperature?: number;
    readonly k?: number;
    readonly p?: number;
  };
}

export interface OpenAiChatCompletionRequest {
  readonly model: string;
  readonly messages: readonly OpenAiChatMessage[];
  readonly temperature?: number;
  readonly top_p?: number;
  readonly max_tokens?: number;
  readonly stream?: boolean;
  readonly stop?: string | readonly string[];
  readonly reasoning?: {
    readonly enabled: boolean;
  };
  readonly litertConfig?: LiteRtRequestConfig;
}

export interface OpenAiChatCompletionChoice {
  readonly index: number;
  readonly message: {
    readonly role: 'assistant';
    readonly content: string | null;
    readonly reasoning?: string | null;
  };
  readonly finish_reason: 'stop' | 'length' | 'content_filter' | 'abort' | null;
}

export interface OpenAiUsage {
  readonly prompt_tokens: number;
  readonly completion_tokens: number;
  readonly total_tokens: number;
}

export interface OpenAiChatCompletionResponse {
  readonly id: string;
  readonly object: 'chat.completion';
  readonly created: number;
  readonly model: string;
  readonly choices: readonly OpenAiChatCompletionChoice[];
  readonly usage?: OpenAiUsage;
}

export interface OpenAiChatCompletionChunk {
  readonly id: string;
  readonly model: string;
  readonly delta: {
    readonly content?: string;
    readonly reasoning?: string;
  };
  readonly finish_reason?: 'stop' | 'length' | 'content_filter' | 'abort' | null;
  readonly usage?: OpenAiUsage;
}

export interface EngineCallOptions {
  readonly signal?: AbortSignal;
}

export interface EngineStreamOptions extends EngineCallOptions {
  readonly onChunk?: (chunk: OpenAiChatCompletionChunk) => void;
}

export interface EngineErrorEvent {
  readonly engineId: EngineKind;
  readonly modelId: string | null;
  readonly userMessage: string;
  readonly developerMessage: string;
  readonly timestamp: number;
  readonly operation?: 'initialize' | 'completion' | 'embedding';
  readonly cause?: unknown;
}

export interface ModelInferenceEngine {
  readonly engineId: EngineKind;
  readonly status: Signal<EngineLifecycleStatus>;
  readonly activeModelId: Signal<string | null>;
  readonly chat: {
    readonly completion: (
      request: OpenAiChatCompletionRequest,
      options?: EngineCallOptions,
    ) => Promise<OpenAiChatCompletionResponse>;
    readonly completionStream?: (
      request: OpenAiChatCompletionRequest,
      options?: EngineStreamOptions,
    ) => Promise<OpenAiChatCompletionResponse>;
  };
  initialize(modelId: string, signal?: AbortSignal): Promise<void>;
  destroy(): Promise<void> | void;
}

export type EmbeddingTaskType =
  | 'search_document'
  | 'search_query'
  | 'classification'
  | 'clustering'
  | 'similarity';

export type OpenAiEmbeddingEncodingFormat = 'float' | 'base64';

export type OpenAiEmbeddingInputItem = string | Blob | readonly OpenAiContentPart[];

export type OpenAiEmbeddingInput =
  | OpenAiEmbeddingInputItem
  | readonly OpenAiEmbeddingInputItem[];

export interface OpenAiEmbeddingRequest {
  readonly model: string;
  readonly input: OpenAiEmbeddingInput;
  readonly dimensions?: number;
  readonly encoding_format?: OpenAiEmbeddingEncodingFormat;
  readonly user?: string;
  readonly taskType?: EmbeddingTaskType;
  readonly normalize?: boolean;
  readonly insertSpecialTokens?: boolean;
  readonly inputOverflowStrategy?: InputOverflowStrategy;
  readonly visionTokensPerImage?: number;
}

export interface OpenAiEmbeddingObject {
  readonly object: 'embedding';
  readonly index: number;
  readonly embedding: readonly number[] | string;
}

export interface OpenAiEmbeddingUsage {
  readonly prompt_tokens: number;
  readonly total_tokens: number;
}

export interface OpenAiEmbeddingResponse {
  readonly object: 'list';
  readonly data: readonly OpenAiEmbeddingObject[];
  readonly model: string;
  readonly usage: OpenAiEmbeddingUsage;
}
