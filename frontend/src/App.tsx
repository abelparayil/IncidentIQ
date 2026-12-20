import { NavLink, Route, Routes } from "react-router";

import { DocumentPage } from "./features/documents/DocumentPage";
import { DocumentsPage } from "./features/documents/DocumentsPage";
import { IncidentsPage } from "./features/incidents/IncidentsPage";
import { HistoryPage } from "./features/investigations/HistoryPage";
import { InvestigatePage } from "./features/investigations/InvestigatePage";
import { InvestigationPage } from "./features/investigations/InvestigationPage";

export function App() {
  return (
    <>
      <header className="app-header">
        <strong>IncidentIQ</strong>
        <nav aria-label="Main">
          <NavLink to="/" end>
            Investigate
          </NavLink>
          <NavLink to="/history">History</NavLink>
          <NavLink to="/incidents">Incidents</NavLink>
          <NavLink to="/documents">Knowledge base</NavLink>
        </nav>
        <span>Local demo, synthetic data only</span>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<InvestigatePage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/history/:id" element={<InvestigationPage />} />
          <Route path="/incidents" element={<IncidentsPage />} />
          <Route path="/documents" element={<DocumentsPage />} />
          <Route path="/documents/:id" element={<DocumentPage />} />
          <Route path="*" element={<h1>Page not found</h1>} />
        </Routes>
      </main>
    </>
  );
}
