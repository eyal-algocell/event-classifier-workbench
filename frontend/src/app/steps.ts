import type { Screen } from "../state/store";

export interface Step {
  id: Exclude<Screen, "home">;
  label: string;
}

/** The six analysis steps of the left rail (spec §10.1), in order. */
export const STEPS: Step[] = [
  { id: "load", label: "Load and map" },
  { id: "profile", label: "Profile" },
  { id: "single", label: "Single feature" },
  { id: "split", label: "Split" },
  { id: "combine", label: "Combine" },
  { id: "report", label: "Report" },
];
