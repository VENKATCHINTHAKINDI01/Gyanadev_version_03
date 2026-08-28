import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import ParentSummaryPage from "../ParentSummaryPage";

const mocks = vi.hoisted(() => ({
  mockSummary: {
    profile: {
      student_id: "s1",
      name: "Test Kid",
      email: "kid@example.com",
      age: 10,
      preferred_language: "en",
      preferred_voice: "aditya",
      last_book: "bhagavad_gita",
      last_topic: "Dharma",
      last_character: null,
      scores: { knowledge: 40, enthusiasm: 60, pronunciation: 50, total_interactions: 5 },
      streak: 3,
    },
    progress: {
      knowledge_score: 40,
      enthusiasm_score: 60,
      pronunciation_score: 50,
      total_interactions: 5,
      streak_days: 3,
      teaching_level: "intermediate",
    },
    badges: [
      {
        id: "first_question",
        name: "First Steps",
        description: "Asked your first question to the Guru",
        icon: "🌱",
        unlocked: true,
        unlocked_at: "2026-08-01T00:00:00Z",
      },
    ],
  },
}));

vi.mock("../../utils/api", async () => {
  const actual = await vi.importActual<typeof import("../../utils/api")>("../../utils/api");
  return {
    ...actual,
    getStudentSummary: vi.fn().mockResolvedValue(mocks.mockSummary),
  };
});

describe("ParentSummaryPage", () => {
  it("renders the student's name, scores, and earned badges", async () => {
    render(
      <MemoryRouter initialEntries={["/parent-summary"]}>
        <ParentSummaryPage />
      </MemoryRouter>
    );

    expect(await screen.findByText("Test Kid")).toBeInTheDocument();
    expect(screen.getByText(/knowledge/i)).toBeInTheDocument();
    expect(screen.getByText("First Steps")).toBeInTheDocument();
  });
});
