import React from 'react'
import ReactDOM from 'react-dom/client'
import { PrimnoxFluentProvider } from '@primnox/ui'
import './styles/fluent-fonts.css'
import './newapp/reset.css'
import { NewApp } from './newapp/NewApp'

ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <React.StrictMode>
    <PrimnoxFluentProvider>
      <NewApp />
    </PrimnoxFluentProvider>
  </React.StrictMode>,
)
