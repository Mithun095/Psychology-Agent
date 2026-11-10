import { Html, Head, Main, NextScript } from 'next/document';
import { THEME_BOOT } from '../lib/theme-boot';

export default function Document() {
  return (
    <Html lang="en" data-theme="sage">
      <Head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
        {/* Stylesheets belong here, not in next/head (Next warns and they can flash). */}
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;600;700&family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;0,6..72,600;1,6..72,400;1,6..72,500&display=swap"
          rel="stylesheet"
        />
        <link rel="icon" href="/favicon.ico" sizes="32x32" />
        <link rel="icon" href="/icon.svg" type="image/svg+xml" />
        <link rel="apple-touch-icon" href="/apple-touch-icon.png" />
        <link rel="manifest" href="/manifest.webmanifest" />
        {/* Browser chrome matches the paper / warm-dark canvas tokens. */}
        <meta name="theme-color" content="#F0EEE6" />
        <meta name="color-scheme" content="light dark" />
      </Head>
      <body>
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}
