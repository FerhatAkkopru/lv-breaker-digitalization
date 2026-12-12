import type { ReactNode } from 'react'
import { Link, useNavigate } from 'react-router'
import { addIcons } from '@siemens/ix-icons'
import { iconArrowLeft, iconChevronRightSmall } from '@siemens/ix-icons/icons'
import { IxIcon, IxIconButton } from '@siemens/ix-react'

addIcons({ iconArrowLeft, iconChevronRightSmall })

export interface Crumb {
  label: string
  to: string
}

interface Props {
  title: ReactNode
  /** Where the back arrow goes; the last crumb is the usual choice. */
  back?: string
  /** The way up to this page, shown above the title: Orders › Order 1234567890 › Panel 1. */
  crumbs?: Crumb[]
  /** A short line under the title, e.g. the customer. */
  subtitle?: ReactNode
  /** Status pills and progress, shown next to the title. */
  status?: ReactNode
  /** The page's main action; on a phone it moves under the title. */
  actions?: ReactNode
}

/** The top of every page. It stays in place while the page scrolls, so the main action is always in reach. */
export default function PageHeader({ title, back, crumbs = [], subtitle, status, actions }: Props) {
  const navigate = useNavigate()
  return (
    <header slot="header" className="page-header">
      <div className="page-header__main">
        {back && (
          <IxIconButton
            icon={iconArrowLeft}
            variant="subtle-tertiary"
            aria-label="Back"
            className="page-header__back"
            onClick={() => navigate(back)}
          />
        )}
        <div className="page-header__text">
          {crumbs.length > 0 && (
            <nav aria-label="Breadcrumb" className="crumbs">
              {crumbs.map((crumb, index) => (
                <span key={crumb.to} className="crumbs__item">
                  {index > 0 && <IxIcon name={iconChevronRightSmall} size="12" />}
                  <Link to={crumb.to}>{crumb.label}</Link>
                </span>
              ))}
            </nav>
          )}
          <div className="page-header__title-row">
            <h1 className="page-header__title">{title}</h1>
            {status}
          </div>
          {subtitle && <div className="page-header__subtitle muted">{subtitle}</div>}
        </div>
        {actions && <div className="page-header__actions">{actions}</div>}
      </div>
    </header>
  )
}
