import { useStore } from "../state/store";

export function Router() {
  const screen = useStore((s) => s.screen);
  return (
    <section data-testid={`screen-${screen}`} aria-label={screen}>
      <h1>{screen}</h1>
    </section>
  );
}
