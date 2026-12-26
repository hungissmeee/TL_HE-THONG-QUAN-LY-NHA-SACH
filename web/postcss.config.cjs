// Convert the existing pixel-based type scale in both Vite entries to rem.
// Keep layout dimensions, breakpoints, icons and printed receipts independent.
module.exports = {
  plugins: [{
    postcssPlugin: "bookhub-typography",
    Once(root) {
      root.walkDecls(/^(font|font-size|line-height)$/, decl => {
        for (let rule = decl.parent; rule; rule = rule.parent) {
          if (rule.name === "media" && /\bprint\b/.test(rule.params)) return;
        }
        decl.value = decl.value.replace(/(\d*\.?\d+)px\b/g, (_, px) => Number(px) / 16 + "rem");
      });
    },
  }],
};
