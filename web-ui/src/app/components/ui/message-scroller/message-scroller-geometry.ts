import {
  EMPTY_MESSAGE_SCROLLER_SCROLLABLE,
  EMPTY_MESSAGE_SCROLLER_VISIBILITY_STATE,
  SCROLL_POSITION_EPSILON,
  type MessageScrollerScrollable,
  type MessageScrollerScrollAlign,
  type MessageScrollerVisibilityState,
} from './message-scroller-types';

export function getMessageScrollerItems(
  content: HTMLElement,
  spacer: HTMLElement | null,
): HTMLElement[] {
  return Array.from(content.children).filter(
    (child): child is HTMLElement => child instanceof HTMLElement && child !== spacer,
  );
}

export function getMessageScrollerScrollable({
  content,
  scrollEdgeThreshold,
  spacer,
  viewport,
}: {
  content: HTMLElement | null;
  scrollEdgeThreshold: number;
  spacer: HTMLElement | null;
  viewport: HTMLElement | null;
}): MessageScrollerScrollable {
  if (!viewport || !content) {
    return EMPTY_MESSAGE_SCROLLER_SCROLLABLE;
  }

  const contentBottom = getContentBottom({ content, spacer, viewport });

  return {
    start: viewport.scrollTop > scrollEdgeThreshold,
    end: contentBottom - viewport.scrollTop - viewport.clientHeight > scrollEdgeThreshold,
  };
}

export function getMessageScrollerVisibilityState({
  content,
  scrollMargin,
  scrollPreviousItemPeek,
  spacer,
  viewport,
  visibleMessageIds,
}: {
  content: HTMLElement | null;
  scrollMargin: number;
  scrollPreviousItemPeek: number;
  spacer: HTMLElement | null;
  viewport: HTMLElement | null;
  visibleMessageIds: Set<string>;
}): MessageScrollerVisibilityState {
  if (!content || !viewport) {
    return EMPTY_MESSAGE_SCROLLER_VISIBILITY_STATE;
  }

  const viewportRect = viewport.getBoundingClientRect();
  const lineTop = viewportRect.top + scrollMargin + scrollPreviousItemPeek;
  const trackByLayout = typeof IntersectionObserver === 'undefined';

  const visible: string[] = [];
  let currentAnchorId: string | null = null;

  for (const item of getMessageScrollerItems(content, spacer)) {
    const messageId = item.dataset['messageId'];
    if (!messageId) {
      continue;
    }

    const isAnchor = item.dataset['scrollAnchor'] === 'true';
    const rect = isAnchor || trackByLayout ? item.getBoundingClientRect() : null;

    const isVisible =
      trackByLayout && rect
        ? rect.bottom > lineTop && rect.top < viewportRect.bottom
        : visibleMessageIds.has(messageId);

    if (isVisible) {
      visible.push(messageId);
    }

    if (isAnchor && rect && rect.top <= lineTop + SCROLL_POSITION_EPSILON) {
      currentAnchorId = messageId;
    }
  }

  if (visible.length === 0 && currentAnchorId === null) {
    return EMPTY_MESSAGE_SCROLLER_VISIBILITY_STATE;
  }

  return {
    currentAnchorId,
    visibleMessageIds: visible,
  };
}

export function getNewScrollAnchor(
  items: HTMLElement[],
  previousItemCount: number,
): HTMLElement | null {
  for (let index = previousItemCount; index < items.length; index++) {
    const item = items[index];
    if (item?.dataset['scrollAnchor'] === 'true') {
      return item;
    }
  }
  return null;
}

export function getUnanchoredScrollAnchor(
  items: HTMLElement[],
  handledAnchors: { has(element: HTMLElement): boolean },
): HTMLElement | null {
  for (const item of items) {
    if (item.dataset['scrollAnchor'] === 'true' && !handledAnchors.has(item)) {
      return item;
    }
  }
  return null;
}

export function hasMultipleNewScrollAnchors(
  items: HTMLElement[],
  previousItemCount: number,
): boolean {
  let count = 0;
  for (let index = previousItemCount; index < items.length; index++) {
    if (items[index]?.dataset['scrollAnchor'] === 'true') {
      count += 1;
      if (count > 1) {
        return true;
      }
    }
  }
  return false;
}

export function getLastScrollAnchor(items: HTMLElement[]): HTMLElement | null {
  for (let index = items.length - 1; index >= 0; index--) {
    const item = items[index];
    if (item?.dataset['scrollAnchor'] === 'true') {
      return item;
    }
  }
  return null;
}

