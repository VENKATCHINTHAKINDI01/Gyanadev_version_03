import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import MessageBubble, { ChatMessage } from "../MessageBubble";

const guruMessage: ChatMessage = {
  id: "1",
  role: "guru",
  text: "Arjuna was a great archer and one of the Pandava brothers.",
  language: "en",
};

describe("MessageBubble", () => {
  it("renders guru message text", () => {
    render(<MessageBubble message={guruMessage} speaking={false} onSpeak={vi.fn()} />);
    expect(screen.getByText(/Arjuna was a great archer/)).toBeInTheDocument();
  });

  it("exposes an accessible listen button for finished guru messages", () => {
    const onSpeak = vi.fn();
    render(<MessageBubble message={guruMessage} speaking={false} onSpeak={onSpeak} />);
    const listenBtn = screen.getByRole("button", { name: /listen to guruji/i });
    listenBtn.click();
    expect(onSpeak).toHaveBeenCalledWith(guruMessage);
  });

  it("shows a typing indicator while streaming with no text yet", () => {
    const streaming: ChatMessage = { id: "2", role: "guru", text: "", isStreaming: true };
    render(<MessageBubble message={streaming} speaking={false} onSpeak={vi.fn()} />);
    expect(screen.getByRole("status", { name: /guruji is typing/i })).toBeInTheDocument();
  });
});
