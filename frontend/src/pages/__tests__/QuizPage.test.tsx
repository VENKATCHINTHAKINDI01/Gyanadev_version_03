import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import QuizPage from "../QuizPage";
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
  mockQuiz: {
    quiz_id: "q1",
    book: "bhagavad_gita",
    questions: [
      {
        id: "a1",
        type: "topic",
        prompt: "What is this passage mainly about?",
        options: ["Dharma", "War", "Peace", "Family"],
      },
    ],
  },
  mockSubmitResult: {
    quiz_id: "q1",
    book: "bhagavad_gita",
    score: 100,
    correct_count: 1,
    total_questions: 1,
    results: [{ id: "a1", correct: true, correct_index: 0, citation: "BG.2.47" }],
  },
}));

vi.mock("../../utils/api", async () => {
  const actual = await vi.importActual<typeof import("../../utils/api")>("../../utils/api");
  return {
    ...actual,
    isLoggedIn: () => true,
    getProfile: vi.fn().mockResolvedValue(mocks.mockStudent),
    getProgress: vi.fn().mockResolvedValue(mocks.mockProgress),
    getQuiz: vi.fn().mockResolvedValue(mocks.mockQuiz),
    submitQuiz: vi.fn().mockResolvedValue(mocks.mockSubmitResult),
  };
});

function renderQuizPage() {
  return render(
    <MemoryRouter initialEntries={["/quiz"]}>
      <StudentDataProvider>
        <QuizPage />
      </StudentDataProvider>
    </MemoryRouter>
  );
}

describe("QuizPage", () => {
  it("lets a student pick a book, answer, and see results", async () => {
    renderQuizPage();

    expect(await screen.findByText(/choose a book/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /start quiz/i }));

    expect(await screen.findByText(/what is this passage mainly about/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("radio", { name: "Dharma" }));
    fireEvent.click(screen.getByRole("button", { name: /finish quiz/i }));

    await waitFor(() => expect(screen.getByText(/100%/)).toBeInTheDocument());
    expect(screen.getByText(/review your answers/i)).toBeInTheDocument();
  });
});