export function getFirstVisibleMessageItem({
  content,
  spacer,
  viewport,
}: {
  content: HTMLElement;
  spacer: HTMLElement | null;
  viewport: HTMLElement;
}): HTMLElement | null {
  const viewportRect = viewport.getBoundingClientRect();

  for (const item of getMessageScrollerItems(content, spacer)) {
    if (!item.dataset['messageId']) {
      continue;
    }
    const rect = item.getBoundingClientRect();
    if (rect.bottom > viewportRect.top && rect.top < viewportRect.bottom) {
      return item;
    }
  }
  return null;
}

export function getElementTop(element: HTMLElement, viewport: HTMLElement): number {
  const elementRect = element.getBoundingClientRect();
  const viewportRect = viewport.getBoundingClientRect();
  return elementRect.top - viewportRect.top + viewport.scrollTop;
}

export function getElementViewportTop(element: HTMLElement, viewport: HTMLElement): number {
  return element.getBoundingClientRect().top - viewport.getBoundingClientRect().top;
}

export function getElementScrollTop({
  align,
  element,
  scrollMargin,
  spacer,
  viewport,
}: {
  align: MessageScrollerScrollAlign;
  element: HTMLElement;
  scrollMargin: number;
  spacer: HTMLElement | null;
  viewport: HTMLElement;
}): number {
  const elementTop = getElementTop(element, viewport);
  const elementHeight = element.getBoundingClientRect().height;
  const contentPadding = getContentBlockPadding(spacer);

  if (align === 'center') {
    const insetHeight = Math.max(
      0,
      viewport.clientHeight - contentPadding.start - contentPadding.end,
    );
    return (
      elementTop -
      contentPadding.start -
      (insetHeight - elementHeight) / 2 -
      scrollMargin
    );
  }

  if (align === 'end') {
    return (
      elementTop -
      viewport.clientHeight +
      elementHeight +
      contentPadding.end +
      scrollMargin
    );
  }

  if (align === 'nearest') {
    const elementBottom = elementTop + elementHeight;
    const viewportTop = viewport.scrollTop + contentPadding.start;
    const viewportBottom = viewport.scrollTop + viewport.clientHeight - contentPadding.end;

    if (elementTop >= viewportTop && elementBottom <= viewportBottom) {
      return viewport.scrollTop;
    }
    if (elementTop < viewportTop) {
      return elementTop - contentPadding.start - scrollMargin;
    }
    return elementBottom - viewport.clientHeight + contentPadding.end + scrollMargin;
  }

  return elementTop - contentPadding.start - scrollMargin;
}

export function getContentBottom({
  content,
  spacer,
  viewport,
}: {
  content: HTMLElement;
  spacer: HTMLElement | null;
  viewport: HTMLElement;
}): number {
  const items = getMessageScrollerItems(content, spacer);
  const padding = getBlockPadding(content);
  const viewportRect = viewport.getBoundingClientRect();
  const scrollTop = viewport.scrollTop;
  let contentBottom = padding.start + padding.end;

  for (const item of items) {
    const rect = item.getBoundingClientRect();
    contentBottom = Math.max(
      contentBottom,
      rect.bottom - viewportRect.top + scrollTop + padding.end,
    );
  }

  return contentBottom;
}

export function getTailSpacerHeight({
  content,
  scrollTop,
  spacer,
  viewport,
}: {
  content: HTMLElement;
  scrollTop: number;
  spacer: HTMLElement | null;
  viewport: HTMLElement;
}): number {
  const contentBottom = getContentBottom({ content, spacer, viewport });
  return scrollTop + viewport.clientHeight - contentBottom;
}

export function getMaxScrollTop(viewport: HTMLElement): number {
  return Math.max(0, viewport.scrollHeight - viewport.clientHeight);
}

export function getBlockPadding(element: HTMLElement): { start: number; end: number } {
  const style = window.getComputedStyle(element);
  return {
    end: readCssPixel(style.paddingBlockEnd || style.paddingBottom),
    start: readCssPixel(style.paddingBlockStart || style.paddingTop),
  };
}

export function getContentBlockPadding(spacer: HTMLElement | null): {
  start: number;
  end: number;
} {
  const content = spacer?.parentElement;
  if (!content) {
    return { end: 0, start: 0 };
  }
  return getBlockPadding(content);
}

export function getFlexGap(element: HTMLElement | null): number {
  if (!element) {
    return 0;
  }
  const style = window.getComputedStyle(element);
  const gap = style.rowGap === 'normal' ? style.gap : style.rowGap;
  return readCssPixel(gap);
}

function readCssPixel(value: string | undefined): number {
  if (!value) {
    return 0;
  }
  const parsed = Number.parseFloat(value);
  return Number.isFinite(parsed) ? parsed : 0;
}
