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

ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <React.StrictMode>
    {/* Motion's animations (TurnBlock, RecoveryBlock) honour reduced motion
        only under this; the CSS animations have their own media rules. */}
    <MotionConfig reducedMotion="user">
      <PrimnoxFluentProvider>
        <App />
      </PrimnoxFluentProvider>
    </MotionConfig>
  </React.StrictMode>,
)
