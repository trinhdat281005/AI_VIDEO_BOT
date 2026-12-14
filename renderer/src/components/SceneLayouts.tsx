import React from 'react';
import {
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {
  ColorGradingConfig,
  MotionType,
  RhythmVfxConfig,
  SceneItem,
  ThemePalette,
} from '../types';
import { applyBeatAndShakeStyle, buildColorFilterStyle } from './VfxLayers';

export const resolveMediaSrc = (src?: string): string => {
  if (!src) return '';
  if (src.startsWith('http://') || src.startsWith('https://') || src.startsWith('data:')) {
    return src;
  }
  return staticFile(src.replace(/^\/+/, ''));
};

const getBaseMotionTransform = (
  motion: MotionType,
  frame: number,
  durationInFrames: number
): string => {
  const t = Math.min(Math.max(frame / Math.max(durationInFrames, 1), 0), 1);
  switch (motion) {
    case 'zoom_out': {
      const scale = interpolate(t, [0, 1], [1.22, 1.02]);
      return `scale(${scale.toFixed(4)})`;
    }
    case 'pan_left': {
      const tx = interpolate(t, [0, 1], [42, -42]);
      return `scale(1.14) translateX(${tx.toFixed(1)}px)`;
    }
    case 'pan_right': {
      const tx = interpolate(t, [0, 1], [-42, 42]);
      return `scale(1.14) translateX(${tx.toFixed(1)}px)`;
    }
    case 'whip_pan': {
      const whip = frame < 10 ? interpolate(frame, [0, 10], [-220, 0]) : interpolate(t, [0, 1], [0, 28]);
      return `scale(1.18) translateX(${whip.toFixed(1)}px)`;
    }
    case 'zoom_in':
    default: {
      const scale = interpolate(t, [0, 1], [1.02, 1.22]);
      return `scale(${scale.toFixed(4)})`;
    }
  }
};

const KineticHeadline: React.FC<{
  text: string;
  fontSize: number;
  color: string;
  align?: 'center' | 'left';
}> = ({ text, fontSize, color, align = 'center' }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const words = text.trim().split(/\s+/).filter(Boolean);

  return (
    <div
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        justifyContent: align === 'center' ? 'center' : 'flex-start',
        gap: '6px 14px',
      }}
    >
      {words.map((w, idx) => {
        const sp = spring({
          frame: frame - (6 + idx * 3),
          fps,
          config: { damping: 14, stiffness: 150 },
        });
        return (
          <span
            key={idx}
            style={{
              display: 'inline-block',
              fontFamily: '"Segoe UI", "Inter", Arial, sans-serif',
              fontSize,
              fontWeight: 900,
              lineHeight: 1.15,
              color,
              opacity: sp,
              transform: `translateY(${interpolate(sp, [0, 1], [28, 0])}px) scale(${interpolate(sp, [0, 1], [0.88, 1])})`,
              textShadow: '0 8px 30px rgba(0,0,0,0.88)',
            }}
          >
            {w}
          </span>
        );
      })}
    </div>
  );
};

interface LayoutProps {
  scene: SceneItem;
  palette: ThemePalette;
  durationInFrames: number;
  rhythm: RhythmVfxConfig;
  grading: ColorGradingConfig;
  isVertical: boolean;
}

export const HeroTitleLayout: React.FC<LayoutProps> = ({
  scene,
  palette,
  durationInFrames,
  rhythm,
  grading,
  isVertical,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const imgSrc = resolveMediaSrc(scene.image_src);
  const baseTransform = getBaseMotionTransform(scene.motion, frame, durationInFrames);
  const transform = applyBeatAndShakeStyle(baseTransform, frame, fps, rhythm);
  const filterCss = `${buildColorFilterStyle(grading)} brightness(0.5)`;

  const badgeSpring = spring({ frame: frame - 3, fps, config: { damping: 14, stiffness: 140 } });
  const lineWidth = interpolate(spring({ frame: frame - 14, fps }), [0, 1], [0, isVertical ? 240 : 360]);

  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', backgroundColor: palette.bg }}>
      {imgSrc && (
        <Img
          src={imgSrc}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            transform,
            filter: filterCss,
          }}
        />
      )}

      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'linear-gradient(180deg, rgba(6,10,18,0.65) 0%, rgba(6,10,18,0.25) 45%, rgba(6,10,18,0.92) 100%)',
        }}
      />

      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: isVertical ? '0 64px 200px 64px' : '0 140px 140px 140px',
          textAlign: 'center',
          zIndex: 25,
        }}
      >
        {scene.year_badge && (
          <div
            style={{
              opacity: badgeSpring,
              transform: `translateY(${interpolate(badgeSpring, [0, 1], [-24, 0])}px)`,
              backgroundColor: palette.accentSoft,
              border: `1.5px solid ${palette.accent}`,
              color: palette.accent,
              padding: '8px 26px',
              borderRadius: 999,
              fontSize: isVertical ? 20 : 22,
              fontWeight: 800,
              letterSpacing: '0.18em',
              textTransform: 'uppercase',
              marginBottom: 24,
              boxShadow: `0 0 28px ${palette.glow}`,
            }}
          >
            {scene.year_badge}
          </div>
        )}

        <KineticHeadline
          text={scene.headline}
          fontSize={isVertical ? 60 : 76}
          color="#ffffff"
          align="center"
        />

        <div
          style={{
            width: lineWidth,
            height: 5,
            marginTop: 26,
            borderRadius: 999,
            background: `linear-gradient(90deg, transparent, ${palette.accent}, transparent)`,
            boxShadow: `0 0 18px ${palette.glow}`,
          }}
        />
      </div>
    </div>
  );
};

