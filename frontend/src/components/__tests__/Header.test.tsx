import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import Header from "../Header";

describe("Header", () => {
  it("renders the minimal variant with brand mark and subtitle", () => {
    render(<Header variant="minimal" subtitle="Your AI Guru for the Hindu Epics" />);
    expect(screen.getByText("GyanaDev")).toBeInTheDocument();
    expect(screen.getByText("Your AI Guru for the Hindu Epics")).toBeInTheDocument();
  });

  it("renders an accessible back button when onBack is provided", () => {
    const onBack = vi.fn();
    render(<Header title="Guruji" onBack={onBack} />);
    const backBtn = screen.getByRole("button", { name: /go back/i });
    expect(backBtn).toBeInTheDocument();
    backBtn.click();
    expect(onBack).toHaveBeenCalledTimes(1);
  });

  it("renders the title text in full variant", () => {
    render(<Header title="Guruji" />);
    expect(screen.getByText("Guruji")).toBeInTheDocument();
  });
});
