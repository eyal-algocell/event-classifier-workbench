/** Walkthrough content and run state as the API sends them (spec §13.1; M11-T03). */
import type { Screen } from "../state/store";

export type TourMode = "show_me" | "let_me";

export type TourAction =
  | { type: "click" }
  | { type: "set_value"; value: string }
  | { type: "select"; value: string }
  | { type: "drag_threshold_to"; value: number }
  | { type: "press_keys"; keys: string[] }
  | { type: "navigate"; screen: Screen }
  | { type: "load_dataset"; dataset: string }
  | { type: "upload_shipped"; file: string };

export interface TourCheckpoint {
  question: string;
  hint: string;
}

export interface TourStep {
  target: string;
  instruction: string;
  action: TourAction | null;
  expect: { path: string }[];
  checkpoint: TourCheckpoint | null;
}

export interface Tutorial {
  id: string;
  title: string;
  minutes: number;
  datasets: string[];
  takeaway: string;
  core: boolean;
  steps: TourStep[];
}

export interface TourProgress {
  id: string;
  step: number;
  mode: TourMode;
  session_id: string | null;
  screen: Screen | null;
}

export interface TutorialRow {
  id: string;
  title: string;
  minutes: number;
  datasets: string[];
  core: boolean;
  completed: boolean;
}

export interface TutorialList {
  tutorials: TutorialRow[];
  first_launch: boolean;
  progress: TourProgress | null;
}

export interface CheckResult {
  passed: boolean;
  expect: { path: string; ok: boolean }[];
  checkpoint: { correct: boolean; hint: string | null; answer?: unknown } | null;
  progress: TourProgress | null;
  completed: boolean;
}

export interface TourFeedback {
  /** A wrong checkpoint answer: the hint, and another try (never a block). */
  hint?: string | null;
  /** Expectations not met yet, by path (shown as "not yet"). */
  failed?: string[];
  /** The previous checkpoint's answer, when "Show me" answered it. */
  revealed?: { question: string; answer: string } | null;
}

export interface TourState {
  tutorial: Tutorial;
  progress: TourProgress;
  busy: boolean;
  feedback: TourFeedback | null;
}
