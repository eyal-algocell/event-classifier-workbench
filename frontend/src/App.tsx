import { useEffect } from "react";
import { loadActive, loadCatalog } from "./app/actions";
import { Shell } from "./app/Shell";
import { initTour } from "./tour/TourRunner";
import { useStore } from "./state/store";

export function App() {
  const theme = useStore((s) => s.theme);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  useEffect(() => {
    void loadActive().then(() => initTour()).catch(() => undefined);
    void loadCatalog().catch(() => undefined);
  }, []);
  return <Shell />;
}
