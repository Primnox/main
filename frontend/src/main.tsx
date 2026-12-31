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
import './styles/type.css'
import './styles/desk.css'
import './styles/style-calendar.css'
import './styles/style-memory.css'
import './styles/style-files.css'
import './styles/style-notes.css'
import './styles/style-projects.css'
import './styles/style-todo.css'
import './styles/style-study.css'
import './styles/style-code.css'
import './styles/style-settings.css'
import './styles/style-chrome.css'
import './styles/style-home.css'
import { applyDensity, readDensity } from './app/density'
import { applyTextSize, readTextSize } from './app/textSize'
import { applyEasyReading, readEasyReading } from './app/easyReading'
import { applyDisplayPrefs } from './app/displayPrefs'
import './app/artifactLibSource'
import { watchInput } from './lib/inputKind'
import { installRipple } from './app/ripple'
import { SafetyNet, Trouble } from './app/SafetyNet'
import { FromPrimnox } from './app/FromPrimnox'

applyDensity(readDensity())
applyTextSize(readTextSize())
applyEasyReading(readEasyReading())
applyDisplayPrefs()
installRipple()

/* Asked for straight away but not waited for: on the web the sign-in page needs
   none of it, and showed nothing until all of it (about 600 KB) had arrived. */
const loadApp = import('./app/App').then((m) => ({ default: m.App }))
const App = React.lazy(() => loadApp)

function render(node: React.ReactNode = app) {
  watchInput();
  ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
    <React.StrictMode>
      {/* Motion's animations (TurnBlock, RecoveryBlock) honour reduced motion
          only under this; the CSS animations have their own media rules. */}
      <MotionConfig reducedMotion="user">
        <PrimnoxFluentProvider>
          <SafetyNet instead={(retry, error) => <Trouble what="window" error={error} retry={retry} />}>
            {node}
          </SafetyNet>
          {/* By itself: a message from Primnox's team has to be there when the window under it isn't. */}
          <SafetyNet instead={() => null}><FromPrimnox /></SafetyNet>
        </PrimnoxFluentProvider>
      </MotionConfig>
    </React.StrictMode>,
  )
}

const app = (
  <React.Suspense fallback={null}>
    <App />
  </React.Suspense>
)

/* Primnox Web runs this same interface with its backend in the page
   (src/web/backend.ts). A dynamic import, so the desktop build carries none
   of it, and installed before the first render so no request misses it. */
if (import.meta.env.VITE_PRIMNOX_WEB === '1') {
  // Signed in (the deployed site), it renders the sign-in and vault screens
  // first, then the app (src/web/Gate.tsx).
  import('./web/start')
    .then(({ bootWeb }) => bootWeb(render, app))
    .catch((e) => {
      console.error(e)
      render()
    })
} else {
  render()
}
