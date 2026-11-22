import { Router } from "../screens/Router";
import { useStore } from "../state/store";
import { Drawer } from "./Drawer";
import { LeftRail } from "./LeftRail";
import { StatusStrip } from "./StatusStrip";
import { TopBar } from "./TopBar";

export function Shell() {
  const banner = useStore((s) => s.banner);
  const mode = useStore((s) => s.mode);
  return (
    <div className={`shell mode-${mode}`} data-testid="shell">
      <TopBar />
      {banner && (
        <div className={`banner banner-${banner.kind}`} role="alert" data-testid="banner">
          <span>{banner.message}</span>
          <button type="button" onClick={() => window.location.reload()}>Reload</button>
        </div>
      )}
      <LeftRail />
      <main className="canvas" data-testid="canvas" tabIndex={-1}>
        <Router />
      </main>
      <Drawer />
      <StatusStrip />
    </div>
  );
}