export const CinematicSplitLayout: React.FC<LayoutProps> = ({
  scene,
  palette,
  durationInFrames,
  rhythm,
  grading,
  isVertical,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const imgSrc = resolveMediaSrc(scene.image_src);
  const baseTransform = getBaseMotionTransform(scene.motion, frame, durationInFrames);
  const transform = applyBeatAndShakeStyle(baseTransform, frame, fps, rhythm);
  const filterCss = buildColorFilterStyle(grading);

  const cardSpring = spring({ frame: frame - 3, fps, config: { damping: 14, stiffness: 120 } });
  const textSpring = spring({ frame: frame - 8, fps, config: { damping: 16, stiffness: 130 } });

  const floatY = Math.sin(frame * 0.06) * 8;
  const tiltY = Math.cos(frame * 0.04) * 3.5;
  const isOdd = scene.id % 2 === 1;

  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', backgroundColor: palette.bg }}>
      {imgSrc && (
        <Img
          src={imgSrc}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            filter: 'blur(38px) brightness(0.28) saturate(1.3)',
            transform: 'scale(1.2)',
          }}
        />
      )}

      <div
        style={{
          position: 'absolute',
          inset: 0,
          padding: isVertical ? '95px 52px 340px 52px' : '85px 86px 190px 86px',
          display: 'flex',
          flexDirection: isVertical ? 'column' : isOdd ? 'row' : 'row-reverse',
          alignItems: 'center',
          gap: isVertical ? 32 : 58,
          zIndex: 25,
        }}
      >
        <div
          style={{
            flex: 1.15,
            width: isVertical ? '100%' : undefined,
            height: '100%',
            borderRadius: 28,
            overflow: 'hidden',
            border: `2px solid ${palette.accent}`,
            boxShadow: `0 25px 60px rgba(0,0,0,0.85), 0 0 36px ${palette.accentSoft}`,
            opacity: cardSpring,
            transform: `perspective(1200px) rotateY(${tiltY.toFixed(2)}deg) translateY(${floatY.toFixed(1)}px) translateX(${interpolate(cardSpring, [0, 1], [isOdd ? -60 : 60, 0])}px)`,
            backgroundColor: '#050811',
          }}
        >
          {imgSrc && (
            <Img
              src={imgSrc}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                transform,
                filter: filterCss,
              }}
            />
          )}
        </div>

        <div
          style={{
            flex: isVertical ? 0.75 : 0.85,
            width: isVertical ? '100%' : undefined,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'center',
            gap: 16,
            opacity: textSpring,
            transform: `translateX(${interpolate(textSpring, [0, 1], [isOdd ? 50 : -50, 0])}px)`,
          }}
        >
          {scene.year_badge && (
            <div>
              <span
                style={{
                  backgroundColor: palette.accent,
                  color: '#050811',
                  padding: '6px 18px',
                  borderRadius: 8,
                  fontSize: isVertical ? 18 : 20,
                  fontWeight: 900,
                  letterSpacing: '0.1em',
                  textTransform: 'uppercase',
                }}
              >
                {scene.year_badge}
              </span>
            </div>
          )}

          <KineticHeadline
            text={scene.headline}
            fontSize={isVertical ? 40 : 48}
            color={palette.textPrimary}
            align="left"
          />

          {scene.key_fact && !isVertical && (
            <div
              style={{
                backgroundColor: palette.surface,
                borderLeft: `4px solid ${palette.accent}`,
                padding: '16px 22px',
                borderRadius: '0 14px 14px 0',
                fontSize: 22,
                lineHeight: 1.45,
                color: palette.textMuted,
                boxShadow: '0 10px 30px rgba(0,0,0,0.45)',
              }}
            >
              {scene.key_fact}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export const FullKenBurnsLayout: React.FC<LayoutProps> = ({
  scene,
  palette,
  durationInFrames,
  rhythm,
  grading,
  isVertical,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const imgSrc = resolveMediaSrc(scene.image_src);
  const baseTransform = getBaseMotionTransform(scene.motion, frame, durationInFrames);
  const transform = applyBeatAndShakeStyle(baseTransform, frame, fps, rhythm);
  const filterCss = buildColorFilterStyle(grading);

  const lowerThird = spring({ frame: frame - 5, fps, config: { damping: 14, stiffness: 140 } });

  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', backgroundColor: palette.bg }}>
      {imgSrc && (
        <Img
          src={imgSrc}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            transform,
            filter: filterCss,
          }}
        />
      )}

      <div
        style={{
          position: 'absolute',
          left: 0,
          right: 0,
          bottom: 0,
          height: '45%',
          background: 'linear-gradient(180deg, transparent 0%, rgba(5,8,16,0.92) 100%)',
        }}
      />

      <div
        style={{
          position: 'absolute',
          top: isVertical ? 90 : 88,
          left: isVertical ? 40 : 60,
          right: isVertical ? 40 : undefined,
          zIndex: 25,
          opacity: lowerThird,
          transform: `translateX(${interpolate(lowerThird, [0, 1], [-45, 0])}px)`,
          display: 'flex',
          flexDirection: 'column',
          gap: 6,
          backgroundColor: 'rgba(6, 10, 18, 0.80)',
          backdropFilter: 'blur(10px)',
          borderLeft: `5px solid ${palette.accent}`,
          borderRadius: '0 14px 14px 0',
          padding: '14px 26px',
          maxWidth: isVertical ? 960 : 760,
          boxShadow: '0 12px 32px rgba(0,0,0,0.65)',
        }}
      >
        {scene.year_badge && (
          <span
            style={{
              fontSize: 16,
              fontWeight: 800,
              color: palette.accent,
              letterSpacing: '0.15em',
              textTransform: 'uppercase',
            }}
          >
            {scene.year_badge}
          </span>
        )}
        <span
          style={{
            fontFamily: '"Segoe UI", Arial, sans-serif',
            fontSize: isVertical ? 28 : 32,
            fontWeight: 800,
            color: '#ffffff',
            lineHeight: 1.25,
          }}
        >
          {scene.headline}
        </span>
      </div>
    </div>
  );
};

