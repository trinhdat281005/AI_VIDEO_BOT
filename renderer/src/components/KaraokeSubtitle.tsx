import React from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { SubtitleStyle, TextAnimation, ThemePalette } from '../types';

interface KaraokeSubtitleProps {
  text: string;
  keywords?: string[];
  palette: ThemePalette;
  durationInFrames: number;
  styleMode: SubtitleStyle;
  highlightColor: string;
  textAnimation: TextAnimation;
  isVertical: boolean;
}

/**
 * Hiển thị phụ đề: CapCut Pop (cụm 3-5 từ nảy bật), Karaoke từng từ, hoặc Classic Box.
 */
export const KaraokeSubtitle: React.FC<KaraokeSubtitleProps> = ({
  text,
  keywords = [],
  palette,
  durationInFrames,
  styleMode,
  highlightColor,
  textAnimation,
  isVertical,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  if (styleMode === 'none') return null;

  const words = text.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return null;

  const activeFrames = Math.max(durationInFrames - 10, 15);
  const progress = Math.min(Math.max((frame - 3) / activeFrames, 0), 1);
  const activeWordIdx = Math.min(Math.floor(progress * words.length), words.length - 1);

  const isCapCut = styleMode === 'capcut_pop';
  const chunkSize = isCapCut ? (isVertical ? 4 : 5) : isVertical ? 6 : 11;
  const currentChunkIdx = Math.floor(activeWordIdx / chunkSize);
  const startWord = currentChunkIdx * chunkSize;
  const endWord = Math.min(startWord + chunkSize, words.length);
  const visibleWords = words.slice(startWord, endWord);

  const chunkDuration = Math.max(Math.floor(activeFrames / Math.ceil(words.length / chunkSize)), 8);
  const frameInChunk = frame % chunkDuration;

  const entrySpring = spring({
    frame: frameInChunk,
    fps,
    config: { damping: 12, stiffness: 220 },
  });

  const normalizedKeywords = keywords.map((k) => k.toLowerCase().trim());
  const accentClr = highlightColor || palette.accent;

  const opacity = interpolate(frame, [0, 5, durationInFrames - 5, durationInFrames], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  let animTransform = 'translateY(0px) scale(1)';
  if (textAnimation === 'pop_scale') {
    const sc = interpolate(entrySpring, [0, 1], [0.84, 1]);
    animTransform = `scale(${sc})`;
  } else if (textAnimation === 'slide_up') {
    const ty = interpolate(entrySpring, [0, 1], [22, 0]);
    animTransform = `translateY(${ty}px)`;
  } else if (textAnimation === 'shake_emphasis') {
    const jitter = frameInChunk < 6 ? Math.sin(frameInChunk * 3.5) * 5 : 0;
    animTransform = `translateX(${jitter}px) scale(${interpolate(entrySpring, [0, 1], [0.9, 1])})`;
  }

  if (isCapCut) {
    return (
      <div
        style={{
          position: 'absolute',
          bottom: isVertical ? 220 : 72,
          left: isVertical ? 64 : 140,
          right: isVertical ? 64 : 140,
          display: 'flex',
          justifyContent: 'center',
          zIndex: 45,
          opacity,
          transform: animTransform,
        }}
      >
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'center',
            gap: isVertical ? '8px 14px' : '10px 16px',
            textAlign: 'center',
          }}
        >
          {visibleWords.map((word, idx) => {
            const globalIdx = startWord + idx;
            const isCurrent = globalIdx === activeWordIdx;
            const cleanWord = word.replace(/[.,!?;:"'()]/g, '').toLowerCase();
            const isKeyword = normalizedKeywords.some((kw) => kw && cleanWord.includes(kw));

            return (
              <span
                key={`${globalIdx}-${word}`}
                style={{
                  fontFamily: '"Segoe UI", "Inter", Arial, sans-serif',
                  fontSize: isVertical ? 54 : 58,
                  fontWeight: 900,
                  textTransform: 'uppercase',
                  lineHeight: 1.2,
                  color: isCurrent ? accentClr : isKeyword ? '#fde047' : '#ffffff',
                  WebkitTextStroke: '2.5px #05070e',
                  textShadow: isCurrent
                    ? `0 0 26px ${accentClr}, 0 6px 14px rgba(0,0,0,0.95)`
                    : '0 6px 14px rgba(0,0,0,0.95)',
                  transform: isCurrent ? 'scale(1.14) translateY(-4px)' : 'scale(1)',
                  display: 'inline-block',
                }}
              >
                {word}
              </span>
            );
          })}
        </div>
      </div>
    );
  }

  return (
    <div
      style={{
        position: 'absolute',
        bottom: isVertical ? 180 : 58,
        left: isVertical ? 52 : 110,
        right: isVertical ? 52 : 110,
        display: 'flex',
        justifyContent: 'center',
        zIndex: 45,
        opacity,
        transform: animTransform,
      }}
    >
      <div
        style={{
          background: 'rgba(6, 10, 18, 0.80)',
          backdropFilter: 'blur(12px)',
          border: `1.5px solid ${palette.accentSoft}`,
          boxShadow: `0 16px 40px rgba(0,0,0,0.7), 0 0 24px ${palette.accentSoft}`,
          borderRadius: 18,
          padding: isVertical ? '14px 22px' : '16px 32px',
          maxWidth: 1420,
          textAlign: 'center',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          gap: '8px 12px',
        }}
      >
        {visibleWords.map((word, idx) => {
          const globalIdx = startWord + idx;
          const isSpoken = styleMode === 'classic_box' ? true : globalIdx <= activeWordIdx;
          const isCurrent = styleMode === 'karaoke' && globalIdx === activeWordIdx;
          const cleanWord = word.replace(/[.,!?;:"'()]/g, '').toLowerCase();
          const isKeyword = normalizedKeywords.some((kw) => kw && cleanWord.includes(kw));

          return (
            <span
              key={`${globalIdx}-${word}`}
              style={{
                fontFamily: '"Segoe UI", "Inter", Arial, sans-serif',
                fontSize: isVertical ? 34 : 38,
                fontWeight: isCurrent || isKeyword ? 800 : 600,
                lineHeight: 1.35,
                color: isCurrent
                  ? accentClr
                  : isKeyword && isSpoken
                  ? '#fde68a'
                  : isSpoken
                  ? '#ffffff'
                  : 'rgba(226, 232, 240, 0.45)',
                textShadow: isCurrent
                  ? `0 0 18px ${palette.glow}, 0 2px 6px rgba(0,0,0,0.9)`
                  : '0 2px 6px rgba(0,0,0,0.85)',
                transform: isCurrent ? 'scale(1.07)' : 'scale(1)',
                display: 'inline-block',
              }}
            >
              {word}
            </span>
          );
        })}
      </div>
    </div>
  );
};
