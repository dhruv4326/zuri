import '@fontsource-variable/anek-devanagari/wght.css'
import '@fontsource-variable/instrument-sans/wght.css'
import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'

// A customer's visitors load only the call window, not all of Zuri.
const App = lazy(() => import('./App'))
const Embed = lazy(() => import('./Embed'))
const embedded = location.pathname.match(/^\/embed\/([0-9a-f-]{36})$/)?.[1]

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Suspense>{embedded ? <Embed id={embedded} /> : <App />}</Suspense>
  </StrictMode>,
)
