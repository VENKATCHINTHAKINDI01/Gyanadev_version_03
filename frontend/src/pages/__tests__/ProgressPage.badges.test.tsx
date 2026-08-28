import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import ProgressPage from "../ProgressPage";
import { StudentDataProvider } from "../../context/StudentDataContext";

const mocks = vi.hoisted(() => ({
  mockStudent: {
    student_id: "s1",
    name: "Test Kid",
    email: "kid@example.com",
    age: 10,
    preferred_language: "en",
    preferred_voice: "aditya",
    last_book: "bhagavad_gita",
    last_topic: null,
    last_character: null,
    scores: { knowledge: 40, enthusiasm: 60, pronunciation: 50, total_interactions: 5 },
    streak: 3,
  },
  mockProgress: {
    knowledge_score: 40,
    enthusiasm_score: 60,
    pronunciation_score: 50,
    total_interactions: 5,
    streak_days: 3,
    teaching_level: "intermediate",
  },
  mockBadges: {
    badges: [
      {
        id: "first_question",
        name: "First Steps",
        description: "Asked your first question to the Guru",
        icon: "🌱",
        unlocked: true,
        unlocked_at: null,
      },
      {
        id: "streak_30",
        name: "Monthly Master",
        description: "Studied for 30 days in a row",
        icon: "🏆",
        unlocked: false,
        unlocked_at: null,
      },
    ],
  },
}));

vi.mock("../../utils/api", async () => {
  const actual = await vi.importActual<typeof import("../../utils/api")>("../../utils/api");
  return {
    ...actual,
    isLoggedIn: () => true,
    getProfile: vi.fn().mockResolvedValue(mocks.mockStudent),
    getProgress: vi.fn().mockResolvedValue(mocks.mockProgress),
    getPronunciationHistory: vi
      .fn()
      .mockResolvedValue({ common_errors: [], total_corrections: 0 }),
    getBadges: vi.fn().mockResolvedValue(mocks.mockBadges),
  };
});

describe("ProgressPage badges", () => {
  it("renders unlocked and locked badges with their names", async () => {
    render(
      <MemoryRouter initialEntries={["/progress"]}>
        <StudentDataProvider>
          <ProgressPage />
        </StudentDataProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText("First Steps")).toBeInTheDocument();
    expect(screen.getByText("Monthly Master")).toBeInTheDocument();
  });
});
