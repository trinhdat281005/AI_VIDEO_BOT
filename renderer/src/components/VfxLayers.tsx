import React from 'react';
import { Img, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import {
  ColorGradingConfig,
  ParticlesMode,
  RhythmVfxConfig,
  ShakeIntensity,
  ThemePalette,
} from '../types';

/**
 * Tính xung nhịp 0..1 theo BPM (đỉnh = 1 đúng nhịp trống, giảm dần nhanh).
 */
export const useBeatPulse = (frame: number, fps: number, bpm: number): number => {
  const safeBpm = Math.max(bpm || 120, 40);
  const framesPerBeat = (60 / safeBpm) * fps;
  const beatPhase = (frame % framesPerBeat) / framesPerBeat;
  return Math.exp(-beatPhase * 6.5);
};

/**
 * Tính hiệu ứng rung/giật camera kiểu CapCut (micro handheld, beat shake, impact hit).
 */
export const getCameraShake = (
  frame: number,
  fps: number,
  bpm: number,
  intensity: ShakeIntensity
): { x: number; y: number; rot: number } => {
  if (intensity === 'none') return { x: 0, y: 0, rot: 0 };

  const beatPulse = useBeatPulse(frame, fps, bpm);
  const entryImpact = Math.exp(-frame * 0.28);

  let amp = 0;
  if (intensity === 'micro_handheld') {
    amp = 3.5;
  } else if (intensity === 'impact_hit') {
    amp = 18 * entryImpact;
  } else if (intensity === 'beat_shake') {
    amp = 14 * beatPulse + 16 * entryImpact;
  }

  const x = Math.sin(frame * 1.9) * amp + Math.cos(frame * 3.1) * (amp * 0.45);
  const y = Math.cos(frame * 2.3) * amp + Math.sin(frame * 2.7) * (amp * 0.45);
  const rot = Math.sin(frame * 2.1) * (amp * 0.08);
  return { x, y, rot };
};

/**
 * Chớp sáng (Flash Cut) đầu cảnh khi chuyển đoạn giật kiểu CapCut.
 */
export const FlashCutOverlay: React.FC<{ enabled: boolean; accent: string }> = ({
  enabled,
  accent,
}) => {
  const frame = useCurrentFrame();
  if (!enabled || frame > 8) return null;

  const opacity = interpolate(frame, [0, 2, 8], [0.88, 0.55, 0], {
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        background: `radial-gradient(circle, #ffffff 10%, ${accent} 90%)`,
        opacity,
        pointerEvents: 'none',
        zIndex: 60,
        mixBlendMode: 'screen',
      }}
    />
  );
};

/**
 * Tách màu RGB Glitch + vệt nhiễu khi vào cảnh hoặc tại điểm nhịp mạnh.
 */
export const GlitchRgbLayer: React.FC<{
  enabled: boolean;
  imageSrc: string;
  bpm: number;
}> = ({ enabled, imageSrc, bpm }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (!enabled || !imageSrc) return null;

  const framesPerBeat = (60 / Math.max(bpm || 120, 40)) * fps;
  const beatMod = frame % Math.max(Math.round(framesPerBeat * 2), 12);
  const isGlitchActive = frame < 9 || beatMod < 4;
  if (!isGlitchActive) return null;

  const shift = (frame % 3 === 0 ? 1 : -1) * (frame < 9 ? 14 : 9);

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        pointerEvents: 'none',
        zIndex: 28,
        overflow: 'hidden',
        opacity: 0.42,
      }}
    >
      <Img
        src={imageSrc}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          transform: `translateX(${shift}px) scale(1.03)`,
          filter: 'hue-rotate(120deg) saturate(2.5)',
          mixBlendMode: 'screen',
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: 0,
          right: 0,
          top: `${(frame * 37) % 85}%`,
          height: 18,
          background: 'rgba(255,255,255,0.22)',
          transform: `translateX(${-shift * 1.5}px)`,
        }}
      />
    </div>
  );
};

