import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import DashboardPage from "../DashboardPage";
import { StudentDataProvider } from "../../context/StudentDataContext";
import { ToastProvider } from "../../context/ToastContext";

const mocks = vi.hoisted(() => ({
  mockStudent: {
    student_id: "s1",
    name: "Test Kid",
    email: "kid@example.com",
    age: 10,
    preferred_language: "en",
    preferred_voice: "anand",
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
  mockVoices: {
    voices: [
      { id: "anand", label: "Guruji (warm male)", gender: "male" },
      { id: "ritu", label: "Guruji (gentle female)", gender: "female" },
    ],
    current: "anand",
  },
  updatePreferencesMock: vi.fn().mockResolvedValue({ message: "ok", updates: {} }),
}));

vi.mock("../../utils/api", async () => {
  const actual = await vi.importActual<typeof import("../../utils/api")>("../../utils/api");
  return {
    ...actual,
    isLoggedIn: () => true,
    getProfile: vi.fn().mockResolvedValue(mocks.mockStudent),
    getProgress: vi.fn().mockResolvedValue(mocks.mockProgress),
    getWelcome: vi.fn().mockResolvedValue({
      message: null,
      is_returning: true,
      student_name: "Test Kid",
      last_book: null,
      last_topic: null,
      streak: 3,
    }),
    getVoices: vi.fn().mockResolvedValue(mocks.mockVoices),
    updatePreferences: mocks.updatePreferencesMock,
  };
});

function renderDashboard() {
  return render(
    <MemoryRouter initialEntries={["/dashboard"]}>
      <ToastProvider>
        <StudentDataProvider>
          <DashboardPage />
        </StudentDataProvider>
      </ToastProvider>
    </MemoryRouter>
  );
}

describe("DashboardPage voice picker", () => {
  it("renders the voices returned by the API, grouped and badged by gender", async () => {
    renderDashboard();

    expect(await screen.findByText("Guruji (warm male)")).toBeInTheDocument();
    expect(screen.getByText("Guruji (gentle female)")).toBeInTheDocument();
    expect(screen.getByText("Male voices")).toBeInTheDocument();
    expect(screen.getByText("Female voices")).toBeInTheDocument();
  });

  it("saves the new voice choice via PATCH when a voice is selected", async () => {
    renderDashboard();

    const femaleOption = await screen.findByRole("radio", { name: /gentle female/i });
    fireEvent.click(femaleOption);

    await waitFor(() =>
      expect(mocks.updatePreferencesMock).toHaveBeenCalledWith({ preferred_voice: "ritu" })
    );
  });
});
