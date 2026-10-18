import { isRouteErrorResponse, useRouteError } from 'react-router'
import { ErrorState } from '../design/primitives/ErrorState'
import { NotFoundPage } from './NotFoundPage'

/** Route error boundary: render errors and failed loaders land here instead of a white page. */
export function ErrorPage() {
  const error = useRouteError()
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundPage />
  console.error(error)
  return (
    <div className="mx-auto max-w-5xl">
      <ErrorState error={error} onRetry={() => window.location.reload()} />
    </div>
  )
}
