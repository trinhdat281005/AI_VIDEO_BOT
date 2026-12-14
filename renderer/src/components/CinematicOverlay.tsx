import React from 'react';
import { interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { ThemePalette } from '../types';
import { useBeatPulse } from './VfxLayers';

interface CinematicOverlayProps {
  topic: string;
  sceneIndex: number;
  totalScenes: number;
  palette: ThemePalette;
  overallProgress: number;
  vignette: number;
  showHud: boolean;
  bpm: number;
}

/**
 * Khung điện ảnh: Vignette, Header HUD + Sóng âm thanh Equalizer theo BPM, và Thanh tiến độ.
 */
export const CinematicOverlay: React.FC<CinematicOverlayProps> = ({
  topic,
  sceneIndex,
  totalScenes,
  palette,
  overallProgress,
  vignette,
  showHud,
  bpm,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const beat = useBeatPulse(frame, fps, bpm);
  const pulse = interpolate(Math.sin(frame * 0.08), [-1, 1], [0.55, 1]);

  const vigOpacity = Math.min(Math.max(vignette ?? 0.65, 0), 1);

  return (
    <>
      {vigOpacity > 0 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background: `radial-gradient(circle at center, transparent 42%, rgba(0, 0, 0, ${(0.85 * vigOpacity).toFixed(2)}) 100%)`,
            pointerEvents: 'none',
            zIndex: 18,
          }}
        />
      )}

      {showHud && (
        <div
          style={{
            position: 'absolute',
            top: 0,
            left: 0,
            right: 0,
            height: 54,
            background: 'linear-gradient(180deg, rgba(4,6,12,0.92) 0%, rgba(4,6,12,0.45) 100%)',
            borderBottom: `1px solid ${palette.accentSoft}`,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '0 36px',
            zIndex: 35,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <span
              style={{
                width: 9,
                height: 9,
                borderRadius: '50%',
                backgroundColor: palette.accent,
                boxShadow: `0 0 12px ${palette.accent}`,
                opacity: pulse,
              }}
            />
            <span
              style={{
                fontFamily: '"Segoe UI", Arial, sans-serif',
                fontSize: 15,
                fontWeight: 700,
                letterSpacing: '0.14em',
                textTransform: 'uppercase',
                color: palette.textMuted,
              }}
            >
              SỬ KÝ AI • {topic}
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
            <div style={{ display: 'flex', alignItems: 'flex-end', gap: 3, height: 18 }}>
              {[0, 1, 2, 3, 4].map((b) => {
                const h = 5 + Math.abs(Math.sin(frame * 0.25 + b * 1.1)) * 8 + beat * 7;
                return (
                  <div
                    key={b}
                    style={{
                      width: 3,
                      height: Math.min(h, 18),
                      borderRadius: 2,
                      backgroundColor: palette.accent,
                      opacity: 0.85,
                    }}
                  />
                );
              })}
            </div>

            <div
              style={{
                fontFamily: 'monospace',
                fontSize: 14,
                fontWeight: 700,
                color: palette.accent,
                letterSpacing: '0.12em',
              }}
            >
              {String(sceneIndex + 1).padStart(2, '0')} / {String(totalScenes).padStart(2, '0')}
            </div>
          </div>
        </div>
      )}

      {showHud && (
        <div
          style={{
            position: 'absolute',
            bottom: 0,
            left: 0,
            right: 0,
            height: 6,
            backgroundColor: 'rgba(255, 255, 255, 0.08)',
            zIndex: 50,
          }}
        >
          <div
            style={{
              height: '100%',
              width: `${Math.min(Math.max(overallProgress * 100, 0), 100)}%`,
              background: `linear-gradient(90deg, ${palette.accent}, #fde047)`,
              boxShadow: `0 0 14px ${palette.glow}`,
            }}
          />
        </div>
      )}
    </>
  );
};