/**
 * Hạt bụi vàng, tàn lửa bay, nhiễu phim hoặc vệt sáng quét liên tục.
 */
export const ParticlesLayer: React.FC<{
  mode: ParticlesMode;
  palette: ThemePalette;
  width: number;
  height: number;
}> = ({ mode, palette, width, height }) => {
  const frame = useCurrentFrame();
  if (mode === 'none') return null;

  if (mode === 'light_sweep') {
    const sweepX = ((frame * 14) % (width + 600)) - 300;
    return (
      <div
        style={{
          position: 'absolute',
          inset: 0,
          pointerEvents: 'none',
          zIndex: 26,
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            position: 'absolute',
            top: -100,
            bottom: -100,
            left: sweepX,
            width: 260,
            background: `linear-gradient(90deg, transparent, ${palette.accentSoft}, transparent)`,
            transform: 'rotate(18deg)',
            filter: 'blur(24px)',
          }}
        />
      </div>
    );
  }

  if (mode === 'film_grain') {
    const offsetX = (frame * 53) % 40;
    const offsetY = (frame * 71) % 40;
    return (
      <div
        style={{
          position: 'absolute',
          inset: -40,
          pointerEvents: 'none',
          zIndex: 27,
          opacity: 0.14,
          backgroundImage:
            'radial-gradient(rgba(255,255,255,0.45) 1px, transparent 0), radial-gradient(rgba(255,200,120,0.3) 1px, transparent 0)',
          backgroundSize: '24px 24px',
          backgroundPosition: `${offsetX}px ${offsetY}px`,
        }}
      />
    );
  }

  // gold_dust hoặc fire_embers
  const isFire = mode === 'fire_embers';
  const count = 22;
  const particles = Array.from({ length: count }, (_, idx) => {
    const seed = (idx + 1) * 137.5;
    const speedY = isFire ? 3.2 + (idx % 5) * 0.9 : 1.4 + (idx % 4) * 0.6;
    const x = ((seed * 19 + Math.sin(frame * 0.03 + idx) * 45) % width + width) % width;
    const y = (((height - ((frame * speedY + seed * 11) % (height + 120))) % (height + 120)) + (height + 120)) % (height + 120) - 60;
    const size = isFire ? 4 + (idx % 5) * 2.2 : 3 + (idx % 4) * 2;
    const alpha = 0.35 + 0.5 * Math.abs(Math.sin(frame * 0.06 + idx));
    const color = isFire
      ? idx % 2 === 0
        ? '#f97316'
        : '#facc15'
      : palette.accent;

    return (
      <div
        key={idx}
        style={{
          position: 'absolute',
          left: x,
          top: y,
          width: size,
          height: size,
          borderRadius: '50%',
          backgroundColor: color,
          boxShadow: `0 0 ${size * 3}px ${color}`,
          opacity: alpha,
        }}
      />
    );
  });

  return (
    <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: 26, overflow: 'hidden' }}>
      {particles}
    </div>
  );
};

export const buildColorFilterStyle = (grading: ColorGradingConfig): string => {
  const c = grading?.contrast ?? 1.08;
  const s = grading?.saturation ?? 1.12;
  const b = grading?.brightness ?? 0.92;
  return `contrast(${c}) saturate(${s}) brightness(${b})`;
};

export const applyBeatAndShakeStyle = (
  baseTransform: string,
  frame: number,
  fps: number,
  rhythm: RhythmVfxConfig
): string => {
  const beatPulse = useBeatPulse(frame, fps, rhythm.bpm || 120);
  const pumpScale = 1 + beatPulse * (rhythm.beat_pump || 0) * 0.1;
  const shake = getCameraShake(frame, fps, rhythm.bpm || 120, rhythm.shake_intensity);
  return `${baseTransform} scale(${pumpScale.toFixed(4)}) translate(${shake.x.toFixed(1)}px, ${shake.y.toFixed(1)}px) rotate(${shake.rot.toFixed(2)}deg)`;
};
