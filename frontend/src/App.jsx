import { Route, Routes, useLocation } from 'react-router-dom';
import Navbar from './components/Navbar.jsx';
import Sidebar from './components/Sidebar.jsx';
import { AuthProvider, useAuth } from './context/AuthContext.jsx';
import Apply from './pages/Apply.jsx';
import Home from './pages/Home.jsx';
import JobDetail from './pages/JobDetail.jsx';
import Jobs from './pages/Jobs.jsx';
import Login from './pages/Login.jsx';

function AppShell() {
  const location = useLocation();
  const { user, loading } = useAuth();

  if (location.pathname.startsWith('/apply/')) {
    return (
      <Routes>
        <Route path="/apply/:jobId" element={<Apply />} />
      </Routes>
    );
  }

  if (loading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-[#f5f7fa]">
        <div className="flex h-11 w-11 animate-pulse items-center justify-center rounded-xl bg-blue-600 text-lg font-extrabold text-white shadow-md shadow-blue-600/30">
          H
        </div>
        <p className="text-sm font-medium text-slate-500">Loading HireLens AI...</p>
      </div>
    );
  }

  if (!user) {
    return <Login />;
  }

  return (
    <div className="min-h-screen">
      <Navbar />
      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-6 px-4 py-6 md:grid-cols-[232px_1fr]">
        <Sidebar />
        <main className="min-w-0">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/jobs" element={<Jobs />} />
            <Route path="/jobs/:jobId" element={<JobDetail />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppShell />
    </AuthProvider>
  );
}
