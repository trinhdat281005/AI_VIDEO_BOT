import React from 'react';
import { AbsoluteFill, Audio, interpolate, Sequence, useVideoConfig } from 'remotion';
import { TransitionPresentation, TransitionSeries, linearTiming } from '@remotion/transitions';
import { fade } from '@remotion/transitions/fade';
import { slide } from '@remotion/transitions/slide';
import { wipe } from '@remotion/transitions/wipe';
import { flip } from '@remotion/transitions/flip';
import { clockWipe } from '@remotion/transitions/clock-wipe';

import {
  ColorGradingConfig,
  RhythmVfxConfig,
  SceneItem,
  THEMES,
  TimelineProps,
  TransitionType,
  TypographyConfig,
} from './types';
import {
  CinematicSplitLayout,
  FullKenBurnsLayout,
  HeroTitleLayout,
  QuoteFocusLayout,
  resolveMediaSrc,
} from './components/SceneLayouts';
import { KaraokeSubtitle } from './components/KaraokeSubtitle';
import { CinematicOverlay } from './components/CinematicOverlay';
import { FlashCutOverlay, GlitchRgbLayer, ParticlesLayer } from './components/VfxLayers';

const TRANSITION_FRAMES = 14;

const renderTransitionPresentation = (
  type: TransitionType,
  width: number,
  height: number
): TransitionPresentation<Record<string, unknown>> => {
  switch (type) {
    case 'slide':
      return slide({ direction: 'from-right' }) as unknown as TransitionPresentation<Record<string, unknown>>;
    case 'wipe':
      return wipe({ direction: 'from-left' }) as unknown as TransitionPresentation<Record<string, unknown>>;
    case 'flip':
      return flip({ direction: 'from-right', perspective: 1400 }) as unknown as TransitionPresentation<Record<string, unknown>>;
    case 'clock_wipe':
      return clockWipe({ width, height }) as unknown as TransitionPresentation<Record<string, unknown>>;
    case 'fade':
    default:
      return fade() as unknown as TransitionPresentation<Record<string, unknown>>;
  }
};

const SceneWrapper: React.FC<{
  scene: SceneItem;
  sceneIndex: number;
  totalScenes: number;
  topic: string;
  palette: (typeof THEMES)['imperial_gold'];
  durationInFrames: number;
  rhythm: RhythmVfxConfig;
  grading: ColorGradingConfig;
  typography: TypographyConfig;
  sfxWhooshSrc?: string;
  sfxBoomSrc?: string;
  sfxGlitchSrc?: string;
}> = ({
  scene,
  sceneIndex,
  totalScenes,
  topic,
  palette,
  durationInFrames,
  rhythm,
  grading,
  typography,
  sfxWhooshSrc,
  sfxBoomSrc,
  sfxGlitchSrc,
}) => {
  const { width, height } = useVideoConfig();
  const isVertical = height > width;

  const audioSrc = resolveMediaSrc(scene.audio_src);
  const imgSrc = resolveMediaSrc(scene.image_src);
  const whooshUrl = resolveMediaSrc(sfxWhooshSrc);
  const boomUrl = resolveMediaSrc(sfxBoomSrc);
  const glitchUrl = resolveMediaSrc(sfxGlitchSrc);

  const renderLayout = () => {
    const common = {
      scene,
      palette,
      durationInFrames,
      rhythm,
      grading,
      isVertical,
    };
    switch (scene.layout) {
      case 'hero_title':
        return <HeroTitleLayout {...common} />;
      case 'cinematic_split':
        return <CinematicSplitLayout {...common} />;
      case 'quote_focus':
        return <QuoteFocusLayout {...common} />;
      case 'full_ken_burns':
      default:
        return <FullKenBurnsLayout {...common} />;
    }
  };

  return (
    <AbsoluteFill style={{ backgroundColor: palette.bg }}>
      {renderLayout()}

      <GlitchRgbLayer enabled={rhythm.glitch_rgb} imageSrc={imgSrc} bpm={rhythm.bpm} />

      <ParticlesLayer
        mode={grading.particles}
        palette={palette}
        width={width}
        height={height}
      />

      <FlashCutOverlay enabled={rhythm.flash_cut} accent={palette.accent} />

      <CinematicOverlay
        topic={topic}
        sceneIndex={sceneIndex}
        totalScenes={totalScenes}
        palette={palette}
        overallProgress={(sceneIndex + 1) / Math.max(totalScenes, 1)}
        vignette={grading.vignette}
        showHud={typography.show_hud}
        bpm={rhythm.bpm}
      />

      <KaraokeSubtitle
        text={scene.narration}
        keywords={scene.keywords}
        palette={palette}
        durationInFrames={durationInFrames}
        styleMode={typography.subtitle_style}
        highlightColor={typography.highlight_color}
        textAnimation={typography.text_animation}
        isVertical={isVertical}
      />

      {audioSrc && <Audio src={audioSrc} volume={1} />}
      {sceneIndex === 0 && boomUrl && <Audio src={boomUrl} volume={0.45} />}
      {sceneIndex > 0 && whooshUrl && <Audio src={whooshUrl} volume={0.35} />}
      {rhythm.glitch_rgb && glitchUrl && <Audio src={glitchUrl} volume={0.28} />}
    </AbsoluteFill>
  );
};

