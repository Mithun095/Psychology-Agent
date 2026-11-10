import '../styles/globals.css';
import type { AppProps } from 'next/app';
import Head from 'next/head';
import { useRouter } from 'next/router';
import { AuthProvider } from '../lib/auth';
import { WakingNotice } from '../components/WakingNotice';

const SITE = (process.env.NEXT_PUBLIC_SITE_URL || 'https://uniq-aria.vercel.app').replace(/\/$/, '');
const DEFAULT_TITLE = 'Aria, a calm first step for mental-health support';
const DESCRIPTION = 'A calm, private first level of mental-health support: a crew of thinking agents that listen, understand, and know when to bring in a human.';

// One place for every page's title, so pages don't each need a <Head>.
const TITLES: Record<string, string> = {
  '/chat': 'Talk with Aria',
  '/login': 'Sign in',
  '/register': 'Create your account',
  '/profile': 'My card',
  '/screeners': 'Check-in',
  '/safety-plan': 'Your safety plan',
  '/skills': 'Skills',
  '/appointments': 'Appointments',
  '/pro': 'Clinician dashboard',
  '/admin': 'Admin',
  '/404': 'Page not found',
  '/500': 'Something went wrong',
  '/_error': 'Something went wrong',
};

export default function App({ Component, pageProps }: AppProps) {
  const { pathname } = useRouter();
  const title = TITLES[pathname] ? `${TITLES[pathname]} · Aria` : DEFAULT_TITLE;
  return (
    <AuthProvider>
      <Head>
        <title key="title">{title}</title>
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <meta name="description" content={DESCRIPTION} />
        <meta property="og:type" content="website" />
        <meta property="og:site_name" content="Aria" />
        <meta property="og:title" content={title} />
        <meta property="og:description" content={DESCRIPTION} />
        <meta property="og:url" content={`${SITE}${pathname === '/' ? '' : pathname}`} />
        <meta property="og:image" content={`${SITE}/og.jpg`} />
        <meta property="og:image:width" content="1200" />
        <meta property="og:image:height" content="630" />
        <meta property="og:image:alt" content="Aria: one terracotta line that dips and lifts, like a breath" />
        <meta name="twitter:card" content="summary_large_image" />
        <meta name="twitter:title" content={title} />
        <meta name="twitter:description" content={DESCRIPTION} />
        <meta name="twitter:image" content={`${SITE}/og.jpg`} />
      </Head>
      <Component {...pageProps} />
      <WakingNotice />
    </AuthProvider>
  );
}
