import { Compass } from 'lucide-react'
import { EmptyState, LinkButton } from '../components/ui'
import { useI18n } from '../i18n'

export default function NotFound() {
  const { t } = useI18n()
  return <div className="py-10"><EmptyState icon={Compass} title={t("Cette page n'existe pas")} action={<LinkButton to="/">{t("Retour à l'accueil")}</LinkButton>}>{t("Vérifiez l'adresse, ou repartez de l'accueil.")}</EmptyState></div>
}
