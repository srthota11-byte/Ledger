import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import App from './App'
import { DemoApp } from './demo/DemoApp'
import './styles.css'

const Root = import.meta.env.MODE === 'demo' ? DemoApp : App

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
)
