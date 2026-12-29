import { BrowserRouter, Route, Routes } from 'react-router-dom';
import AuthScreen from './components/AuthScreen';
import AppLayout from './layouts/AppLayout';
import DatasetDetailPage from './pages/DatasetDetailPage';
import DatasetsPage from './pages/DatasetsPage';
import HomePage from './pages/HomePage';
import PipelineEditorPage from './pages/PipelineEditorPage';
import PipelinesPage from './pages/PipelinesPage';
import { AuthProvider, useAuth } from './auth';
import './styles/pipeline.css';

function AppRoutes() {
  const { status } = useAuth();
  if (status === 'loading') {
    return <div className="auth-screen"><p className="auth-hint">Loading…</p></div>;
  }
  if (status === 'anonymous') {
    return <AuthScreen />;
  }
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/datasets" element={<DatasetsPage />} />
        <Route path="/datasets/:datasetId" element={<DatasetDetailPage />} />
        <Route path="/pipelines" element={<PipelinesPage />} />
        <Route path="/pipelines/:pipelineId" element={<PipelineEditorPage />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter basename={import.meta.env.BASE_URL}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
