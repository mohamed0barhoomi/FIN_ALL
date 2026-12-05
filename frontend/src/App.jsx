import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { CompareProvider } from './components/CompareContext'
import Layout from './components/Layout'
import { ToastProvider } from './components/Toast'
import { I18nProvider } from './i18n'
import Agencies from './pages/Agencies'
import Catalogue from './pages/Catalogue'
import ClientSpace from './pages/ClientSpace'
import Companies from './pages/Companies'
import CompanyDetail from './pages/CompanyDetail'
import Compare from './pages/Compare'
import Home from './pages/Home'
import Kpi from './pages/Kpi'
import NotFound from './pages/NotFound'
import ProductDetail from './pages/ProductDetail'
import Recommendation from './pages/Recommendation'
import Sources from './pages/Sources'

export default function App() {
  return (
    <I18nProvider>
    <ToastProvider>
    <CompareProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Home />} />
            <Route path="produits" element={<Catalogue />} />
            <Route path="produits/:id" element={<ProductDetail />} />
            <Route path="comparer" element={<Compare />} />
            <Route path="compagnies" element={<Companies />} />
            <Route path="compagnies/:id" element={<CompanyDetail />} />
            <Route path="agences" element={<Agencies />} />
            <Route path="recommandation" element={<Recommendation />} />
            <Route path="espace-client" element={<ClientSpace />} />
            <Route path="indicateurs" element={<Kpi />} />
            <Route path="sources" element={<Sources />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </CompareProvider>
    </ToastProvider>
    </I18nProvider>
  )
}
