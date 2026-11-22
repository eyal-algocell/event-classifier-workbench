import { ErrorBoundary } from "../app/states";
import { useStore } from "../state/store";
import { Home } from "./Home";
import { LoadMap } from "./LoadMap";

function Placeholder({ name }: { name: string }) {
  return (
    <section data-testid={`screen-${name}`}>
      <h1>{name}</h1>
    </section>
  );
}

export function Router() {
  const screen = useStore((s) => s.screen);
  const view = (() => {
    switch (screen) {
      case "home":
        return <Home />;
      case "load":
        return <LoadMap />;
      default:
        return <Placeholder name={screen} />;
    }
  })();
  return <ErrorBoundary key={screen}>{view}</ErrorBoundary>;
}
