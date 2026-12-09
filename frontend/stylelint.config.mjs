// The design system's guard (design/design-system.md): a component's style names
// the tokens in src/styles.css and never writes a raw size, radius, colour,
// shadow or layer of its own. styles.css itself is where those values live.
const px = '/\\b\\d+(\\.\\d+)?px\\b/'
const literalColour = ['/#[0-9a-fA-F]{3,8}\\b/', '/\\b(rgb|hsl)a?\\(/']

export default {
  ignoreFiles: ['src/styles.css', 'dist/**'],
  overrides: [{ files: ['**/*.vue'], customSyntax: 'postcss-html' }],
  rules: {
    'declaration-property-value-disallowed-list': [{
      '/^font(-size)?$/': [px],
      '/^border(-(top|bottom)-(left|right))?-radius$/': [px],
      // inside one part a layer may be lifted by 1 to 3; anything higher is a layer token
      'z-index': ['/^(-?\\d{2,}|[4-9])$/'],
      'box-shadow': ['/\\d+px\\s+\\d+px/', ...literalColour],
      '/^(color|background(-color|-image)?|border(-(top|right|bottom|left))?(-color)?|outline(-color)?|fill|stroke|caret-color|text-decoration-color)$/': literalColour,
      '/^background$/': literalColour,
    }, { message: (prop, value) => `"${prop}: ${value}" — name a token from src/styles.css (design/design-system.md)` }],
  },
}
