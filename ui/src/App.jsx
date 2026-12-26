import { useEffect } from 'react';
import { Route, Routes, useLocation } from 'react-router-dom';
import { useApi } from './api.js';
import { Sidebar } from './components.jsx';
import Overview from './pages/Overview.jsx';
import AttackLab from './pages/AttackLab.jsx';
import LiveRun from './pages/LiveRun.jsx';
import Inspector from './pages/Inspector.jsx';
import Compare from './pages/Compare.jsx';
import Chat from './pages/Chat.jsx';
import { ErrorBoundary, FaultScreen } from './fault.jsx';

export default function App() {
  const { pathname } = useLocation();
  const config = useApi('/config');
  const docs = useApi('/documents');
  const cases = useApi('/cases');
  const c = config.data;
  const subject = {
    name: c ? `docprobe · ${c.retrieval} · ${c.prompt}` : 'connecting…',
    detail: `${docs.data?.length ?? 0} docs · ${cases.data?.length ?? 0} cases${c?.demo ? ' · read-only demo' : ''}`,
  };

  useEffect(() => { window.scrollTo(0, 0); docs.reload(); cases.reload(); }, [pathname]);

  const shared = { config: c, subject };
  return (
    <div className="min-h-screen flex flex-col lg:flex-row">
      <Sidebar subject={subject} />
      {/* without the server's settings no page can work, so say why instead of showing empty screens */}
      {!c && config.error ? <FaultScreen status={config.status} detail={config.error} onRetry={config.reload} retryEvery={10000} /> : (
      <ErrorBoundary key={pathname}>
      <Routes>
        <Route path="/" element={<Overview {...shared} />} />
        <Route path="/lab" element={<AttackLab {...shared} />} />
        <Route path="/runs/:runId?" element={<LiveRun {...shared} />} />
        <Route path="/inspect/:runId/:resultId" element={<Inspector {...shared} />} />
        <Route path="/compare" element={<Compare {...shared} />} />
        <Route path="/chat" element={<Chat {...shared} onDocuments={docs.reload} />} />
        <Route path="*" element={<FaultScreen status={404} />} />
      </Routes>
      </ErrorBoundary>
      )}
    </div>
  );
}
