import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { App } from "../src/App";

describe("app shell", () => {
  it("renders app shell", () => {
    render(<App />);
    expect(screen.getByRole("banner")).toHaveTextContent("Event Classifier Workbench");
    expect(screen.getByRole("main")).toBeInTheDocument();
  });
});
