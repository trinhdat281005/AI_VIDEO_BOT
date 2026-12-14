export type ThemeName =
  | 'imperial_gold'
  | 'crimson_battle'
  | 'ancient_jade'
  | 'cyber_neon'
  | 'film_vintage';

export type AspectRatio = '16:9' | '9:16' | '1:1';

export type LayoutType =
  | 'hero_title'
  | 'cinematic_split'
  | 'full_ken_burns'
  | 'quote_focus';

export type MotionType =
  | 'zoom_in'
  | 'zoom_out'
  | 'pan_left'
  | 'pan_right'
  | 'whip_pan';

export type TransitionType = 'fade' | 'slide' | 'wipe' | 'flip' | 'clock_wipe';

export type ShakeIntensity = 'none' | 'micro_handheld' | 'beat_shake' | 'impact_hit';
export type ParticlesMode = 'none' | 'gold_dust' | 'fire_embers' | 'film_grain' | 'light_sweep';
export type SubtitleStyle = 'capcut_pop' | 'karaoke' | 'classic_box' | 'none';
export type TextAnimation = 'pop_scale' | 'slide_up' | 'shake_emphasis';

export interface RhythmVfxConfig {
  pacing: 'cinematic_slow' | 'balanced' | 'fast_cuts' | 'beat_sync';
  bpm: number;
  beat_pump: number; // 0..1
  shake_intensity: ShakeIntensity;
  glitch_rgb: boolean;
  flash_cut: boolean;
}

export interface ColorGradingConfig {
  contrast: number;
  saturation: number;
  brightness: number;
  vignette: number; // 0..1
  particles: ParticlesMode;
}

export interface TypographyConfig {
  subtitle_style: SubtitleStyle;
  highlight_color: string;
  text_animation: TextAnimation;
  show_hud: boolean;
}

export interface SceneItem {
  id: number;
  narration: string;
  headline: string;
  year_badge?: string;
  key_fact?: string;
  keywords?: string[];
  layout: LayoutType;
  motion: MotionType;
  transition: TransitionType;
  image_src: string;
  audio_src?: string;
  duration_sec: number;
}

export type TimelineProps = {
  title: string;
  subtitle: string;
  topic: string;
  theme: ThemeName;
  aspect_ratio: AspectRatio;
  fps: number;
  rhythm_vfx: RhythmVfxConfig;
  color_grading: ColorGradingConfig;
  typography: TypographyConfig;
  scenes: SceneItem[];
  bgm_src?: string;
  bgm_volume?: number;
  sfx_whoosh_src?: string;
  sfx_boom_src?: string;
  sfx_glitch_src?: string;
};

export interface ThemePalette {
  bg: string;
  surface: string;
  accent: string;
  accentSoft: string;
  textPrimary: string;
  textMuted: string;
  glow: string;
}

export const THEMES: Record<ThemeName, ThemePalette> = {
  imperial_gold: {
    bg: '#070a12',
    surface: 'rgba(15, 23, 42, 0.78)',
    accent: '#f59e0b',
    accentSoft: 'rgba(245, 158, 11, 0.24)',
    textPrimary: '#f8fafc',
    textMuted: '#cbd5e1',
    glow: 'rgba(245, 158, 11, 0.5)',
  },
  crimson_battle: {
    bg: '#100709',
    surface: 'rgba(32, 10, 14, 0.82)',
    accent: '#ef4444',
    accentSoft: 'rgba(239, 68, 68, 0.24)',
    textPrimary: '#fef2f2',
    textMuted: '#fecaca',
    glow: 'rgba(239, 68, 68, 0.5)',
  },
  ancient_jade: {
    bg: '#05110f',
    surface: 'rgba(10, 30, 26, 0.80)',
    accent: '#10b981',
    accentSoft: 'rgba(16, 185, 129, 0.24)',
    textPrimary: '#ecfdf5',
    textMuted: '#a7f3d0',
    glow: 'rgba(16, 185, 129, 0.5)',
  },
  cyber_neon: {
    bg: '#060714',
    surface: 'rgba(15, 17, 38, 0.82)',
    accent: '#22d3ee',
    accentSoft: 'rgba(34, 211, 238, 0.24)',
    textPrimary: '#f0f9ff',
    textMuted: '#bae6fd',
    glow: 'rgba(34, 211, 238, 0.55)',
  },
  film_vintage: {
    bg: '#110d09',
    surface: 'rgba(32, 24, 16, 0.82)',
    accent: '#eab308',
    accentSoft: 'rgba(234, 179, 8, 0.22)',
    textPrimary: '#fefce8',
    textMuted: '#fde68a',
    glow: 'rgba(234, 179, 8, 0.45)',
  },
};
