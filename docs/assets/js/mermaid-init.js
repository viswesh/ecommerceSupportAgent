// docs/assets/js/mermaid-init.js
// Shared mermaid config — themed to match design tokens.
//
// SECURITY NOTE: securityLevel: 'loose' is required for HTML in node labels
// (img tags, span title attributes, click directives). Safe in this repo
// because every diagram source is static markdown checked into git — no
// user-supplied input ever reaches mermaid. If that assumption changes
// (e.g., user comments rendered as diagrams), switch to 'strict' to disable
// HTML in labels, or 'antiscript' for sanitised HTML.
mermaid.initialize({
  startOnLoad: true,
  theme: 'base',
  themeVariables: {
    background: '#ffffff',
    primaryColor: '#fafaf8',
    primaryTextColor: '#1a1a1a',
    primaryBorderColor: '#e0ddd5',
    lineColor: '#6b6b6b',
    secondaryColor: '#f5f5f0',
    tertiaryColor: '#c45d2c10',
    fontFamily: 'Space Mono, monospace',
  },
  flowchart: { curve: 'basis', useMaxWidth: true },
  securityLevel: 'loose',
});
