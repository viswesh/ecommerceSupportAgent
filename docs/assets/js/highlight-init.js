// docs/assets/js/highlight-init.js
// Run highlight.js on all <pre><code> blocks once DOM ready.
document.addEventListener('DOMContentLoaded', () => {
  if (window.hljs) {
    document.querySelectorAll('pre code').forEach((el) => {
      hljs.highlightElement(el);
    });
  }
});
