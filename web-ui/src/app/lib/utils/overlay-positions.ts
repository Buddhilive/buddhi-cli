import { type ConnectedPosition } from '@angular/cdk/overlay';

export type OverlaySide = 'top' | 'right' | 'bottom' | 'left';
export type OverlayAlign = 'start' | 'center' | 'end';

function toHorizontalAlign(align: OverlayAlign): 'start' | 'center' | 'end' {
  return align;
}

function toVerticalAlign(align: OverlayAlign): 'top' | 'center' | 'bottom' {
  if (align === 'start') return 'top';
  if (align === 'end') return 'bottom';
  return 'center';
}

function positionFor(side: OverlaySide, align: OverlayAlign, offset: number): ConnectedPosition {
  switch (side) {
    case 'top': {
      const h = toHorizontalAlign(align);
      return {
        originX: h,
        originY: 'top',
        overlayX: h,
        overlayY: 'bottom',
        offsetY: -offset,
      };
    }
    case 'bottom': {
      const h = toHorizontalAlign(align);
      return {
        originX: h,
        originY: 'bottom',
        overlayX: h,
        overlayY: 'top',
        offsetY: offset,
      };
    }
    case 'left': {
      const v = toVerticalAlign(align);
      return {
        originX: 'start',
        originY: v,
        overlayX: 'end',
        overlayY: v,
        offsetX: -offset,
      };
    }
    case 'right': {
      const v = toVerticalAlign(align);
      return {
        originX: 'end',
        originY: v,
        overlayX: 'start',
        overlayY: v,
        offsetX: offset,
      };
    }
  }
}

const OPPOSITE_SIDE: Record<OverlaySide, OverlaySide> = {
  top: 'bottom',
  bottom: 'top',
  left: 'right',
  right: 'left',
};

/**
 * Builds CDK `ConnectedPosition[]` ordered by preferred `side`, `align`, and `sideOffset`
 * with automatic collision flip fallbacks.
 */
export function buildConnectedPositions(
  side: OverlaySide = 'bottom',
  align: OverlayAlign = 'center',
  sideOffset = 4,
): ConnectedPosition[] {
  const opposite = OPPOSITE_SIDE[side];
  return [
    positionFor(side, align, sideOffset),
    positionFor(opposite, align, sideOffset),
    positionFor(side, 'center', sideOffset),
    positionFor(opposite, 'center', sideOffset),
  ];
}
