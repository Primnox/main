import React from 'react'
import ReactDOM from 'react-dom/client'
import { PrimnoxFluentProvider } from '@primnox/ui'
import './styles/fluent-fonts.css'
import './app/reset.css'
import { App } from './app/App'

ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <React.StrictMode>
    <PrimnoxFluentProvider>
      <App />
    </PrimnoxFluentProvider>
  </React.StrictMode>,
)
