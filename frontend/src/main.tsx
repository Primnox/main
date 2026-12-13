import React from 'react'
import ReactDOM from 'react-dom/client'
import { MotionConfig } from 'motion/react'
import { PrimnoxFluentProvider } from '@primnox/ui'
import './app/reset.css'
import './styles/motion.css'
import './styles/fluid-surfaces.css'
import './styles/density.css'
import './styles/touch.css'
import './styles/contrast.css'
import { applyDensity, readDensity } from './app/density'
import { applyEasyReading, readEasyReading } from './app/easyReading'
import { applyDisplayPrefs } from './app/displayPrefs'
import './app/artifactLibSource'
import { App } from './app/App'
import { installRipple } from './app/ripple'

applyDensity(readDensity())
applyEasyReading(readEasyReading())
applyDisplayPrefs()
installRipple()

function render(node: React.ReactNode = <App />) {
  ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
    <React.StrictMode>
      {/* Motion's animations (TurnBlock, RecoveryBlock) honour reduced motion
          only under this; the CSS animations have their own media rules. */}
      <MotionConfig reducedMotion="user">
        <PrimnoxFluentProvider>
          {node}
        </PrimnoxFluentProvider>
      </MotionConfig>
    </React.StrictMode>,
  )
}

/* Primnox Web runs this same interface with its backend in the page
   (src/web/backend.ts). A dynamic import, so the desktop build carries none
   of it, and installed before the first render so no request misses it. */
if (import.meta.env.VITE_PRIMNOX_WEB === '1') {
  // Signed in (the deployed site), it renders the sign-in and vault screens
  // first, then the app (src/web/Gate.tsx).
  import('./web/start')
    .then(({ bootWeb }) => bootWeb(render, <App />))
    .catch((e) => {
      console.error(e)
      render()
    })
} else {
  render()
}
