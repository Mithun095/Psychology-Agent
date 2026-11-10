import type { NextPageContext } from 'next';
import { ErrorScreen } from '../components/ErrorScreen';

// Catches client-side render crashes too (404 and 500 have their own static pages).
function ErrorPage({ statusCode }: { statusCode?: number }) {
  return statusCode === 404
    ? <ErrorScreen title="This page isn’t here">The link may be old or mistyped. Nothing you shared has been lost.</ErrorScreen>
    : <ErrorScreen title="Something went wrong">It isn’t anything you did. Please refresh, or try again in a moment.</ErrorScreen>;
}
ErrorPage.getInitialProps = ({ res, err }: NextPageContext) => ({ statusCode: res?.statusCode ?? err?.statusCode ?? 500 });
export default ErrorPage;