export const HistoriXVideo: React.FC<TimelineProps> = ({
  topic,
  theme = 'imperial_gold',
  rhythm_vfx,
  color_grading,
  typography,
  scenes = [],
  bgm_src,
  bgm_volume = 0.16,
  sfx_whoosh_src,
  sfx_boom_src,
  sfx_glitch_src,
}) => {
  const { fps, width, height } = useVideoConfig();
  const palette = THEMES[theme] || THEMES.imperial_gold;
  const bgmUrl = resolveMediaSrc(bgm_src);

  const safeRhythm: RhythmVfxConfig = rhythm_vfx || {
    pacing: 'beat_sync',
    bpm: 120,
    beat_pump: 0.45,
    shake_intensity: 'beat_shake',
    glitch_rgb: false,
    flash_cut: true,
  };
  const safeGrading: ColorGradingConfig = color_grading || {
    contrast: 1.1,
    saturation: 1.15,
    brightness: 0.92,
    vignette: 0.65,
    particles: 'gold_dust',
  };
  const safeTypography: TypographyConfig = typography || {
    subtitle_style: 'capcut_pop',
    highlight_color: palette.accent,
    text_animation: 'pop_scale',
    show_hud: true,
  };

  if (scenes.length === 0) {
    return (
      <AbsoluteFill
        style={{
          backgroundColor: palette.bg,
          alignItems: 'center',
          justifyContent: 'center',
          color: '#fff',
          fontSize: 40,
        }}
      >
        Sử Ký AI v3.0 — Đang chờ kịch bản...
      </AbsoluteFill>
    );
  }

  return (
    <AbsoluteFill style={{ backgroundColor: palette.bg }}>
      <TransitionSeries>
        {scenes.map((scene, index) => {
          const durationFrames = Math.max(Math.round((scene.duration_sec || 5) * fps), 60);
          const isLast = index === scenes.length - 1;

          return (
            <React.Fragment key={scene.id}>
              <TransitionSeries.Sequence durationInFrames={durationFrames}>
                <SceneWrapper
                  scene={scene}
                  sceneIndex={index}
                  totalScenes={scenes.length}
                  topic={topic}
                  palette={palette}
                  durationInFrames={durationFrames}
                  rhythm={safeRhythm}
                  grading={safeGrading}
                  typography={safeTypography}
                  sfxWhooshSrc={sfx_whoosh_src}
                  sfxBoomSrc={sfx_boom_src}
                  sfxGlitchSrc={sfx_glitch_src}
                />
              </TransitionSeries.Sequence>
              {!isLast && (
                <TransitionSeries.Transition
                  presentation={renderTransitionPresentation(
                    scene.transition || 'fade',
                    width,
                    height
                  )}
                  timing={linearTiming({ durationInFrames: TRANSITION_FRAMES })}
                />
              )}
            </React.Fragment>
          );
        })}
      </TransitionSeries>

      {bgmUrl && (
        <Sequence from={0}>
          <Audio
            src={bgmUrl}
            volume={(f) =>
              interpolate(f, [0, 24], [0, bgm_volume], { extrapolateRight: 'clamp' })
            }
            loop
          />
        </Sequence>
      )}
    </AbsoluteFill>
  );
};
