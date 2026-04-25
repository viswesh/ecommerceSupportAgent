// docs/assets/js/mermaid-init.js
// Shared mermaid config — themed to match design tokens.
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
