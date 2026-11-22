import { useEffect } from "react";
import { loadActive } from "./app/actions";
import { Shell } from "./app/Shell";
import { useStore } from "./state/store";

export function App() {
  const theme = useStore((s) => s.theme);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  useEffect(() => {
    void loadActive().catch(() => undefined);
  }, []);
  return <Shell />;
}
