import React from 'react'
import ReactDOM from 'react-dom/client'
import { PrimnoxFluentProvider } from '@primnox/ui'
import './app/reset.css'
import './styles/motion.css'
import './styles/fluid-surfaces.css'
import { App } from './app/App'

ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <React.StrictMode>
    <PrimnoxFluentProvider>
      <App />
    </PrimnoxFluentProvider>
  </React.StrictMode>,
)
