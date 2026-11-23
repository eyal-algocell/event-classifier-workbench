import { ErrorBoundary } from "../app/states";
import { useStore } from "../state/store";
import { Combine } from "./Combine";
import { Home } from "./Home";
import { LoadMap } from "./LoadMap";
import { Profile } from "./Profile";
import { SingleFeature } from "./SingleFeature";
import { Split } from "./Split";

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
      case "profile":
        return <Profile />;
      case "single":
        return <SingleFeature />;
      case "split":
        return <Split />;
      case "combine":
        return <Combine />;
      default:
        return <Placeholder name={screen} />;
    }
  })();
  return <ErrorBoundary key={screen}>{view}</ErrorBoundary>;
}