export const QuoteFocusLayout: React.FC<LayoutProps> = ({
  scene,
  palette,
  durationInFrames,
  rhythm,
  grading,
  isVertical,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const imgSrc = resolveMediaSrc(scene.image_src);
  const baseTransform = getBaseMotionTransform(scene.motion, frame, durationInFrames);
  const transform = applyBeatAndShakeStyle(baseTransform, frame, fps, rhythm);
  const filterCss = `${buildColorFilterStyle(grading)} blur(6px) brightness(0.36)`;
  const pop = spring({ frame: frame - 4, fps, config: { damping: 15, stiffness: 120 } });

  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', backgroundColor: palette.bg }}>
      {imgSrc && (
        <Img
          src={imgSrc}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            transform,
            filter: filterCss,
          }}
        />
      )}

      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: isVertical ? '0 64px 240px 64px' : '0 160px 150px 160px',
          textAlign: 'center',
          zIndex: 25,
          opacity: pop,
        }}
      >
        <div
          style={{
            fontSize: isVertical ? 72 : 90,
            lineHeight: 0.6,
            color: palette.accent,
            opacity: 0.8,
            marginBottom: 18,
            fontFamily: 'Georgia, serif',
          }}
        >
          “
        </div>
        <KineticHeadline
          text={scene.headline}
          fontSize={isVertical ? 44 : 52}
          color="#ffffff"
          align="center"
        />
        {scene.key_fact && (
          <p
            style={{
              marginTop: 22,
              fontSize: isVertical ? 22 : 25,
              color: palette.accent,
              fontWeight: 600,
              lineHeight: 1.4,
            }}
          >
            {scene.key_fact}
          </p>
        )}
      </div>
    </div>
  );
};
