import { Suspense, lazy } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { isLoggedIn } from "./utils/api";
import { ToastProvider } from "./context/ToastContext";
import { StudentDataProvider } from "./context/StudentDataContext";

const LoginPage = lazy(() => import("./pages/LoginPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const ChatPage = lazy(() => import("./pages/ChatPage"));
const ProgressPage = lazy(() => import("./pages/ProgressPage"));
const QuizPage = lazy(() => import("./pages/QuizPage"));
const ParentSummaryPage = lazy(() => import("./pages/ParentSummaryPage"));

function PrivateRoute({ children }: { children: React.ReactNode }) {
  return isLoggedIn() ? <>{children}</> : <Navigate to="/login" replace />;
}

function PageFallback() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-cream">
      <div className="text-5xl animate-softPulse" aria-hidden="true">
        🕉️
      </div>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <StudentDataProvider>
          <Suspense fallback={<PageFallback />}>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route
                path="/dashboard"
                element={
                  <PrivateRoute>
                    <DashboardPage />
                  </PrivateRoute>
                }
              />
              <Route
                path="/chat"
                element={
                  <PrivateRoute>
                    <ChatPage />
                  </PrivateRoute>
                }
              />
              <Route
                path="/progress"
                element={
                  <PrivateRoute>
                    <ProgressPage />
                  </PrivateRoute>
                }
              />
              <Route
                path="/quiz"
                element={
                  <PrivateRoute>
                    <QuizPage />
                  </PrivateRoute>
                }
              />
              <Route
                path="/parent-summary"
                element={
                  <PrivateRoute>
                    <ParentSummaryPage />
                  </PrivateRoute>
                }
              />
              <Route path="*" element={<Navigate to={isLoggedIn() ? "/dashboard" : "/login"} />} />
            </Routes>
          </Suspense>
        </StudentDataProvider>
      </ToastProvider>
    </BrowserRouter>
  );
}
