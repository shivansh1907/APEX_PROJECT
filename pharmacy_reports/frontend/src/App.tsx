import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AppStateProvider } from './lib/state'
import Layout from './components/Layout'
import OverviewPage from './pages/OverviewPage'
import UploadPage from './pages/UploadPage'
import MovingPage from './pages/MovingPage'
import IdlePage from './pages/IdlePage'
import PurchasesPage from './pages/PurchasesPage'
import ClinicalPage from './pages/ClinicalPage'
import ForecastPage from './pages/ForecastPage'

const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1, staleTime: 60_000 } },
})

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppStateProvider>
        <BrowserRouter>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<OverviewPage />} />
              <Route path="upload" element={<UploadPage />} />
              <Route path="moving" element={<MovingPage />} />
              <Route path="idle" element={<IdlePage />} />
              <Route path="purchases" element={<PurchasesPage />} />
              <Route path="clinical" element={<ClinicalPage />} />
              <Route path="forecasting" element={<ForecastPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AppStateProvider>
    </QueryClientProvider>
  )
}
