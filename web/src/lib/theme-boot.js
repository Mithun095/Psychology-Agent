// Applies the saved theme before first paint so a Night user never sees a light flash.
// Single source: _document inlines it and next.config.js hashes it for the CSP, so any
// edit here keeps both in step.
// Light ("sage") is the default for everyone; dark only when the visitor picked Night.
exports.THEME_BOOT = "try{var t=localStorage.getItem('aria-theme');document.documentElement.dataset.theme=t==='night'?'night':'sage'}catch(e){document.documentElement.dataset.theme='sage'}";
