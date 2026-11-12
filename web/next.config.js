const crypto = require('crypto');
const { THEME_BOOT } = require('./src/lib/theme-boot');

const isDev = process.env.NODE_ENV !== 'production';
const API = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000').replace(/\/$/, '');
const apiOrigin = new URL(API).origin;
const wsOrigin = apiOrigin.replace(/^http/, 'ws');
// The only inline script is the pre-paint theme boot, allowed by its exact hash.
const themeHash = `'sha256-${crypto.createHash('sha256').update(THEME_BOOT).digest('base64')}'`;

const csp = [
  "default-src 'self'",
  // Dev needs eval for React Refresh; production never does.
  `script-src 'self' ${themeHash}${isDev ? " 'unsafe-eval'" : ''}`,
  "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
  "font-src 'self' https://fonts.gstatic.com",
  `connect-src 'self' ${apiOrigin} ${wsOrigin}${isDev ? ' ws:' : ''}`,
  "img-src 'self' data: blob:",
  // Aria's voice plays Orpheus audio from blob: URLs.
  "media-src 'self' blob:",
  "worker-src 'self'",
  "manifest-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join('; ');

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Lets two dev servers run side by side from one checkout (local testing only).
  distDir: process.env.NEXT_DIST_DIR || '.next',
  async headers() {
    return [
      {
        source: '/:path*',
        headers: [
          { key: 'Content-Security-Policy', value: csp },
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
          // Microphone (voice chat, calls) and camera (counsellor video calls) on this origin only.
          { key: 'Permissions-Policy', value: 'microphone=(self), camera=(self), geolocation=(), payment=(), usb=()' },
        ],
      },
    ];
  },
};

module.exports = nextConfig;
