import { loadActive } from "../app/actions";
import { ErrorBoundary, ErrorState, InlineProgress } from "../app/states";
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
  const startup = useStore((s) => s.startup);
  if (startup.status !== "ready") {
    return (
      <section className="stack" data-testid="screen-starting" aria-busy={startup.status === "loading"}>
        {startup.status === "loading" && <InlineProgress label="Opening your session" />}
        {startup.error && <ErrorState error={startup.error} onRetry={() => void loadActive()} />}
      </section>
    );
  }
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
