import React from 'react';
import { createRoot } from 'react-dom/client';
import { HashRouter } from 'react-router-dom';
import '@fontsource-variable/anybody/standard.css';
import '@fontsource/atkinson-hyperlegible/400.css';
import '@fontsource/atkinson-hyperlegible/700.css';
import '@fontsource/source-code-pro/500.css';
import '@fontsource/source-code-pro/600.css';
import '@fontsource/source-code-pro/700.css';
import './index.css';
import App from './App.jsx';
import { ErrorBoundary } from './fault.jsx';

createRoot(document.getElementById('root')).render(<HashRouter><ErrorBoundary><App /></ErrorBoundary></HashRouter>);
