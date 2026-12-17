/**
 * Renders the persistent navigation, theme switch, and service health shell.
 */

import { Button } from "@heroui/react";
import {
  BookOpenText,
  Boxes,
  ChevronLeft,
  ChevronRight,
  CodeXml,
  Menu,
  Moon,
  PanelsTopLeft,
  Sun,
  X,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";

import { useTheme } from "../context/ThemeContext";
import { useHealth } from "../hooks/useHealth";

const NAVIGATION_ITEMS = [
  { to: "/", label: "Chat Multiagente", icon: PanelsTopLeft, end: true },
  { to: "/knowledge", label: "Conocimiento", icon: BookOpenText, end: false },
  { to: "/rules", label: "Reglas", icon: CodeXml, end: false },
  { to: "/repositories", label: "Repositorios", icon: Boxes, end: false },
] as const;

/**
 * Renders the responsive enterprise application frame and its nested route.
 */
export function AppShell(): React.ReactNode {
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [isMobileOpen, setIsMobileOpen] = useState(false);
  const { theme, toggleTheme } = useTheme();
  const health = useHealth();
  const location = useLocation();
  const currentPage =
    NAVIGATION_ITEMS.find((item) =>
      item.end ? location.pathname === item.to : location.pathname.startsWith(item.to),
    )?.label ?? "Workspace";
  const healthLabel =
    health.state === "loading"
      ? "Comprobando servicios"
      : health.state === "healthy"
        ? "API y Ollama operativos"
        : health.state === "degraded"
          ? `API operativa · Ollama ${health.ollamaAvailable ? "operativo" : "sin conexión"}`
          : "API sin conexión";
  const statusClass =
    health.state === "healthy"
      ? "bg-status-success"
      : health.state === "degraded"
        ? "bg-status-warning"
        : health.state === "loading"
          ? "bg-content-secondary animate-agent-pulse"
          : "bg-status-error";

  return (
    <div className="min-h-screen bg-canvas text-content">
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-72 flex-col border-r border-line bg-panel transition-interactive lg:translate-x-0 ${
          isCollapsed ? "lg:w-20" : "lg:w-72"
        } ${isMobileOpen ? "translate-x-0" : "-translate-x-full"}`}
      >
        <div className="flex h-16 items-center justify-between border-b border-line px-4">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex size-9 shrink-0 items-center justify-center rounded-md bg-brand text-on-brand">
              <CodeXml aria-hidden="true" className="size-5" />
            </div>
            {!isCollapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold">Repo Architect</p>
                <p className="truncate font-mono text-xs text-content-secondary">AI control plane</p>
              </div>
            )}
          </div>
          <Button
            aria-label="Cerrar menú de navegación"
            isIconOnly
            onPress={() => setIsMobileOpen(false)}
            size="sm"
            variant="ghost"
            className="lg:hidden"
          >
            <X aria-hidden="true" className="size-4" />
          </Button>
        </div>

        <nav aria-label="Navegación principal" className="flex-1 space-y-1 px-3 py-4">
          {NAVIGATION_ITEMS.map(({ to, label, icon: Icon, ...item }) => (
            <NavLink
              key={to}
              to={to}
              end={item.end}
              onClick={() => setIsMobileOpen(false)}
              className={({ isActive }) =>
                `transition-interactive flex h-11 items-center gap-3 rounded-md px-3 text-sm font-medium ${
                  isActive
                    ? "bg-brand-soft text-content"
                    : "text-content-secondary hover:bg-panel-elevated hover:text-content"
                } ${isCollapsed ? "lg:justify-center lg:px-0" : ""}`
              }
            >
              <Icon aria-hidden="true" className="size-5 shrink-0" />
              {!isCollapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-line p-3">
          <Button
            aria-label={isCollapsed ? "Expandir barra lateral" : "Contraer barra lateral"}
            className="hidden w-full lg:flex"
            onPress={() => setIsCollapsed((value) => !value)}
            size="sm"
            variant="tertiary"
          >
            {isCollapsed ? <ChevronRight aria-hidden="true" /> : <ChevronLeft aria-hidden="true" />}
            {!isCollapsed && "Contraer"}
          </Button>
        </div>
      </aside>

      {isMobileOpen && (
        <button
          aria-label="Cerrar menú lateral"
          className="fixed inset-0 z-30 bg-canvas/80 lg:hidden"
          onClick={() => setIsMobileOpen(false)}
          type="button"
        />
      )}

      <div className={`min-h-screen transition-interactive ${isCollapsed ? "lg:pl-20" : "lg:pl-72"}`}>
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-line bg-canvas/95 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <Button
              aria-label="Abrir menú de navegación"
              isIconOnly
              onPress={() => setIsMobileOpen(true)}
              size="sm"
              variant="tertiary"
              className="lg:hidden"
            >
              <Menu aria-hidden="true" className="size-4" />
            </Button>
            <div>
              <p className="text-xs text-content-secondary">Workspace</p>
              <h1 className="text-sm font-semibold sm:text-base">{currentPage}</h1>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <div
              aria-live="polite"
              className="hidden items-center gap-2 rounded-md border border-line bg-panel px-3 py-2 text-xs text-content-secondary sm:flex"
              role="status"
            >
              <span className={`size-2 rounded-full ${statusClass}`} />
              <span>{healthLabel}</span>
            </div>
            <Button
              aria-label={`Cambiar a tema ${theme === "dark" ? "claro" : "oscuro"}`}
              isIconOnly
              onPress={toggleTheme}
              size="sm"
              variant="tertiary"
            >
              {theme === "dark" ? (
                <Sun aria-hidden="true" className="size-4" />
              ) : (
                <Moon aria-hidden="true" className="size-4" />
              )}
            </Button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
