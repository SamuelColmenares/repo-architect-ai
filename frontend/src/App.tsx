/**
 * Defines the four application routes and their persistent shell.
 */

import { Route, Routes } from "react-router-dom";

import { AppShell } from "./components/AppShell";
import { ChatPage } from "./pages/ChatPage";
import { KnowledgePage } from "./pages/KnowledgePage";
import { RepositoriesPage } from "./pages/RepositoriesPage";
import { RulesPage } from "./pages/RulesPage";

/**
 * Renders the client-side route hierarchy.
 */
export function App(): React.ReactNode {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<ChatPage />} />
        <Route path="knowledge" element={<KnowledgePage />} />
        <Route path="rules" element={<RulesPage />} />
        <Route path="repositories" element={<RepositoriesPage />} />
      </Route>
    </Routes>
  );
}
