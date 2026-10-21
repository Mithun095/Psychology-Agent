import { Html, Head, Main, NextScript } from 'next/document';

// Apply the saved theme before first paint so a Night user never sees a light flash.
const THEME_BOOT = `try{var t=localStorage.getItem('aria-theme');document.documentElement.dataset.theme=(t==='sage'||t==='dawn'||t==='night')?t:'auto'}catch(e){document.documentElement.dataset.theme='auto'}`;

export default function Document() {
  return (
    <Html lang="en" data-theme="auto">
      <Head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
      </Head>
      <body>
        <Main />
        <NextScript />
      </body>
    </Html>
  );
}
