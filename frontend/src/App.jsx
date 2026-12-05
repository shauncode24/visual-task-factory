import { Route, Routes } from "react-router-dom";
import AppShell from "./components/layout/AppShell";
import NewRunPage from "./pages/NewRunPage";
import ResultsPage from "./pages/ResultsPage";
import ExplorePage from "./pages/ExplorePage";
import ItemPage from "./pages/ItemPage";
import HistoryPage from "./pages/HistoryPage";

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<NewRunPage />} />
        <Route path="results" element={<ResultsPage />} />
        <Route path="explore" element={<ExplorePage />} />
        <Route path="item/:id" element={<ItemPage />} />
        <Route path="history" element={<HistoryPage />} />
      </Route>
    </Routes>
  );
}