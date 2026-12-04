import { createBrowserRouter, Navigate } from "react-router"
import { AppShell } from "../components/AppShell"
import { AuthPage } from "../pages/AuthPage"
import { CaseDetailPage } from "../pages/CaseDetailPage"
import { CasesPage } from "../pages/CasesPage"
import { ChatPage } from "../pages/ChatPage"
import { DocumentDetailPage } from "../pages/DocumentDetailPage"
import { DocumentsPage } from "../pages/DocumentsPage"
import { DraftEditorPage } from "../pages/DraftEditorPage"
import { DraftsPage } from "../pages/DraftsPage"
import { DraftWizardPage } from "../pages/DraftWizardPage"
import { ErrorPage } from "../pages/ErrorPage"
import { LandingPage } from "../pages/LandingPage"
import { LawyersPage } from "../pages/LawyersPage"
import { NewCasePage } from "../pages/NewCasePage"
import { NotFoundPage } from "../pages/NotFoundPage"
import { ProfilePage } from "../pages/ProfilePage"

export const router = createBrowserRouter([
  {
    // If any page crashes, show a friendly screen instead of a blank page
    errorElement: <ErrorPage />,
    children: [
      { path: "/", Component: LandingPage },
      { path: "/login", element: <AuthPage mode="login" /> },
      { path: "/signup", element: <AuthPage mode="signup" /> },
      {
        // AppShell is also the login guard for everything under /app
        path: "/app",
        Component: AppShell,
        children: [
          { index: true, element: <Navigate to="chat" replace /> },
          { path: "chat", Component: ChatPage },
          { path: "lawyers", Component: LawyersPage },
          { path: "cases", Component: CasesPage },
          { path: "cases/new", Component: NewCasePage },
          { path: "cases/:caseId", Component: CaseDetailPage },
          { path: "documents", Component: DocumentsPage },
          { path: "documents/:documentId", Component: DocumentDetailPage },
          { path: "drafts", Component: DraftsPage },
          { path: "drafts/new", Component: DraftWizardPage },
          { path: "drafts/:draftId", Component: DraftEditorPage },
          { path: "profile", Component: ProfilePage },
        ],
      },
      { path: "*", Component: NotFoundPage },
    ],
  },
])
