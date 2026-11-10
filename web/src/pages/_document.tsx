import { Html, Head, Main, NextScript } from 'next/document';

// Apply the saved theme before first paint so a Night user never sees a light flash.
const THEME_BOOT = `try{var t=localStorage.getItem('aria-theme');document.documentElement.dataset.theme=(t==='sage'||t==='night')?t:'auto'}catch(e){document.documentElement.dataset.theme='auto'}`;

export default function Document() {
  return (
    <Html lang="en" data-theme="auto">
      <Head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
        {/* Stylesheets belong here, not in next/head (Next warns and they can flash). */}
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;600;700&family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;0,6..72,600;1,6..72,400;1,6..72,500&display=swap"
          rel="stylesheet"
        />
      </Head>
      <body>
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}
