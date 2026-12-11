import { useEffect, useState } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { Header } from './components/common/Header'
import { DashboardPage } from './pages/DashboardPage'
import { MethodologyPage } from './pages/MethodologyPage'
import { fetchHealth } from './services/api'
import type { HealthResponse } from './types/api'

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthError, setHealthError] = useState(false)

  useEffect(() => {
    let active = true
    fetchHealth()
      .then((data) => {
        if (active) {
          setHealth(data)
          setHealthError(false)
        }
      })
      .catch(() => {
        if (active) setHealthError(true)
      })
    return () => {
      active = false
    }
  }, [])

  return (
    <BrowserRouter>
      <div className="min-h-screen bg-slate-50 text-slate-900">
        <Header health={health} healthError={healthError} />
        <main>
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/methodology" element={<MethodologyPage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}

export default App
