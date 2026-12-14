import React from 'react';
import { Composition } from 'remotion';
import { HistoriXVideo } from './HistoriXVideo';
import { AspectRatio, TimelineProps } from './types';

const DEFAULT_FPS = 30;
const TRANSITION_FRAMES = 14;

const getDimensions = (aspect?: AspectRatio): { width: number; height: number } => {
  if (aspect === '9:16') return { width: 1080, height: 1920 };
  if (aspect === '1:1') return { width: 1080, height: 1080 };
  return { width: 1920, height: 1080 };
};

export const defaultProps: TimelineProps = {
  title: 'Sử Ký AI v3.0 — Studio',
  subtitle: 'CapCut Motion + AI Director',
  topic: 'Đinh Tiên Hoàng',
  theme: 'imperial_gold',
  aspect_ratio: '16:9',
  fps: DEFAULT_FPS,
  rhythm_vfx: {
    pacing: 'beat_sync',
    bpm: 124,
    beat_pump: 0.55,
    shake_intensity: 'beat_shake',
    glitch_rgb: false,
    flash_cut: true,
  },
  color_grading: {
    contrast: 1.1,
    saturation: 1.15,
    brightness: 0.92,
    vignette: 0.65,
    particles: 'gold_dust',
  },
  typography: {
    subtitle_style: 'capcut_pop',
    highlight_color: '#fbbf24',
    text_animation: 'pop_scale',
    show_hud: true,
  },
  scenes: [
    {
      id: 1,
      narration: 'Năm 968, Đinh Bộ Lĩnh dẹp loạn mười hai sứ quân, thống nhất giang sơn.',
      headline: 'Dẹp Loạn 12 Sứ Quân',
      year_badge: 'NĂM 968 SCN',
      key_fact: 'Lập nên nước Đại Cồ Việt — nhà nước phong kiến tập quyền đầu tiên.',
      keywords: ['Đinh Bộ Lĩnh', 'thống nhất', 'Đại Cồ Việt'],
      layout: 'hero_title',
      motion: 'whip_pan',
      transition: 'flip',
      image_src: '',
      duration_sec: 5,
    },
  ],
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition<any, TimelineProps>
        id="HistoriXVideo"
        component={HistoriXVideo}
        durationInFrames={150}
        fps={DEFAULT_FPS}
        width={1920}
        height={1080}
        defaultProps={defaultProps}
        calculateMetadata={({ props }) => {
          const fps = Number(props.fps) || DEFAULT_FPS;
          const scenes = Array.isArray(props.scenes) ? props.scenes : [];
          const { width, height } = getDimensions(props.aspect_ratio);
          const totalSceneFrames = scenes.reduce(
            (acc, s) => acc + Math.max(Math.round((Number(s.duration_sec) || 5) * fps), 60),
            0
          );
          const transitionOverlap = Math.max(scenes.length - 1, 0) * TRANSITION_FRAMES;
          return {
            durationInFrames: Math.max(totalSceneFrames - transitionOverlap, 60),
            fps,
            width,
            height,
          };
        }}
      />
    </>
  );
};
