import { useEffect } from "react";
import { loadActive, loadCatalog } from "./app/actions";
import { Shell } from "./app/Shell";
import { useStore } from "./state/store";

export function App() {
  const theme = useStore((s) => s.theme);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  useEffect(() => {
    void loadActive().catch(() => undefined);
    void loadCatalog().catch(() => undefined);
  }, []);
  return <Shell />;
}
