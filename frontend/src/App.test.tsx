import { describe, it, expect, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import App from "./App";

describe("App", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("redirects an unauthenticated user to the login page", async () => {
    render(<App />);
    expect(await screen.findByText(/AI Guru for the Hindu Epics/i)).toBeInTheDocument();
  });
});
