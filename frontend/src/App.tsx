import { useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { currentSession, type Session } from "./auth";
import TopBar from "./components/TopBar";
import ConsoleTicketPage from "./pages/ConsoleTicketPage";
import LoginPage from "./pages/LoginPage";
import NewTicketPage from "./pages/NewTicketPage";
import OpsPage from "./pages/OpsPage";
import OrdersPage from "./pages/OrdersPage";
import QueuePage from "./pages/QueuePage";
import ThreadPage from "./pages/ThreadPage";
import TicketsPage from "./pages/TicketsPage";
import TracePage from "./pages/TracePage";

export default function App() {
  const [session, setSession] = useState<Session | undefined>(currentSession());
  if (!session) return <LoginPage onSignedIn={setSession} />;
  const isStaff = session.groups.includes("staff");
  return (
    <>
      <TopBar session={session} isStaff={isStaff} onSessionChange={setSession} />
      <main>
        <Routes>
          {isStaff ? (
            <>
              <Route path="/console" element={<QueuePage />} />
              <Route path="/console/tickets/:id" element={<ConsoleTicketPage />} />
              <Route path="/trace/:id" element={<TracePage />} />
              <Route path="/ops" element={<OpsPage />} />
              <Route path="*" element={<Navigate to="/console" replace />} />
            </>
          ) : (
            <>
              <Route path="/orders" element={<OrdersPage />} />
              <Route path="/tickets" element={<TicketsPage />} />
              <Route path="/tickets/new" element={<NewTicketPage />} />
              <Route path="/tickets/:id" element={<ThreadPage />} />
              <Route path="*" element={<Navigate to="/orders" replace />} />
            </>
          )}
        </Routes>
      </main>
    </>
  );
}
